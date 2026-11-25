from dataclasses import dataclass
from decimal import Decimal

from btc_trader.domain.candles import Candle
from btc_trader.domain.decisions import Signal


@dataclass(frozen=True)
class MovingAverageCrossover:
    fast_window: int = 5
    slow_window: int = 20

    def __post_init__(self) -> None:
        if self.fast_window < 1 or self.slow_window <= self.fast_window:
            raise ValueError("strategy windows must satisfy 1 <= fast < slow")

    def decide(self, candles: list[Candle]) -> Signal:
        required = self.slow_window + 1
        if len(candles) < required:
            return Signal.HOLD
        closes = [candle.close for candle in candles]
        previous_fast = self._average(closes[-self.fast_window - 1 : -1])
        previous_slow = self._average(closes[-self.slow_window - 1 : -1])
        current_fast = self._average(closes[-self.fast_window :])
        current_slow = self._average(closes[-self.slow_window :])
        if previous_fast <= previous_slow and current_fast > current_slow:
            return Signal.BUY
        if previous_fast >= previous_slow and current_fast < current_slow:
            return Signal.SELL
        return Signal.HOLD

    @staticmethod
    def _average(values: list[Decimal]) -> Decimal:
        return sum(values, Decimal("0")) / len(values)
