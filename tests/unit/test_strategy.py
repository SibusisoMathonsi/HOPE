from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from btc_trader.domain.candles import Candle
from btc_trader.services.strategy import MovingAverageCrossover, Signal


def candles(prices: list[str]) -> list[Candle]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        Candle(
            symbol="BTC-USD",
            interval="1h",
            open_time=start + timedelta(hours=index),
            open=Decimal(price),
            high=Decimal(price) + Decimal("1"),
            low=Decimal(price) - Decimal("1"),
            close=Decimal(price),
            volume=Decimal("1"),
        )
        for index, price in enumerate(prices)
    ]


def test_strategy_waits_for_both_moving_average_windows() -> None:
    strategy = MovingAverageCrossover(fast_window=2, slow_window=3)

    assert strategy.decide(candles(["5", "4"])) is Signal.HOLD


def test_strategy_emits_buy_only_when_fast_average_crosses_above() -> None:
    strategy = MovingAverageCrossover(fast_window=2, slow_window=3)

    assert strategy.decide(candles(["5", "4", "3", "4", "5"])) is Signal.BUY
    assert strategy.decide(candles(["9", "8", "7", "6", "5"])) is Signal.HOLD


def test_strategy_rejects_invalid_window_configuration() -> None:
    with pytest.raises(ValueError):
        MovingAverageCrossover(fast_window=3, slow_window=3)
