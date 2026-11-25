from decimal import Decimal

import pytest

from btc_trader.config import Settings


@pytest.mark.parametrize(
    "values",
    [
        {"initial_cash": Decimal("NaN")},
        {"initial_cash": Decimal("1e1000000000")},
        {"target_exposure": Decimal("NaN")},
        {"max_import_rows": 0},
        {"paper_auto_interval_seconds": 0},
        {"slow_window": 2, "fast_window": 2},
    ],
)
def test_rejects_invalid_runtime_configuration(tmp_path, values) -> None:
    with pytest.raises(ValueError):
        Settings(database_path=tmp_path / "settings.sqlite3", **values)


@pytest.mark.parametrize("value", ["true", "1", "yes", "on"])
def test_mt5_auto_sync_can_be_enabled_from_environment(monkeypatch, value) -> None:
    monkeypatch.setenv("BTC_TRADER_MT5_AUTO_SYNC", value)

    assert Settings.from_env().mt5_auto_sync


@pytest.mark.parametrize("value", ["false", "0", "no", "off"])
def test_mt5_auto_sync_can_be_disabled_from_environment(monkeypatch, value) -> None:
    monkeypatch.setenv("BTC_TRADER_MT5_AUTO_SYNC", value)

    assert not Settings.from_env().mt5_auto_sync


def test_rejects_invalid_mt5_auto_sync_environment_value(monkeypatch) -> None:
    monkeypatch.setenv("BTC_TRADER_MT5_AUTO_SYNC", "sometimes")

    with pytest.raises(ValueError, match="BTC_TRADER_MT5_AUTO_SYNC"):
        Settings.from_env()


@pytest.mark.parametrize("value", ["true", "1", "yes", "on"])
def test_paper_auto_run_can_be_enabled_from_environment(monkeypatch, value) -> None:
    monkeypatch.setenv("BTC_TRADER_PAPER_AUTO_RUN", value)

    assert Settings.from_env().paper_auto_run


@pytest.mark.parametrize("value", ["false", "0", "no", "off"])
def test_paper_auto_run_can_be_disabled_from_environment(monkeypatch, value) -> None:
    monkeypatch.setenv("BTC_TRADER_PAPER_AUTO_RUN", value)

    assert not Settings.from_env().paper_auto_run
