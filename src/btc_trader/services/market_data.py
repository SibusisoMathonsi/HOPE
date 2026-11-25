from datetime import datetime

from btc_trader.db import Database
from btc_trader.domain.candles import Candle
from btc_trader.repositories.candles import CandleRepository


class MarketDataService:
    def __init__(
        self,
        database: Database,
        repository: CandleRepository,
        maximum_total_rows: int,
    ) -> None:
        self.database = database
        self.repository = repository
        self.maximum_total_rows = maximum_total_rows

    def import_candles(
        self, candles: list[Candle], maximum_rows: int
    ) -> tuple[int, int]:
        if not candles:
            raise ValueError("at least one candle is required")
        if len(candles) > maximum_rows:
            raise OverflowError("candle import exceeds the maximum row count")
        intervals = {candle.interval for candle in candles}
        if len(intervals) != 1:
            raise ValueError("one candle interval is allowed per local dataset")
        keys = [
            (
                candle.symbol,
                candle.interval,
                candle.normalized_open_time(),
            )
            for candle in candles
        ]
        if keys != sorted(keys):
            raise ValueError("candles must be ordered by symbol, interval, and time")
        with self.database.transaction() as connection:
            existing_interval = self.repository.dataset_interval(connection)
            if existing_interval is not None and existing_interval not in intervals:
                raise ValueError(
                    "new candles must match the interval already in the dataset"
                )
            return self.repository.import_candles(
                connection, candles, self.maximum_total_rows
            )

    def list_candles(self, limit: int, start: datetime | None, end: datetime | None):
        with self.database.read() as connection:
            return self.repository.list_candles(connection, limit, start, end)

    def latest_candle(self) -> Candle | None:
        with self.database.read() as connection:
            return self.repository.latest_candle(connection)
