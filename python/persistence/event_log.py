"""
Event Log System - Layer 1 of Persistence
Immutable record of all market ticks, agent decisions, and trades
"""

import sqlite3
import json
import threading
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any
from pathlib import Path


class EventType(Enum):
    """Types of events that can be logged"""

    MARKET_TICK = "market_tick"
    AGENT_DECISION = "agent_decision"
    ORDER_PLACED = "order_placed"
    ORDER_FILLED = "order_filled"
    POSITION_CLOSED = "position_closed"
    RISK_CHECK_FAILED = "risk_check_failed"
    ERROR = "error"


@dataclass
class Event:
    """Represents a single event in the trading system"""

    timestamp: datetime
    event_type: EventType
    agent_id: str
    data: Dict[str, Any]
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        """Initialize default metadata"""
        if self.metadata is None:
            self.metadata = {}


class EventStore:
    """In-memory event storage - base for other stores"""

    def __init__(self):
        """Initialize empty event store"""
        self.events: List[Event] = []

    def append(self, event: Event) -> None:
        """Add an event to the store"""
        self.events.append(event)

    def get_event(self, index: int) -> Event:
        """Get event by index"""
        return self.events[index]

    def get_last_event(self) -> Optional[Event]:
        """Get the most recent event"""
        if len(self.events) == 0:
            return None
        return self.events[-1]

    def count(self) -> int:
        """Get total number of events"""
        return len(self.events)

    def clear(self) -> None:
        """Clear all events"""
        self.events = []


class EventQueryResult:
    """Result of an event query - supports chaining and iteration"""

    def __init__(self, events: List[Event]):
        """Initialize with a list of events"""
        self.results = events

    def by_type(self, event_type: EventType) -> "EventQueryResult":
        """Filter results by event type"""
        filtered = [e for e in self.results if e.event_type == event_type]
        return EventQueryResult(filtered)

    def by_agent(self, agent_id: str) -> "EventQueryResult":
        """Filter results by agent ID"""
        filtered = [e for e in self.results if e.agent_id == agent_id]
        return EventQueryResult(filtered)

    def by_time_range(self, start: datetime, end: datetime) -> "EventQueryResult":
        """Filter results by time range"""
        filtered = [e for e in self.results if start <= e.timestamp <= end]
        return EventQueryResult(filtered)

    def limit(self, count: int) -> "EventQueryResult":
        """Limit results to count"""
        return EventQueryResult(self.results[:count])

    def offset(self, count: int) -> "EventQueryResult":
        """Offset results by count"""
        return EventQueryResult(self.results[count:])

    def first(self) -> Optional[Event]:
        """Get first result"""
        if len(self.results) == 0:
            return None
        return self.results[0]

    def last(self) -> Optional[Event]:
        """Get last result"""
        if len(self.results) == 0:
            return None
        return self.results[-1]

    def __len__(self) -> int:
        """Get number of results"""
        return len(self.results)

    def __iter__(self):
        """Iterate over results"""
        return iter(self.results)

    def __getitem__(self, index: int) -> Event:
        """Get result by index"""
        return self.results[index]


class EventQuery:
    """Query interface for event stores"""

    def __init__(self, store: EventStore):
        """Initialize query with an event store"""
        self.store = store
        self.results = store.events.copy()

    def by_type(self, event_type: EventType) -> EventQueryResult:
        """Filter by event type"""
        filtered = [e for e in self.results if e.event_type == event_type]
        return EventQueryResult(filtered)

    def by_agent(self, agent_id: str) -> EventQueryResult:
        """Filter by agent ID"""
        filtered = [e for e in self.results if e.agent_id == agent_id]
        return EventQueryResult(filtered)

    def by_time_range(self, start: datetime, end: datetime) -> EventQueryResult:
        """Filter by time range"""
        filtered = [e for e in self.results if start <= e.timestamp <= end]
        return EventQueryResult(filtered)


class EventLogger:
    """SQLite-backed persistent event logger with thread-safe writes"""

    def __init__(self, db_path: str = ":memory:"):
        """
        Initialize EventLogger with SQLite database

        Args:
            db_path: Path to SQLite database file (default: in-memory)
        """
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_database()

    def _init_database(self) -> None:
        """Initialize SQLite database schema"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    data TEXT NOT NULL,
                    metadata TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Create indices for common queries
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_timestamp
                ON events(timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_event_type
                ON events(event_type)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_agent_id
                ON events(agent_id)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_timestamp_type
                ON events(timestamp, event_type)
            """)

            conn.commit()

    def log(self, event: Event) -> None:
        """
        Log an event to the database (thread-safe)

        Args:
            event: Event to log
        """
        with self._lock:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO events (timestamp, event_type, agent_id, data, metadata)
                    VALUES (?, ?, ?, ?, ?)
                """,
                    (
                        event.timestamp.isoformat(),
                        event.event_type.value,
                        event.agent_id,
                        json.dumps(event.data),
                        json.dumps(event.metadata),
                    ),
                )
                conn.commit()

    def query(self) -> "EventLoggerQuery":
        """
        Create a new query object for the logger

        Returns:
            EventLoggerQuery object for filtering events
        """
        return EventLoggerQuery(self.db_path)

    def _load_events_from_db(self) -> List[Event]:
        """Load all events from database"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM events ORDER BY timestamp ASC")
            rows = cursor.fetchall()

            events = []
            for row in rows:
                event = Event(
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    event_type=EventType(row["event_type"]),
                    agent_id=row["agent_id"],
                    data=json.loads(row["data"]),
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                )
                events.append(event)

            return events


class EventLoggerQuery:
    """Query interface for EventLogger with database-backed queries"""

    def __init__(self, db_path: str):
        """Initialize query with database path"""
        self.db_path = db_path
        self.results: List[Event] = []
        self._load_all_events()

    def _load_all_events(self) -> None:
        """Load all events from database"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM events ORDER BY timestamp ASC")
            rows = cursor.fetchall()

            self.results = []
            for row in rows:
                event = Event(
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    event_type=EventType(row["event_type"]),
                    agent_id=row["agent_id"],
                    data=json.loads(row["data"]),
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                )
                self.results.append(event)

    def by_type(self, event_type: EventType) -> EventQueryResult:
        """Filter by event type"""
        filtered = [e for e in self.results if e.event_type == event_type]
        return EventQueryResult(filtered)

    def by_agent(self, agent_id: str) -> EventQueryResult:
        """Filter by agent ID"""
        filtered = [e for e in self.results if e.agent_id == agent_id]
        return EventQueryResult(filtered)

    def by_time_range(self, start: datetime, end: datetime) -> EventQueryResult:
        """Filter by time range"""
        filtered = [e for e in self.results if start <= e.timestamp <= end]
        return EventQueryResult(filtered)

    @property
    def results(self) -> List[Event]:
        """Get all results as list"""
        return self._results

    @results.setter
    def results(self, value: List[Event]) -> None:
        """Set results"""
        self._results = value
