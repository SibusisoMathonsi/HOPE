from fastapi.testclient import TestClient

from btc_trader.app import create_app
from btc_trader.config import Settings
from btc_trader.domain.candles import Candle
from btc_trader.services.mt5_market_data import MT5ConnectionError


def test_auto_sync_backfills_on_startup(tmp_path, candle_rows, monkeypatch) -> None:
    from btc_trader.api.schemas import CandleImportRequest

    candles = [
        row.to_domain()
        for row in CandleImportRequest.model_validate(
            {"candles": candle_rows(["100", "101"])}
        ).candles
    ]
    app = create_app(
        Settings(
            database_path=tmp_path / "auto-sync.sqlite3",
            mt5_auto_sync=True,
            mt5_initial_candle_count=2,
            mt5_sync_interval_seconds=3600,
        )
    )
    calls = []

    def fetch(symbol: str, interval: str, count: int) -> list[Candle]:
        calls.append((symbol, interval, count))
        return candles

    monkeypatch.setattr(app.state.mt5_market_data, "fetch_candles", fetch)

    with TestClient(app) as auto_client:
        status = auto_client.get("/api/v1/market/mt5/status")
        dataset = auto_client.get("/api/v1/market/candles").json()["candles"]

    assert calls == [("BTCUSDm", "1h", 2)]
    assert status.json()["state"] == "connected"
    assert status.json()["last_imported"] == 2
    assert len(dataset) == 2


def test_auto_sync_skips_conflicting_history_and_appends_new_candles(
    tmp_path, candle_rows, monkeypatch
) -> None:
    from btc_trader.api.schemas import CandleImportRequest

    existing, new = [
        row.to_domain()
        for row in CandleImportRequest.model_validate(
            {"candles": candle_rows(["100", "101"])}
        ).candles
    ]
    conflicting = (
        CandleImportRequest.model_validate({"candles": candle_rows(["200"])})
        .candles[0]
        .to_domain()
    )
    app = create_app(
        Settings(
            database_path=tmp_path / "auto-sync-existing.sqlite3",
            mt5_auto_sync=True,
            mt5_initial_candle_count=2,
            mt5_sync_interval_seconds=3600,
        )
    )
    app.state.database.initialize()
    app.state.market_data.import_candles([existing], 10000)
    monkeypatch.setattr(
        app.state.mt5_market_data,
        "fetch_candles",
        lambda symbol, interval, count: [conflicting, new],
    )

    with TestClient(app) as auto_client:
        status = auto_client.get("/api/v1/market/mt5/status")
        dataset = auto_client.get("/api/v1/market/candles").json()["candles"]

    assert status.json()["state"] == "connected"
    assert status.json()["last_imported"] == 1
    assert len(dataset) == 2
    assert dataset[0]["close"] == "100"
    assert dataset[1]["close"] == "101"


def test_auto_sync_reports_terminal_failure_and_keeps_app_ready(
    tmp_path, monkeypatch
) -> None:
    app = create_app(
        Settings(
            database_path=tmp_path / "auto-sync-error.sqlite3",
            mt5_auto_sync=True,
            mt5_initial_candle_count=1,
            mt5_sync_interval_seconds=3600,
        )
    )

    def fail(symbol: str, interval: str, count: int) -> list[Candle]:
        raise MT5ConnectionError("terminal unavailable")

    monkeypatch.setattr(app.state.mt5_market_data, "fetch_candles", fail)

    with TestClient(app) as auto_client:
        health = auto_client.get("/health")
        status = auto_client.get("/api/v1/market/mt5/status")

    assert health.status_code == 200
    assert status.json()["state"] == "error"
    assert status.json()["error"] == "terminal unavailable"


def test_mt5_status_is_disabled_for_non_auto_sync_app(client) -> None:
    response = client.get("/api/v1/market/mt5/status")

    assert response.status_code == 200
    assert response.json()["state"] == "disabled"


def test_mt5_account_endpoint_returns_read_only_snapshot(client, monkeypatch) -> None:
    snapshot = {
        "currency": "USD",
        "balance": "1234.5",
        "equity": "1240",
        "profit": "5.5",
        "margin": "10",
        "free_margin": "1230",
        "margin_level": "12400",
        "positions": [],
        "last_updated_at": "2026-01-01T00:00:00+00:00",
    }
    monkeypatch.setattr(
        client.app.state.mt5_market_data,
        "account_snapshot",
        lambda symbol: snapshot,
    )

    response = client.get("/api/v1/market/mt5/account")

    assert response.status_code == 200
    assert response.json() == {
        "state": "connected",
        "symbol": "BTCUSDm",
        **snapshot,
    }


def test_mt5_account_endpoint_surfaces_terminal_errors(client, monkeypatch) -> None:
    def fail(symbol: str) -> dict[str, object]:
        raise MT5ConnectionError("terminal unavailable")

    monkeypatch.setattr(client.app.state.mt5_market_data, "account_snapshot", fail)

    response = client.get("/api/v1/market/mt5/account")

    assert response.status_code == 200
    assert response.json() == {
        "state": "error",
        "symbol": "BTCUSDm",
        "error": "terminal unavailable",
    }


def test_lists_mt5_bitcoin_symbols(client, monkeypatch) -> None:
    monkeypatch.setattr(
        client.app.state.mt5_market_data,
        "list_bitcoin_symbols",
        lambda: ["BTCUSD", "BTCUSDm"],
    )

    response = client.get("/api/v1/market/mt5/symbols")

    assert response.status_code == 200
    assert response.json() == {"symbols": ["BTCUSD", "BTCUSDm"]}


def test_mt5_symbol_connection_error_is_reported_as_unavailable(
    client, monkeypatch
) -> None:
    def fail() -> list[str]:
        raise MT5ConnectionError("terminal unavailable")

    monkeypatch.setattr(client.app.state.mt5_market_data, "list_bitcoin_symbols", fail)

    response = client.get("/api/v1/market/mt5/symbols")

    assert response.status_code == 503
    assert response.json()["detail"] == "terminal unavailable"


def test_imports_mt5_candles_into_paper_dataset(
    client, candle_rows, monkeypatch
) -> None:
    from btc_trader.api.schemas import CandleImportRequest

    candles = [
        row.to_domain()
        for row in CandleImportRequest.model_validate(
            {"candles": candle_rows(["100", "101"])}
        ).candles
    ]
    calls = []

    def fetch(symbol: str, interval: str, count: int) -> list[Candle]:
        calls.append((symbol, interval, count))
        return candles

    monkeypatch.setattr(client.app.state.mt5_market_data, "fetch_candles", fetch)

    response = client.post(
        "/api/v1/market/mt5/import",
        json={"symbol": "BTCUSDm", "interval": "1h", "count": 2},
    )

    assert response.status_code == 201
    assert response.json() == {"imported": 2, "duplicates": 0}
    assert calls == [("BTCUSDm", "1h", 2)]


def test_mt5_import_validates_interval_and_import_limit(client, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        client.app.state.mt5_market_data,
        "fetch_candles",
        lambda *args: calls.append(args) or [],
    )

    bad_interval = client.post(
        "/api/v1/market/mt5/import",
        json={"symbol": "BTCUSD", "interval": "2h", "count": 5},
    )
    oversized = client.post(
        "/api/v1/market/mt5/import",
        json={"symbol": "BTCUSD", "interval": "1h", "count": 10001},
    )

    assert bad_interval.status_code == 422
    assert oversized.status_code == 422
    assert calls == []
