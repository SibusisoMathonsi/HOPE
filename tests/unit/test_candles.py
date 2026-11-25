from datetime import datetime
from decimal import Decimal

import pytest

from btc_trader.domain.candles import Candle, CandleValidationError


def valid_candle(**overrides: object) -> Candle:
    values: dict[str, object] = {
        "symbol": "BTC-USD",
        "interval": "1h",
        "open_time": datetime.fromisoformat("2026-01-01T00:00:00+00:00"),
        "open": Decimal("100"),
        "high": Decimal("110"),
        "low": Decimal("90"),
        "close": Decimal("105"),
        "volume": Decimal("2.5"),
    }
    values.update(overrides)
    return Candle(**values)  # type: ignore[arg-type]


def test_accepts_valid_candle() -> None:
    candle = valid_candle()

    assert candle.close == Decimal("105")
    assert candle.symbol == "BTC-USD"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("open", Decimal("0")),
        ("high", Decimal("80")),
        ("low", Decimal("111")),
        ("volume", Decimal("-1")),
        ("close", Decimal("NaN")),
        ("interval", "7m"),
        ("symbol", "ETH-USD"),
        ("open_time", datetime(2026, 1, 1)),
        ("open_time", datetime.fromisoformat("2026-01-01T00:30:00+00:00")),
        ("volume", "2.5"),
        ("open", Decimal("1e1000000000")),
        ("volume", Decimal("1e-1000000000")),
        ("close", Decimal("12345678901234567890123456789")),
    ],
)
def test_rejects_invalid_candle_values(field: str, value: object) -> None:
    with pytest.raises(CandleValidationError):
        valid_candle(**{field: value})
