from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from btc_trader.domain.numeric import is_bounded_decimal


class CandleValidationError(ValueError):
    pass


SUPPORTED_INTERVALS: dict[str, timedelta] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
}


@dataclass(frozen=True)
class Candle:
    symbol: str
    interval: str
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

    def __post_init__(self) -> None:
        if self.symbol != "BTC-USD":
            raise CandleValidationError("symbol must be BTC-USD")
        if self.interval not in SUPPORTED_INTERVALS:
            raise CandleValidationError("interval is not supported")
        if not isinstance(self.open_time, datetime):
            raise CandleValidationError("open_time must be a datetime")
        if self.open_time.tzinfo is None or self.open_time.utcoffset() is None:
            raise CandleValidationError("open_time must include a timezone")
        values = (self.open, self.high, self.low, self.close, self.volume)
        if not all(isinstance(value, Decimal) for value in values):
            raise CandleValidationError("candle prices and volume must be decimals")
        if not all(is_bounded_decimal(value) for value in values):
            raise CandleValidationError(
                "candle values must have finite, bounded precision"
            )
        duration_seconds = int(SUPPORTED_INTERVALS[self.interval].total_seconds())
        since_epoch = self.normalized_open_time() - datetime(1970, 1, 1, tzinfo=UTC)
        elapsed_seconds = since_epoch.days * 86400 + since_epoch.seconds
        if since_epoch.microseconds or elapsed_seconds % duration_seconds:
            raise CandleValidationError("open_time must align with its interval")
        if min(self.open, self.high, self.low, self.close) <= 0:
            raise CandleValidationError("prices must be positive")
        if self.volume < 0:
            raise CandleValidationError("volume must be non-negative")
        if self.high < max(self.open, self.low, self.close):
            raise CandleValidationError("high must be at least open, low, and close")
        if self.low > min(self.open, self.high, self.close):
            raise CandleValidationError("low must be at most open, high, and close")

    def normalized_open_time(self) -> datetime:
        return self.open_time.astimezone(UTC)
