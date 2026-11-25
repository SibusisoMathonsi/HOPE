from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from btc_trader.services.mt5_market_data import (
    MT5ConnectionError,
    MT5MarketDataService,
)


class FakeMT5:
    TIMEFRAME_M1 = 1
    TIMEFRAME_M5 = 5
    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_H4 = 16388
    TIMEFRAME_D1 = 16408
    POSITION_TYPE_BUY = 0
    POSITION_TYPE_SELL = 1

    def __init__(self) -> None:
        self.shutdown_called = False
        self.rates_request = None
        self.positions_request = None

    def initialize(self) -> bool:
        return True

    def shutdown(self) -> None:
        self.shutdown_called = True

    def last_error(self) -> tuple[int, str]:
        return (0, "ok")

    def symbols_get(self, group: str):
        assert group == "*BTC*"
        return [
            SimpleNamespace(name="BTCUSD"),
            SimpleNamespace(name="BTCUSDm"),
            SimpleNamespace(name="ETHBTCm"),
        ]

    def symbol_info(self, symbol: str):
        return SimpleNamespace(name=symbol, visible=True)

    def symbol_select(self, symbol: str, selected: bool) -> bool:
        return True

    def copy_rates_from_pos(self, symbol: str, timeframe: int, start: int, count: int):
        self.rates_request = (symbol, timeframe, start, count)
        return [
            {
                "time": 1792886400,
                "open": 100.0,
                "high": 105.0,
                "low": 99.0,
                "close": 104.0,
                "real_volume": 0,
                "tick_volume": 20,
            },
            {
                "time": 1792882800,
                "open": 98.0,
                "high": 101.0,
                "low": 97.0,
                "close": 100.0,
                "real_volume": 15,
                "tick_volume": 25,
            },
        ]

    def account_info(self):
        return SimpleNamespace(
            currency="USD",
            balance=1000.25,
            equity=1010.5,
            profit=10.25,
            margin=100.0,
            margin_free=910.5,
            margin_level=1010.5,
            login=123456,
        )

    def positions_get(self, symbol: str):
        self.positions_request = symbol
        return [
            SimpleNamespace(
                symbol=symbol,
                type=self.POSITION_TYPE_BUY,
                volume=0.02,
                price_open=60000.0,
                price_current=60100.0,
                profit=2.0,
            )
        ]


def test_lists_only_bitcoin_symbols_and_shuts_down(monkeypatch) -> None:
    mt5 = FakeMT5()
    monkeypatch.setattr(
        "btc_trader.services.mt5_market_data.import_module", lambda _: mt5
    )

    symbols = MT5MarketDataService().list_bitcoin_symbols()

    assert symbols == ["BTCUSD", "BTCUSDm"]
    assert mt5.shutdown_called


def test_fetches_closed_rates_and_maps_them_to_validated_candles(monkeypatch) -> None:
    mt5 = FakeMT5()
    monkeypatch.setattr(
        "btc_trader.services.mt5_market_data.import_module", lambda _: mt5
    )

    candles = MT5MarketDataService().fetch_candles("BTCUSDm", "1h", 2)

    assert mt5.rates_request == ("BTCUSDm", mt5.TIMEFRAME_H1, 1, 2)
    assert candles[0].open_time == datetime.fromtimestamp(1792882800, UTC)
    assert candles[0].volume == 15
    assert candles[1].volume == 20
    assert mt5.shutdown_called


def test_reports_connection_failure(monkeypatch) -> None:
    mt5 = FakeMT5()
    monkeypatch.setattr(mt5, "initialize", lambda: False)
    monkeypatch.setattr(
        "btc_trader.services.mt5_market_data.import_module", lambda _: mt5
    )

    with pytest.raises(MT5ConnectionError, match="Could not connect"):
        MT5MarketDataService().list_bitcoin_symbols()

    assert not mt5.shutdown_called


def test_rejects_non_usd_bitcoin_pairs_without_connecting(monkeypatch) -> None:
    monkeypatch.setattr(
        "btc_trader.services.mt5_market_data.import_module",
        lambda _: pytest.fail("MT5 should not be initialized for another pair"),
    )

    with pytest.raises(ValueError, match="BTC/USD"):
        MT5MarketDataService().fetch_candles("ETHBTCm", "1h", 3)


def test_reads_read_only_account_snapshot_and_btc_positions(monkeypatch) -> None:
    mt5 = FakeMT5()
    monkeypatch.setattr(
        "btc_trader.services.mt5_market_data.import_module", lambda _: mt5
    )

    snapshot = MT5MarketDataService().account_snapshot("BTCUSDm")

    assert snapshot["currency"] == "USD"
    assert snapshot["balance"] == "1000.25"
    assert snapshot["equity"] == "1010.5"
    assert snapshot["profit"] == "10.25"
    assert snapshot["margin"] == "100"
    assert snapshot["free_margin"] == "910.5"
    assert snapshot["margin_level"] == "1010.5"
    assert snapshot["positions"] == [
        {
            "symbol": "BTCUSDm",
            "side": "buy",
            "volume": "0.02",
            "entry_price": "60000",
            "current_price": "60100",
            "profit": "2",
        }
    ]
    assert "login" not in snapshot
    assert mt5.positions_request == "BTCUSDm"
    assert mt5.shutdown_called


def test_account_snapshot_reports_unavailable_account_or_positions(monkeypatch) -> None:
    mt5 = FakeMT5()
    monkeypatch.setattr(
        "btc_trader.services.mt5_market_data.import_module", lambda _: mt5
    )
    service = MT5MarketDataService()
    monkeypatch.setattr(mt5, "account_info", lambda: None)

    with pytest.raises(MT5ConnectionError, match="account information"):
        service.account_snapshot("BTCUSDm")

    monkeypatch.setattr(mt5, "account_info", lambda: FakeMT5.account_info(mt5))
    monkeypatch.setattr(mt5, "positions_get", lambda symbol: None)

    with pytest.raises(MT5ConnectionError, match="positions"):
        service.account_snapshot("BTCUSDm")


def test_account_snapshot_rejects_non_finite_account_values(monkeypatch) -> None:
    mt5 = FakeMT5()
    monkeypatch.setattr(
        "btc_trader.services.mt5_market_data.import_module", lambda _: mt5
    )
    monkeypatch.setattr(
        mt5,
        "account_info",
        lambda: SimpleNamespace(
            currency="USD",
            balance=float("nan"),
            equity=1000,
            profit=0,
            margin=0,
            margin_free=1000,
            margin_level=0,
        ),
    )

    with pytest.raises(MT5ConnectionError, match="invalid account balance"):
        MT5MarketDataService().account_snapshot("BTCUSDm")
