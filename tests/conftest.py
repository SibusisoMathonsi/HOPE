from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from btc_trader.app import create_app
from btc_trader.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_path=tmp_path / "test.sqlite3",
        fast_window=2,
        slow_window=3,
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def build_candle_rows(
    prices: list[str], start: datetime | None = None
) -> list[dict[str, str]]:
    start_time = start or datetime(2026, 1, 1, tzinfo=UTC)
    rows = []
    for index, price in enumerate(prices):
        value = Decimal(price)
        rows.append(
            {
                "symbol": "BTC-USD",
                "interval": "1h",
                "open_time": (start_time + timedelta(hours=index)).isoformat(),
                "open": str(value),
                "high": str(value + Decimal("1")),
                "low": str(value - Decimal("1")),
                "close": str(value),
                "volume": "10",
            }
        )
    return rows


@pytest.fixture
def candle_rows():
    return build_candle_rows
