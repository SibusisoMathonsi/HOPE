import json
import sqlite3
from datetime import UTC, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from btc_trader.config import Settings
from btc_trader.domain.candles import Candle
from btc_trader.repositories.candles import candle_from_row, decimal_text, time_text
from btc_trader.repositories.events import EventsRepository
from btc_trader.services.risk import OrderPlan


def now_text() -> str:
    return datetime.now(UTC).isoformat()


def session_from_row(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "status": row["status"],
        "initial_cash": Decimal(row["initial_cash"]),
        "cash": Decimal(row["cash"]),
        "btc_position": Decimal(row["btc_position"]),
        "max_position_fraction": Decimal(row["max_position_fraction"]),
        "max_order_fraction": Decimal(row["max_order_fraction"]),
        "max_drawdown_fraction": Decimal(row["max_drawdown_fraction"]),
        "target_exposure": Decimal(row["target_exposure"]),
        "fee_rate": Decimal(row["fee_rate"]),
        "slippage_rate": Decimal(row["slippage_rate"]),
        "fast_window": int(row["fast_window"]),
        "slow_window": int(row["slow_window"]),
        "desired_exposure": Decimal(row["desired_exposure"]),
        "peak_equity": Decimal(row["peak_equity"]),
        "last_processed_open_time": row["last_processed_open_time"],
        "strategy_id": row["strategy_id"],
        "strategy_version": row["strategy_version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class PaperRepository:
    def __init__(self, events: EventsRepository) -> None:
        self.events = events

    def ensure_session(
        self, connection: sqlite3.Connection, settings: Settings
    ) -> None:
        active = connection.execute(
            "SELECT value FROM application_state WHERE key = 'active_session_id'"
        ).fetchone()
        if active is not None:
            exists = connection.execute(
                "SELECT 1 FROM paper_sessions WHERE id = ?", (active["value"],)
            ).fetchone()
            if exists is None:
                raise RuntimeError("active paper session reference is invalid")
            return
        session_id = self._insert_session(connection, settings)
        connection.execute(
            """
            INSERT INTO application_state (key, value)
            VALUES ('active_session_id', ?)
            """,
            (str(session_id),),
        )

    def create_session(
        self, connection: sqlite3.Connection, settings: Settings
    ) -> dict[str, object]:
        session_id = self._insert_session(connection, settings)
        connection.execute(
            """
            UPDATE application_state SET value = ?
            WHERE key = 'active_session_id'
            """,
            (str(session_id),),
        )
        return self.get_session(connection)

    @staticmethod
    def _insert_session(connection: sqlite3.Connection, settings: Settings) -> int:
        timestamp = now_text()
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO paper_sessions (
                status, initial_cash, cash, btc_position,
                max_position_fraction, max_order_fraction, max_drawdown_fraction,
                target_exposure, fee_rate, slippage_rate, fast_window, slow_window,
                desired_exposure, peak_equity,
                last_processed_open_time, strategy_id, strategy_version,
                created_at, updated_at
            ) VALUES ('paused', ?, ?, '0', ?, ?, ?, ?, ?, ?, ?, ?, '0', ?, NULL,
                      'moving_average_crossover', ?, ?, ?)
            """,
            (
                decimal_text(settings.initial_cash),
                decimal_text(settings.initial_cash),
                decimal_text(settings.risk_limits.max_position_fraction),
                decimal_text(settings.risk_limits.max_order_fraction),
                decimal_text(settings.risk_limits.max_drawdown_fraction),
                decimal_text(settings.target_exposure),
                decimal_text(settings.fee_rate),
                decimal_text(settings.slippage_rate),
                settings.fast_window,
                settings.slow_window,
                decimal_text(settings.initial_cash),
                f"1-fast{settings.fast_window}-slow{settings.slow_window}",
                timestamp,
                timestamp,
            ),
        )
        return int(cursor.lastrowid)

    def get_session(self, connection: sqlite3.Connection) -> dict[str, object]:
        active = connection.execute(
            "SELECT value FROM application_state WHERE key = 'active_session_id'"
        ).fetchone()
        if active is None:
            raise RuntimeError("active paper session was not initialized")
        row = connection.execute(
            "SELECT * FROM paper_sessions WHERE id = ?", (active["value"],)
        ).fetchone()
        if row is None:
            raise RuntimeError("paper session was not initialized")
        return session_from_row(row)

    def update_session(
        self,
        connection: sqlite3.Connection,
        *,
        session_id: int,
        status: str,
        cash: Decimal,
        btc_position: Decimal,
        desired_exposure: Decimal,
        peak_equity: Decimal,
        last_processed_open_time: str | None,
    ) -> None:
        connection.execute(
            """
            UPDATE paper_sessions
            SET status = ?, cash = ?, btc_position = ?, desired_exposure = ?,
                peak_equity = ?, last_processed_open_time = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                status,
                decimal_text(cash),
                decimal_text(btc_position),
                decimal_text(desired_exposure),
                decimal_text(peak_equity),
                last_processed_open_time,
                now_text(),
                session_id,
            ),
        )

    def set_status(
        self, connection: sqlite3.Connection, session_id: int, status: str
    ) -> None:
        connection.execute(
            "UPDATE paper_sessions SET status = ?, updated_at = ? WHERE id = ?",
            (status, now_text(), session_id),
        )

    def list_sessions(
        self, connection: sqlite3.Connection, limit: int
    ) -> list[dict[str, object]]:
        rows = connection.execute(
            """
            SELECT id, status, initial_cash, created_at, updated_at
            FROM paper_sessions ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

    def candle_count(self, connection: sqlite3.Connection) -> int:
        row = connection.execute("SELECT COUNT(*) AS count FROM candles").fetchone()
        return int(row["count"])

    def all_candles(self, connection: sqlite3.Connection) -> list[Candle]:
        rows = connection.execute(
            "SELECT * FROM candles ORDER BY open_time ASC"
        ).fetchall()
        return [candle_from_row(row) for row in rows]

    def next_candle(
        self, connection: sqlite3.Connection, after: str | None
    ) -> tuple[int, Candle] | None:
        if after is None:
            row = connection.execute(
                "SELECT id, * FROM candles ORDER BY open_time ASC LIMIT 1"
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT id, * FROM candles WHERE open_time > ?
                ORDER BY open_time ASC LIMIT 1
                """,
                (after,),
            ).fetchone()
        return None if row is None else (row["id"], candle_from_row(row))

    def candles_through(
        self, connection: sqlite3.Connection, open_time: datetime, limit: int
    ) -> list[Candle]:
        rows = connection.execute(
            """
            SELECT * FROM (
                SELECT * FROM candles WHERE open_time <= ?
                ORDER BY open_time DESC LIMIT ?
            ) ORDER BY open_time ASC
            """,
            (time_text(open_time), limit),
        ).fetchall()
        return [candle_from_row(row) for row in rows]

    def latest_decision_id(
        self,
        connection: sqlite3.Connection,
        session_id: int,
        before_open_time: datetime,
    ) -> int | None:
        row = connection.execute(
            """
            SELECT d.id
            FROM decisions d JOIN candles c ON c.id = d.candle_id
            WHERE d.session_id = ? AND c.open_time < ?
            ORDER BY c.open_time DESC LIMIT 1
            """,
            (session_id, time_text(before_open_time)),
        ).fetchone()
        return None if row is None else int(row["id"])

    def create_decision(
        self,
        connection: sqlite3.Connection,
        *,
        session_id: int,
        candle_id: int,
        strategy_id: str,
        strategy_version: str,
        signal: str,
        target_exposure: Decimal,
    ) -> int:
        cursor = connection.execute(
            """
            INSERT INTO decisions (
                session_id, candle_id, strategy_id, strategy_version,
                signal, target_exposure, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                candle_id,
                strategy_id,
                strategy_version,
                signal,
                decimal_text(target_exposure),
                now_text(),
            ),
        )
        return int(cursor.lastrowid)

    def create_fill(
        self,
        connection: sqlite3.Connection,
        *,
        session_id: int,
        candle_id: int,
        decision_id: int,
        strategy_version: str,
        plan: OrderPlan,
        fill_price: Decimal,
        fee: Decimal,
    ) -> dict[str, str]:
        idempotency_key = f"{session_id}:{candle_id}:{strategy_version}"
        order_id = str(uuid5(NAMESPACE_URL, f"btc-paper:{idempotency_key}"))
        timestamp = now_text()
        connection.execute(
            """
            INSERT INTO paper_orders (
                id, idempotency_key, session_id, decision_id, candle_id,
                side, quantity, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'filled', ?)
            """,
            (
                order_id,
                idempotency_key,
                session_id,
                decision_id,
                candle_id,
                plan.side,
                decimal_text(plan.quantity),
                timestamp,
            ),
        )
        connection.execute(
            """
            INSERT INTO paper_fills (order_id, price, quantity, fee, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                order_id,
                decimal_text(fill_price),
                decimal_text(plan.quantity),
                decimal_text(fee),
                timestamp,
            ),
        )
        self.events.append(
            connection,
            "paper_fill_created",
            "paper_order",
            order_id,
            {
                "side": plan.side,
                "quantity": decimal_text(plan.quantity),
                "price": decimal_text(fill_price),
                "fee": decimal_text(fee),
            },
        )
        return {
            "side": plan.side,
            "quantity": decimal_text(plan.quantity),
            "price": decimal_text(fill_price),
            "fee": decimal_text(fee),
        }

    def create_snapshot(
        self,
        connection: sqlite3.Connection,
        *,
        session_id: int,
        candle_id: int,
        cash: Decimal,
        btc_position: Decimal,
        equity: Decimal,
        drawdown: Decimal,
    ) -> None:
        connection.execute(
            """
            INSERT INTO portfolio_snapshots (
                session_id, candle_id, cash, btc_position, equity, drawdown,
                created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                candle_id,
                decimal_text(cash),
                decimal_text(btc_position),
                decimal_text(equity),
                decimal_text(drawdown),
                now_text(),
            ),
        )

    def list_decisions(
        self, connection: sqlite3.Connection, session_id: int, limit: int
    ) -> list[dict[str, object]]:
        rows = connection.execute(
            """
            SELECT d.signal, d.target_exposure, d.strategy_version, d.created_at,
                   c.open_time
            FROM decisions d JOIN candles c ON c.id = d.candle_id
            WHERE d.session_id = ?
            ORDER BY c.open_time DESC LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
        return [
            {
                "signal": row["signal"],
                "target_exposure": row["target_exposure"],
                "strategy_version": row["strategy_version"],
                "created_at": row["created_at"],
                "open_time": row["open_time"],
            }
            for row in rows
        ]

    def list_fills(
        self, connection: sqlite3.Connection, session_id: int, limit: int
    ) -> list[dict[str, object]]:
        rows = connection.execute(
            """
            SELECT o.side, f.quantity, f.price, f.fee, f.created_at, c.open_time
            FROM paper_fills f
            JOIN paper_orders o ON o.id = f.order_id
            JOIN candles c ON c.id = o.candle_id
            WHERE o.session_id = ?
            ORDER BY f.id DESC LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def latest_snapshot(
        self, connection: sqlite3.Connection, session_id: int
    ) -> dict[str, object] | None:
        row = connection.execute(
            """
            SELECT cash, btc_position, equity, drawdown, created_at
            FROM portfolio_snapshots
            WHERE session_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (session_id,),
        ).fetchone()
        return None if row is None else dict(row)

    def snapshots(
        self, connection: sqlite3.Connection, session_id: int
    ) -> list[dict[str, object]]:
        rows = connection.execute(
            """
            SELECT equity, drawdown, created_at
            FROM portfolio_snapshots
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_step_result(
        self,
        connection: sqlite3.Connection,
        session_id: int,
        idempotency_key: str,
    ) -> dict[str, object] | None:
        row = connection.execute(
            """
            SELECT result_json FROM step_requests
            WHERE session_id = ? AND idempotency_key = ?
            """,
            (session_id, idempotency_key),
        ).fetchone()
        return None if row is None else json.loads(row["result_json"])

    def record_step_result(
        self,
        connection: sqlite3.Connection,
        session_id: int,
        idempotency_key: str,
        result: dict[str, object],
    ) -> None:
        connection.execute(
            """
            INSERT INTO step_requests
                (session_id, idempotency_key, result_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                session_id,
                idempotency_key,
                json.dumps(result, sort_keys=True, separators=(",", ":")),
                now_text(),
            ),
        )
