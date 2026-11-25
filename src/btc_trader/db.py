import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS candles (
    id INTEGER PRIMARY KEY,
    symbol TEXT NOT NULL CHECK (symbol = 'BTC-USD'),
    interval TEXT NOT NULL,
    open_time TEXT NOT NULL,
    open TEXT NOT NULL,
    high TEXT NOT NULL,
    low TEXT NOT NULL,
    close TEXT NOT NULL,
    volume TEXT NOT NULL,
    UNIQUE (symbol, interval, open_time)
);
CREATE TABLE IF NOT EXISTS paper_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    status TEXT NOT NULL CHECK (status IN ('paused', 'running', 'halted')),
    initial_cash TEXT NOT NULL,
    cash TEXT NOT NULL,
    btc_position TEXT NOT NULL,
    max_position_fraction TEXT NOT NULL,
    max_order_fraction TEXT NOT NULL,
    max_drawdown_fraction TEXT NOT NULL,
    target_exposure TEXT NOT NULL,
    fee_rate TEXT NOT NULL,
    slippage_rate TEXT NOT NULL,
    fast_window INTEGER NOT NULL,
    slow_window INTEGER NOT NULL,
    desired_exposure TEXT NOT NULL,
    peak_equity TEXT NOT NULL,
    last_processed_open_time TEXT,
    strategy_id TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS application_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES paper_sessions(id),
    candle_id INTEGER NOT NULL REFERENCES candles(id),
    strategy_id TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    signal TEXT NOT NULL CHECK (signal IN ('hold', 'buy', 'sell')),
    target_exposure TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (session_id, candle_id, strategy_version)
);
CREATE TABLE IF NOT EXISTS paper_orders (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    session_id INTEGER NOT NULL REFERENCES paper_sessions(id),
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    candle_id INTEGER NOT NULL REFERENCES candles(id),
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    quantity TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status = 'filled'),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_fills (
    id INTEGER PRIMARY KEY,
    order_id TEXT NOT NULL UNIQUE REFERENCES paper_orders(id),
    price TEXT NOT NULL,
    quantity TEXT NOT NULL,
    fee TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES paper_sessions(id),
    candle_id INTEGER NOT NULL REFERENCES candles(id),
    cash TEXT NOT NULL,
    btc_position TEXT NOT NULL,
    equity TEXT NOT NULL,
    drawdown TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (session_id, candle_id)
);
CREATE TABLE IF NOT EXISTS step_requests (
    session_id INTEGER NOT NULL REFERENCES paper_sessions(id),
    idempotency_key TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (session_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY,
    event_type TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
SCHEMA_VERSION = 1


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as connection:
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            existing_tables = connection.execute(
                """
                SELECT COUNT(*) AS count FROM sqlite_master
                WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
                """
            ).fetchone()["count"]
            if version > SCHEMA_VERSION:
                raise RuntimeError("database schema is newer than this application")
            if version == 0 and existing_tables:
                raise RuntimeError(
                    "database schema is unversioned; select a new database path"
                )
            connection.executescript(SCHEMA)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=10,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
        finally:
            connection.close()

    def is_ready(self) -> bool:
        try:
            with self.read() as connection:
                connection.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False
