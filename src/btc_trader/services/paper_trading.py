from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal

from btc_trader.config import Settings
from btc_trader.db import Database
from btc_trader.domain.candles import SUPPORTED_INTERVALS
from btc_trader.domain.decisions import Signal
from btc_trader.domain.risk import RiskLimits
from btc_trader.repositories.candles import time_text
from btc_trader.repositories.events import EventsRepository
from btc_trader.repositories.paper_trading import PaperRepository
from btc_trader.services.accounting import apply_fill
from btc_trader.services.backtest import BacktestEngine
from btc_trader.services.risk import RiskManager
from btc_trader.services.strategy import MovingAverageCrossover


class PaperSessionConflict(ValueError):
    pass


class MarketDataGap(ValueError):
    pass


@dataclass(frozen=True)
class StepResult:
    processed: bool
    open_time: str
    signal: Signal
    status: str
    fill: dict[str, str] | None
    equity: Decimal
    drawdown: Decimal


class PaperTradingService:
    strategy_id = "moving_average_crossover"
    strategy_version = "1"

    def __init__(
        self,
        database: Database,
        settings: Settings,
        repository: PaperRepository,
        events: EventsRepository,
    ) -> None:
        self.database = database
        self.settings = settings
        self.repository = repository
        self.events = events

    def get_session(self) -> dict[str, object]:
        with self.database.read() as connection:
            return self.repository.get_session(connection)

    def has_market_data(self) -> bool:
        with self.database.read() as connection:
            return self.repository.candle_count(connection) > 0

    def has_unprocessed_candle(self) -> bool:
        with self.database.read() as connection:
            session = self.repository.get_session(connection)
            return (
                self.repository.next_candle(
                    connection, session["last_processed_open_time"]
                )
                is not None
            )

    def start(self) -> dict[str, object]:
        with self.database.transaction() as connection:
            session = self.repository.get_session(connection)
            if session["status"] == "halted":
                raise PaperSessionConflict(
                    "a halted session cannot be resumed; create a new session"
                )
            if self.repository.candle_count(connection) == 0:
                raise PaperSessionConflict("market data is required before starting")
            if session["status"] != "running":
                session_id = int(session["id"])
                self.repository.set_status(connection, session_id, "running")
                self.events.append(
                    connection,
                    "paper_session_started",
                    "paper_session",
                    str(session_id),
                    {},
                )
            return self.repository.get_session(connection)

    def new_session(self) -> dict[str, object]:
        with self.database.transaction() as connection:
            current = self.repository.get_session(connection)
            if current["status"] == "running":
                raise PaperSessionConflict(
                    "pause the active session before creating a new one"
                )
            session = self.repository.create_session(connection, self.settings)
            self.events.append(
                connection,
                "paper_session_created",
                "paper_session",
                str(session["id"]),
                {"previous_session_id": current["id"]},
            )
            return session

    def pause(self) -> dict[str, object]:
        with self.database.transaction() as connection:
            session = self.repository.get_session(connection)
            if session["status"] == "running":
                self.repository.set_status(connection, int(session["id"]), "paused")
                self.events.append(
                    connection,
                    "paper_session_paused",
                    "paper_session",
                    str(session["id"]),
                    {},
                )
            return self.repository.get_session(connection)

    def step(self, idempotency_key: str) -> StepResult:
        if not idempotency_key or len(idempotency_key) > 200:
            raise ValueError("Idempotency-Key must contain 1 to 200 characters")
        with self.database.transaction() as connection:
            session = self.repository.get_session(connection)
            session_id = int(session["id"])
            previous_result = self.repository.get_step_result(
                connection, session_id, idempotency_key
            )
            if previous_result is not None:
                return StepResult(
                    processed=bool(previous_result["processed"]),
                    open_time=str(previous_result["open_time"]),
                    signal=Signal(str(previous_result["signal"])),
                    status=str(previous_result["status"]),
                    fill=previous_result["fill"],
                    equity=Decimal(str(previous_result["equity"])),
                    drawdown=Decimal(str(previous_result["drawdown"])),
                )
            if session["status"] != "running":
                raise PaperSessionConflict(
                    "paper session must be running; current status is "
                    f"{session['status']}"
                )
            next_item = self.repository.next_candle(
                connection, session["last_processed_open_time"]
            )
            if next_item is None:
                raise PaperSessionConflict("no unprocessed market candle is available")
            candle_id, candle = next_item
            previous_time = session["last_processed_open_time"]
            if previous_time is not None:
                previous = connection.execute(
                    "SELECT interval FROM candles WHERE open_time = ?",
                    (previous_time,),
                ).fetchone()
                if previous is None:
                    raise RuntimeError("last processed candle is missing")
                expected_interval = SUPPORTED_INTERVALS[previous["interval"]]
                previous_dt = parse_utc_time(previous_time)
                if candle.normalized_open_time() - previous_dt != expected_interval:
                    raise MarketDataGap(
                        f"missing {previous['interval']} candle before "
                        f"{time_text(candle.normalized_open_time())}"
                    )

            cash = session["cash"]
            btc_position = session["btc_position"]
            desired_exposure = session["desired_exposure"]
            peak_equity = session["peak_equity"]
            risk_limits = RiskLimits(
                session["max_position_fraction"],
                session["max_order_fraction"],
                session["max_drawdown_fraction"],
            )
            risk_manager = RiskManager(risk_limits)
            strategy = MovingAverageCrossover(
                int(session["fast_window"]), int(session["slow_window"])
            )
            fee_rate = session["fee_rate"]
            slippage_rate = session["slippage_rate"]
            fill: dict[str, str] | None = None
            equity_at_open = cash + btc_position * candle.open
            drawdown_at_open = (
                Decimal("0")
                if peak_equity == 0
                else max(
                    Decimal("0"),
                    (peak_equity - equity_at_open) / peak_equity,
                )
            )
            risk_breached_at_open = (
                drawdown_at_open >= risk_limits.max_drawdown_fraction
            )

            previous_decision_id = self.repository.latest_decision_id(
                connection, session_id, candle.normalized_open_time()
            )
            if previous_decision_id is not None and not risk_breached_at_open:
                target_quantity = equity_at_open * desired_exposure / candle.open
                slippage_direction = (
                    Decimal("1") if target_quantity > btc_position else Decimal("-1")
                )
                execution_price = candle.open * (
                    Decimal("1") + slippage_direction * slippage_rate
                )
                equity_at_open = cash + btc_position * execution_price
                risk_decision = risk_manager.plan_rebalance(
                    cash=cash,
                    btc_position=btc_position,
                    equity=equity_at_open,
                    target_exposure=desired_exposure,
                    price=execution_price,
                    fee_rate=fee_rate,
                    halted=session["status"] == "halted",
                )
                if risk_decision.plan is not None:
                    plan = risk_decision.plan
                    cash, btc_position, fee = apply_fill(
                        cash,
                        btc_position,
                        plan,
                        execution_price,
                        fee_rate,
                    )
                    fill = self.repository.create_fill(
                        connection,
                        session_id=session_id,
                        candle_id=candle_id,
                        decision_id=previous_decision_id,
                        strategy_version=str(session["strategy_version"]),
                        plan=plan,
                        fill_price=execution_price,
                        fee=fee,
                    )
                elif risk_decision.reason not in (
                    None,
                    "no_rebalance_needed",
                    "no_position",
                ):
                    self.events.append(
                        connection,
                        "paper_order_rejected",
                        "decision",
                        str(previous_decision_id),
                        {"reason": risk_decision.reason},
                    )

            equity = cash + btc_position * candle.close
            peak_equity = max(peak_equity, equity)
            drawdown = (
                Decimal("0")
                if peak_equity == 0
                else (peak_equity - equity) / peak_equity
            )
            status = (
                "halted"
                if risk_breached_at_open
                or drawdown >= risk_limits.max_drawdown_fraction
                else "running"
            )
            signal = strategy.decide(
                self.repository.candles_through(
                    connection,
                    candle.normalized_open_time(),
                    int(session["slow_window"]) + 1,
                )
            )
            if status != "halted":
                if signal is Signal.BUY:
                    desired_exposure = session["target_exposure"]
                elif signal is Signal.SELL:
                    desired_exposure = Decimal("0")
            decision_id = self.repository.create_decision(
                connection,
                session_id=session_id,
                candle_id=candle_id,
                strategy_id=str(session["strategy_id"]),
                strategy_version=str(session["strategy_version"]),
                signal=signal.value,
                target_exposure=desired_exposure,
            )
            self.repository.create_snapshot(
                connection,
                session_id=session_id,
                candle_id=candle_id,
                cash=cash,
                btc_position=btc_position,
                equity=equity,
                drawdown=drawdown,
            )
            current_time = time_text(candle.normalized_open_time())
            self.repository.update_session(
                connection,
                session_id=session_id,
                status=status,
                cash=cash,
                btc_position=btc_position,
                desired_exposure=desired_exposure,
                peak_equity=peak_equity,
                last_processed_open_time=current_time,
            )
            self.events.append(
                connection,
                "paper_decision_created",
                "decision",
                str(decision_id),
                {
                    "signal": signal.value,
                    "target_exposure": format(desired_exposure, "f"),
                    "risk_status": status,
                },
            )
            if status == "halted":
                self.events.append(
                    connection,
                    "paper_session_halted",
                    "paper_session",
                    str(session_id),
                    {"reason": "max_drawdown_exceeded"},
                )
            result = StepResult(
                True,
                current_time,
                signal,
                status,
                fill,
                equity,
                drawdown,
            )
            self.repository.record_step_result(
                connection,
                session_id,
                idempotency_key,
                {
                    "processed": result.processed,
                    "open_time": result.open_time,
                    "signal": result.signal.value,
                    "status": result.status,
                    "fill": result.fill,
                    "equity": format(result.equity, "f"),
                    "drawdown": format(result.drawdown, "f"),
                },
            )
            return result

    def portfolio(self) -> dict[str, object]:
        with self.database.read() as connection:
            session = self.repository.get_session(connection)
            session_id = int(session["id"])
            snapshot = self.repository.latest_snapshot(connection, session_id)
            if snapshot is None:
                equity = session["initial_cash"]
                return {
                    "cash": format(session["cash"], "f"),
                    "btc_position": format(session["btc_position"], "f"),
                    "equity": format(equity, "f"),
                    "drawdown": "0",
                }
            return {
                key: format(Decimal(snapshot[key]), "f")
                for key in ("cash", "btc_position", "equity", "drawdown")
            }

    def decisions(self, limit: int) -> list[dict[str, object]]:
        with self.database.read() as connection:
            session = self.repository.get_session(connection)
            return self.repository.list_decisions(connection, int(session["id"]), limit)

    def fills(self, limit: int) -> list[dict[str, object]]:
        with self.database.read() as connection:
            session = self.repository.get_session(connection)
            return self.repository.list_fills(connection, int(session["id"]), limit)

    def sessions(self, limit: int) -> list[dict[str, object]]:
        with self.database.read() as connection:
            return self.repository.list_sessions(connection, limit)

    def performance(self) -> dict[str, object]:
        with self.database.read() as connection:
            session = self.repository.get_session(connection)
            session_id = int(session["id"])
            snapshots = self.repository.snapshots(connection, session_id)
            candles = self.repository.all_candles(connection)
        backtest_settings = replace(
            self.settings,
            initial_cash=session["initial_cash"],
            fee_rate=session["fee_rate"],
            slippage_rate=session["slippage_rate"],
            target_exposure=session["target_exposure"],
            fast_window=int(session["fast_window"]),
            slow_window=int(session["slow_window"]),
            risk_limits=RiskLimits(
                session["max_position_fraction"],
                session["max_order_fraction"],
                session["max_drawdown_fraction"],
            ),
        )
        backtest = BacktestEngine(backtest_settings).run(candles)
        if not snapshots:
            return {
                "observations": 0,
                "paper_final_equity": format(session["initial_cash"], "f"),
                "paper_max_drawdown": "0",
                "backtest_observations": backtest.observations,
                "backtest_final_equity": format(backtest.strategy_final_equity, "f"),
                "buy_and_hold_final_equity": format(
                    backtest.buy_and_hold_final_equity, "f"
                ),
                "backtest_max_drawdown": format(backtest.strategy_max_drawdown, "f"),
                "backtest_orders": backtest.strategy_orders,
            }
        max_drawdown = max(Decimal(row["drawdown"]) for row in snapshots)
        return {
            "observations": len(snapshots),
            "paper_final_equity": snapshots[-1]["equity"],
            "paper_max_drawdown": format(max_drawdown, "f"),
            "backtest_observations": backtest.observations,
            "backtest_final_equity": format(backtest.strategy_final_equity, "f"),
            "buy_and_hold_final_equity": format(
                backtest.buy_and_hold_final_equity, "f"
            ),
            "backtest_max_drawdown": format(backtest.strategy_max_drawdown, "f"),
            "backtest_orders": backtest.strategy_orders,
        }


def parse_utc_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
