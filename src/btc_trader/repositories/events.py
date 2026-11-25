import json
import sqlite3
from datetime import UTC, datetime
from typing import Any


class EventsRepository:
    def append(
        self,
        connection: sqlite3.Connection,
        event_type: str,
        entity_type: str,
        entity_id: str,
        payload: dict[str, Any],
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events
                (event_type, entity_type, entity_id, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                event_type,
                entity_type,
                entity_id,
                json.dumps(payload, sort_keys=True, separators=(",", ":")),
                datetime.now(UTC).isoformat(),
            ),
        )
