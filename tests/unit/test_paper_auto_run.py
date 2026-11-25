import asyncio
from types import SimpleNamespace

from btc_trader.services.paper_auto_run import PaperAutoSimulationService


class FakePaperTrading:
    def __init__(self, status: str = "paused", has_candles: bool = True) -> None:
        self.session = {"id": 1, "status": status}
        self.has_candles = has_candles
        self.start_calls = 0
        self.step_calls = []

    def get_session(self) -> dict[str, object]:
        return self.session

    def has_market_data(self) -> bool:
        return self.has_candles

    def has_unprocessed_candle(self) -> bool:
        return self.has_candles

    def start(self) -> dict[str, object]:
        self.start_calls += 1
        self.session["status"] = "running"
        return self.session

    def step(self, idempotency_key: str) -> SimpleNamespace:
        self.step_calls.append(idempotency_key)
        return SimpleNamespace(
            status=self.session["status"],
            open_time=f"candle-{len(self.step_calls)}",
        )


def test_auto_runner_starts_and_processes_one_candle_each_tick() -> None:
    paper = FakePaperTrading()
    runner = PaperAutoSimulationService(paper, enabled=True, interval_seconds=60)

    asyncio.run(runner.tick())
    asyncio.run(runner.tick())

    assert paper.start_calls == 1
    assert len(paper.step_calls) == 2
    assert runner.status()["state"] == "running"
    assert runner.status()["last_processed_open_time"] == "candle-2"


def test_auto_runner_processes_real_market_candles(client, candle_rows) -> None:
    client.post(
        "/api/v1/market/candles/import",
        json={"candles": candle_rows(["100", "101", "102"])},
    )
    runner = PaperAutoSimulationService(
        client.app.state.paper_trading,
        enabled=True,
        interval_seconds=60,
    )

    asyncio.run(runner.tick())
    asyncio.run(runner.tick())

    session = client.get("/api/v1/paper/session").json()
    decisions = client.get("/api/v1/paper/decisions").json()["decisions"]
    assert session["status"] == "running"
    assert session["last_processed_open_time"] == decisions[0]["open_time"]
    assert len(decisions) == 2


def test_auto_runner_waits_for_data_and_respects_manual_pause() -> None:
    paper = FakePaperTrading(has_candles=False)
    runner = PaperAutoSimulationService(paper, enabled=True, interval_seconds=60)

    asyncio.run(runner.tick())
    assert runner.status()["state"] == "waiting_for_data"

    paper.has_candles = True
    asyncio.run(runner.tick())
    paper.session["status"] = "paused"
    asyncio.run(runner.tick())

    assert paper.start_calls == 1
    assert len(paper.step_calls) == 1
    assert runner.status()["state"] == "paused"


def test_auto_runner_keeps_risk_halt_until_a_new_session_is_created() -> None:
    paper = FakePaperTrading(status="halted")
    runner = PaperAutoSimulationService(paper, enabled=True, interval_seconds=60)

    asyncio.run(runner.tick())

    assert runner.status()["state"] == "halted"
    assert paper.start_calls == 0
    assert paper.step_calls == []

    paper.session = {"id": 2, "status": "paused"}
    asyncio.run(runner.tick())

    assert paper.start_calls == 1
    assert len(paper.step_calls) == 1
