import sqlite3
from datetime import UTC, datetime
from decimal import Decimal

from btc_trader.domain.candles import Candle
from btc_trader.repositories.events import EventsRepository


class CandleConflictError(ValueError):
    pass


def decimal_text(value: Decimal) -> str:
    return format(value, "f")


def time_text(value: datetime) -> str:
    return (
        value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    )


def candle_from_row(row: sqlite3.Row) -> Candle:
    return Candle(
        symbol=row["symbol"],
        interval=row["interval"],
        open_time=datetime.fromisoformat(row["open_time"].replace("Z", "+00:00")),
        open=Decimal(row["open"]),
        high=Decimal(row["high"]),
        low=Decimal(row["low"]),
        close=Decimal(row["close"]),
        volume=Decimal(row["volume"]),
    )


class CandleRepository:
    def __init__(self, events: EventsRepository) -> None:
        self.events = events

    @staticmethod
    def dataset_interval(connection: sqlite3.Connection) -> str | None:
        rows = connection.execute("SELECT DISTINCT interval FROM candles").fetchall()
        if len(rows) > 1:
            raise RuntimeError("market candle dataset contains mixed intervals")
        return None if not rows else str(rows[0]["interval"])

    def import_candles(
        self,
        connection: sqlite3.Connection,
        candles: list[Candle],
        maximum_total_rows: int,
    ) -> tuple[int, int]:
        imported = 0
        duplicates = 0
        existing_count = int(
            connection.execute("SELECT COUNT(*) AS count FROM candles").fetchone()[
                "count"
            ]
        )
        for candle in candles:
            open_time = time_text(candle.normalized_open_time())
            existing = connection.execute(
                """
                SELECT * FROM candles
                WHERE symbol = ? AND interval = ? AND open_time = ?
                """,
                (candle.symbol, candle.interval, open_time),
            ).fetchone()
            if existing is not None:
                if candle_from_row(existing) != candle:
                    raise CandleConflictError(
                        f"conflicting candle for {candle.symbol} "
                        f"{candle.interval} at {open_time}"
                    )
                duplicates += 1
                continue
            if existing_count + imported >= maximum_total_rows:
                raise OverflowError("market dataset exceeds the maximum row count")
            connection.execute(
                """
                INSERT INTO candles
                    (symbol, interval, open_time, open, high, low, close, volume)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    candle.symbol,
                    candle.interval,
                    open_time,
                    decimal_text(candle.open),
                    decimal_text(candle.high),
                    decimal_text(candle.low),
                    decimal_text(candle.close),
                    decimal_text(candle.volume),
                ),
            )
            imported += 1
        self.events.append(
            connection,
            "market_data_imported",
            "market_data",
            "BTC-USD",
            {"imported": imported, "duplicates": duplicates},
        )
        return imported, duplicates

    def list_candles(
        self,
        connection: sqlite3.Connection,
        limit: int,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[tuple[int, Candle]]:
        clauses = ["symbol = ?"]
        parameters: list[object] = ["BTC-USD"]
        if start is not None:
            clauses.append("open_time >= ?")
            parameters.append(time_text(start))
        if end is not None:
            clauses.append("open_time <= ?")
            parameters.append(time_text(end))
        parameters.append(limit)
        rows = connection.execute(
            f"""
            SELECT id, * FROM candles
            WHERE {" AND ".join(clauses)}
            ORDER BY open_time ASC
            LIMIT ?
            """,
            parameters,
        ).fetchall()
        return [(row["id"], candle_from_row(row)) for row in rows]

    def get_next_candle(
        self, connection: sqlite3.Connection, after: str | None
    ) -> tuple[int, Candle] | None:
        if after is None:
            row = connection.execute(
                "SELECT id, * FROM candles ORDER BY open_time ASC LIMIT 1"
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT id, * FROM candles
                WHERE open_time > ?
                ORDER BY open_time ASC
                LIMIT 1
                """,
                (after,),
            ).fetchone()
        if row is None:
            return None
        return row["id"], candle_from_row(row)

    def latest_candle(self, connection: sqlite3.Connection) -> Candle | None:
        row = connection.execute(
            "SELECT * FROM candles ORDER BY open_time DESC LIMIT 1"
        ).fetchone()
        return None if row is None else candle_from_row(row)

    def list_through(
        self, connection: sqlite3.Connection, open_time: str
    ) -> list[Candle]:
        rows = connection.execute(
            """
            SELECT * FROM candles
            WHERE open_time <= ?
            ORDER BY open_time ASC
            """,
            (open_time,),
        ).fetchall()
        return [candle_from_row(row) for row in rows]
