"""
Test suite for Event Log System (Layer 1 of Persistence)
TDD: All tests written first, then implementation follows
"""

import pytest
import tempfile
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

from python.persistence.event_log import (
    Event,
    EventType,
    EventLogger,
    EventStore,
    EventQuery,
    EventQueryResult,
)


class TestEventDataclass:
    """Tests for Event dataclass"""

    def test_event_creation_with_all_fields(self):
        """Test creating an Event with all required fields"""
        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0, "timestamp_ms": 1234567890},
            metadata={"source": "websocket", "stream": "ticker"},
        )

        assert event.timestamp is not None
        assert event.event_type == EventType.MARKET_TICK
        assert event.agent_id == "agent_001"
        assert event.data["price"] == 43000.0
        assert event.metadata["source"] == "websocket"

    def test_event_creation_minimal(self):
        """Test creating an Event with minimal fields"""
        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={},
        )

        assert event.timestamp is not None
        assert event.event_type == EventType.MARKET_TICK
        assert event.metadata == {}

    def test_event_timestamp_precision(self):
        """Test that timestamps maintain microsecond precision"""
        now = datetime.now()
        event = Event(
            timestamp=now,
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={},
        )

        assert event.timestamp.microsecond == now.microsecond

    def test_event_types_enum(self):
        """Test all EventType enum values are accessible"""
        assert EventType.MARKET_TICK
        assert EventType.AGENT_DECISION
        assert EventType.ORDER_PLACED
        assert EventType.ORDER_FILLED
        assert EventType.POSITION_CLOSED
        assert EventType.RISK_CHECK_FAILED
        assert EventType.ERROR


class TestEventStore:
    """Tests for EventStore - in-memory event storage"""

    @pytest.fixture
    def store(self):
        """Create a fresh EventStore for each test"""
        return EventStore()

    def test_store_creation(self, store):
        """Test EventStore is created empty"""
        assert len(store.events) == 0

    def test_append_single_event(self, store):
        """Test appending a single event"""
        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
        )

        store.append(event)
        assert len(store.events) == 1
        assert store.events[0] == event

    def test_append_multiple_events(self, store):
        """Test appending multiple events"""
        events = [
            Event(
                timestamp=datetime.now() + timedelta(seconds=i),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0 + i},
            )
            for i in range(10)
        ]

        for event in events:
            store.append(event)

        assert len(store.events) == 10

    def test_events_ordered_by_timestamp(self, store):
        """Test that events are stored in insertion order"""
        now = datetime.now()
        events = [
            Event(
                timestamp=now + timedelta(seconds=i),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0 + i},
            )
            for i in range(5)
        ]

        for event in events:
            store.append(event)

        for i, stored_event in enumerate(store.events):
            assert stored_event.timestamp == events[i].timestamp

    def test_get_event_by_index(self, store):
        """Test retrieving an event by index"""
        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
        )

        store.append(event)
        retrieved = store.get_event(0)

        assert retrieved == event

    def test_get_event_invalid_index(self, store):
        """Test retrieving an event with invalid index raises error"""
        with pytest.raises(IndexError):
            store.get_event(0)

    def test_get_last_event(self, store):
        """Test getting the most recent event"""
        events = [
            Event(
                timestamp=datetime.now() + timedelta(seconds=i),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0 + i},
            )
            for i in range(5)
        ]

        for event in events:
            store.append(event)

        last = store.get_last_event()
        assert last == events[-1]

    def test_get_last_event_empty_store(self, store):
        """Test getting last event from empty store"""
        last = store.get_last_event()
        assert last is None

    def test_count_events(self, store):
        """Test counting events in store"""
        for i in range(10):
            event = Event(
                timestamp=datetime.now() + timedelta(seconds=i),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0 + i},
            )
            store.append(event)

        assert store.count() == 10

    def test_clear_store(self, store):
        """Test clearing all events from store"""
        for i in range(10):
            event = Event(
                timestamp=datetime.now() + timedelta(seconds=i),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0 + i},
            )
            store.append(event)

        store.clear()
        assert store.count() == 0


class TestEventQuery:
    """Tests for EventQuery - querying events"""

    @pytest.fixture
    def populated_store(self):
        """Create a store with test data"""
        store = EventStore()
        now = datetime.now()

        # Add market ticks
        for i in range(5):
            store.append(
                Event(
                    timestamp=now + timedelta(seconds=i),
                    event_type=EventType.MARKET_TICK,
                    agent_id="agent_001",
                    data={"price": 43000.0 + i * 100},
                )
            )

        # Add agent decisions
        for i in range(3):
            store.append(
                Event(
                    timestamp=now + timedelta(seconds=5 + i),
                    event_type=EventType.AGENT_DECISION,
                    agent_id="agent_002",
                    data={"decision": "BUY", "confidence": 0.75 + i * 0.05},
                )
            )

        # Add orders
        for i in range(2):
            store.append(
                Event(
                    timestamp=now + timedelta(seconds=10 + i),
                    event_type=EventType.ORDER_PLACED,
                    agent_id="agent_001",
                    data={"order_id": f"order_{i}", "size": 1.0 + i},
                )
            )

        return store, now

    def test_query_by_event_type(self, populated_store):
        """Test querying events by type"""
        store, now = populated_store
        query = EventQuery(store)

        market_ticks = query.by_type(EventType.MARKET_TICK)
        assert len(market_ticks) == 5

        decisions = query.by_type(EventType.AGENT_DECISION)
        assert len(decisions) == 3

    def test_query_by_agent_id(self, populated_store):
        """Test querying events by agent"""
        store, now = populated_store
        query = EventQuery(store)

        agent_001_events = query.by_agent("agent_001")
        assert len(agent_001_events) == 7  # 5 ticks + 2 orders

        agent_002_events = query.by_agent("agent_002")
        assert len(agent_002_events) == 3  # 3 decisions

    def test_query_by_time_range(self, populated_store):
        """Test querying events by timestamp range"""
        store, now = populated_store
        query = EventQuery(store)

        start = now + timedelta(seconds=2)
        end = now + timedelta(seconds=7)

        events_in_range = query.by_time_range(start, end)
        assert len(events_in_range) > 0
        for event in events_in_range:
            assert start <= event.timestamp <= end

    def test_query_by_time_range_empty(self, populated_store):
        """Test querying with time range that returns no events"""
        store, now = populated_store
        query = EventQuery(store)

        start = now + timedelta(hours=1)
        end = now + timedelta(hours=2)

        events = query.by_time_range(start, end)
        assert len(events) == 0

    def test_query_chain_type_and_agent(self, populated_store):
        """Test chaining multiple query filters"""
        store, now = populated_store
        query = EventQuery(store)

        # Agent 001 market ticks only
        ticks_agent_001 = (
            query.by_type(EventType.MARKET_TICK).by_agent("agent_001").results
        )
        assert len(ticks_agent_001) == 5

    def test_query_results_as_list(self, populated_store):
        """Test that query results can be accessed as list"""
        store, now = populated_store
        query = EventQuery(store)

        results = query.by_type(EventType.MARKET_TICK)
        assert len(results) == 5
        assert all(e.event_type == EventType.MARKET_TICK for e in results)

    def test_query_first_last(self, populated_store):
        """Test getting first and last result from query"""
        store, now = populated_store
        query = EventQuery(store)

        ticks = query.by_type(EventType.MARKET_TICK)
        first = ticks.first()
        last = ticks.last()

        assert first is not None
        assert last is not None
        assert first.timestamp < last.timestamp

    def test_query_first_empty_result(self, populated_store):
        """Test getting first result from empty query"""
        store, now = populated_store
        query = EventQuery(store)

        no_results = query.by_type(EventType.ERROR)
        first = no_results.first()

        assert first is None

    def test_query_limit(self, populated_store):
        """Test limiting query results"""
        store, now = populated_store
        query = EventQuery(store)

        ticks = query.by_type(EventType.MARKET_TICK).limit(2)
        assert len(ticks) == 2

    def test_query_offset(self, populated_store):
        """Test offsetting query results"""
        store, now = populated_store
        query = EventQuery(store)

        all_ticks = query.by_type(EventType.MARKET_TICK)
        offset_ticks = query.by_type(EventType.MARKET_TICK).offset(2)

        assert len(offset_ticks) == 3
        assert offset_ticks[0].timestamp == all_ticks[2].timestamp


class TestEventLogger:
    """Tests for EventLogger - SQLite-backed persistent storage"""

    @pytest.fixture
    def temp_db(self):
        """Create a temporary database file"""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        yield db_path
        # Cleanup - wait for connections to close
        import time

        time.sleep(0.1)
        if os.path.exists(db_path):
            try:
                os.unlink(db_path)
            except (PermissionError, OSError):
                pass  # Ignore cleanup errors on Windows

    def test_logger_creation(self, temp_db):
        """Test creating EventLogger with temporary database"""
        logger = EventLogger(db_path=temp_db)
        assert logger is not None

    def test_logger_log_event(self, temp_db):
        """Test logging an event to database"""
        logger = EventLogger(db_path=temp_db)

        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
        )

        logger.log(event)
        # Should not raise

    def test_logger_persist_and_retrieve(self, temp_db):
        """Test that logged events persist and can be retrieved"""
        logger1 = EventLogger(db_path=temp_db)

        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
        )

        logger1.log(event)

        # Create new logger instance with same database
        logger2 = EventLogger(db_path=temp_db)
        retrieved = logger2.query().by_type(EventType.MARKET_TICK).results

        assert len(retrieved) > 0

    def test_logger_log_multiple_events(self, temp_db):
        """Test logging multiple events"""
        logger = EventLogger(db_path=temp_db)

        for i in range(100):
            event = Event(
                timestamp=datetime.now() + timedelta(milliseconds=i),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0 + i},
            )
            logger.log(event)

        query_results = logger.query().by_type(EventType.MARKET_TICK)
        assert len(query_results) == 100

    def test_logger_query_by_type(self, temp_db):
        """Test querying logged events by type"""
        logger = EventLogger(db_path=temp_db)

        # Log different event types
        logger.log(
            Event(
                timestamp=datetime.now(),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0},
            )
        )

        logger.log(
            Event(
                timestamp=datetime.now(),
                event_type=EventType.AGENT_DECISION,
                agent_id="agent_002",
                data={"decision": "BUY"},
            )
        )

        ticks = logger.query().by_type(EventType.MARKET_TICK)
        decisions = logger.query().by_type(EventType.AGENT_DECISION)

        assert len(ticks) == 1
        assert len(decisions) == 1

    def test_logger_query_by_agent(self, temp_db):
        """Test querying logged events by agent"""
        logger = EventLogger(db_path=temp_db)

        for i in range(5):
            logger.log(
                Event(
                    timestamp=datetime.now() + timedelta(seconds=i),
                    event_type=EventType.MARKET_TICK,
                    agent_id="agent_001",
                    data={"price": 43000.0},
                )
            )

        for i in range(3):
            logger.log(
                Event(
                    timestamp=datetime.now() + timedelta(seconds=i),
                    event_type=EventType.AGENT_DECISION,
                    agent_id="agent_002",
                    data={"decision": "SELL"},
                )
            )

        agent_001_events = logger.query().by_agent("agent_001")
        agent_002_events = logger.query().by_agent("agent_002")

        assert len(agent_001_events) == 5
        assert len(agent_002_events) == 3

    def test_logger_query_by_time_range(self, temp_db):
        """Test querying logged events by time range"""
        logger = EventLogger(db_path=temp_db)
        now = datetime.now()

        for i in range(10):
            logger.log(
                Event(
                    timestamp=now + timedelta(seconds=i),
                    event_type=EventType.MARKET_TICK,
                    agent_id="agent_001",
                    data={"price": 43000.0},
                )
            )

        start = now + timedelta(seconds=2)
        end = now + timedelta(seconds=7)

        results = logger.query().by_time_range(start, end)
        assert len(results) > 0
        for event in results:
            assert start <= event.timestamp <= end

    def test_logger_concurrent_writes(self, temp_db):
        """Test that logger handles concurrent writes (thread-safe)"""
        import threading

        logger = EventLogger(db_path=temp_db)

        def write_events(agent_id: str, count: int):
            for i in range(count):
                logger.log(
                    Event(
                        timestamp=datetime.now(),
                        event_type=EventType.MARKET_TICK,
                        agent_id=agent_id,
                        data={"price": 43000.0 + i},
                    )
                )

        threads = []
        for i in range(5):
            t = threading.Thread(target=write_events, args=(f"agent_{i}", 20))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        all_events = logger.query().results
        assert len(all_events) >= 100  # At least 5 agents * 20 events

    def test_logger_replay_events(self, temp_db):
        """Test replaying logged events in order"""
        logger = EventLogger(db_path=temp_db)
        now = datetime.now()

        # Log events in specific order
        events_to_log = [
            Event(
                timestamp=now + timedelta(seconds=i),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0 + i * 100},
            )
            for i in range(10)
        ]

        for event in events_to_log:
            logger.log(event)

        # Replay in order
        replayed = logger.query().by_type(EventType.MARKET_TICK).results
        for i, event in enumerate(replayed):
            assert event.data["price"] == 43000.0 + i * 100

    def test_logger_event_data_integrity(self, temp_db):
        """Test that event data is preserved exactly"""
        logger = EventLogger(db_path=temp_db)

        original_data = {
            "price": 43123.456,
            "volume": 1234.567,
            "timestamp_ms": 1234567890,
            "nested": {"level1": {"level2": "value"}},
        }

        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data=original_data,
        )

        logger.log(event)

        retrieved = logger.query().by_type(EventType.MARKET_TICK).first()
        assert retrieved.data == original_data

    def test_logger_metadata_preservation(self, temp_db):
        """Test that event metadata is preserved"""
        logger = EventLogger(db_path=temp_db)

        original_metadata = {
            "source": "websocket",
            "stream": "ticker",
            "exchange": "BINANCE",
        }

        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
            metadata=original_metadata,
        )

        logger.log(event)

        retrieved = logger.query().by_type(EventType.MARKET_TICK).first()
        assert retrieved.metadata == original_metadata

    def test_logger_database_file_persists(self, temp_db):
        """Test that database file persists on disk"""
        logger = EventLogger(db_path=temp_db)

        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
        )

        logger.log(event)

        # Verify file exists and has content
        assert os.path.exists(temp_db)
        assert os.path.getsize(temp_db) > 0

    def test_logger_query_no_results(self, temp_db):
        """Test querying with no matching results"""
        logger = EventLogger(db_path=temp_db)

        logger.log(
            Event(
                timestamp=datetime.now(),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0},
            )
        )

        # Query for non-existent event type
        results = logger.query().by_type(EventType.ERROR)
        assert len(results) == 0

    def test_logger_large_data_payload(self, temp_db):
        """Test logging events with large data payloads"""
        logger = EventLogger(db_path=temp_db)

        large_data = {
            "prices": [43000.0 + i for i in range(1000)],
            "volumes": [100.0 + i for i in range(1000)],
            "metadata": {"description": "x" * 10000},
        }

        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data=large_data,
        )

        logger.log(event)

        retrieved = logger.query().by_type(EventType.MARKET_TICK).first()
        assert retrieved.data["prices"] == large_data["prices"]
        assert len(retrieved.data["metadata"]["description"]) == 10000

    def test_logger_duplicate_event_handling(self, temp_db):
        """Test handling of duplicate events (same timestamp, type, agent)"""
        logger = EventLogger(db_path=temp_db)

        timestamp = datetime.now()

        event1 = Event(
            timestamp=timestamp,
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
        )

        event2 = Event(
            timestamp=timestamp,
            event_type=EventType.MARKET_TICK,
            agent_id="agent_001",
            data={"price": 43000.0},
        )

        logger.log(event1)
        logger.log(event2)

        # Should both be logged (not deduplicated)
        results = logger.query().by_type(EventType.MARKET_TICK)
        assert len(results) == 2

    def test_logger_extreme_time_ranges(self, temp_db):
        """Test querying with extreme time ranges"""
        logger = EventLogger(db_path=temp_db)

        past = datetime(2020, 1, 1)
        future = datetime(2030, 12, 31)

        logger.log(
            Event(
                timestamp=datetime(2025, 6, 1),
                event_type=EventType.MARKET_TICK,
                agent_id="agent_001",
                data={"price": 43000.0},
            )
        )

        results = logger.query().by_time_range(past, future)
        assert len(results) == 1


class TestEventLoggerIntegration:
    """Integration tests for complete event logging workflow"""

    @pytest.fixture
    def temp_db(self):
        """Create a temporary database file"""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        yield db_path
        # Cleanup - wait for connections to close
        import time

        time.sleep(0.1)
        if os.path.exists(db_path):
            try:
                os.unlink(db_path)
            except (PermissionError, OSError):
                pass  # Ignore cleanup errors on Windows

    def test_complete_trading_workflow_logging(self, temp_db):
        """Test logging a complete trading workflow"""
        logger = EventLogger(db_path=temp_db)
        now = datetime.now()

        # 1. Market tick
        logger.log(
            Event(
                timestamp=now,
                event_type=EventType.MARKET_TICK,
                agent_id="system",
                data={"price": 43000.0, "volume": 100.0},
            )
        )

        # 2. Agent decision
        logger.log(
            Event(
                timestamp=now + timedelta(milliseconds=10),
                event_type=EventType.AGENT_DECISION,
                agent_id="momentum_agent",
                data={"decision": "BUY", "confidence": 0.85},
            )
        )

        # 3. Order placed
        logger.log(
            Event(
                timestamp=now + timedelta(milliseconds=50),
                event_type=EventType.ORDER_PLACED,
                agent_id="system",
                data={"order_id": "ord_001", "size": 1.0, "price": 43000.0},
            )
        )

        # 4. Order filled
        logger.log(
            Event(
                timestamp=now + timedelta(milliseconds=100),
                event_type=EventType.ORDER_FILLED,
                agent_id="system",
                data={"order_id": "ord_001", "filled_price": 43005.0},
            )
        )

        # Verify workflow
        ticks = logger.query().by_type(EventType.MARKET_TICK)
        decisions = logger.query().by_type(EventType.AGENT_DECISION)
        placed = logger.query().by_type(EventType.ORDER_PLACED)
        filled = logger.query().by_type(EventType.ORDER_FILLED)

        assert len(ticks) == 1
        assert len(decisions) == 1
        assert len(placed) == 1
        assert len(filled) == 1

    def test_multi_agent_coordination_logging(self, temp_db):
        """Test logging multi-agent coordination"""
        logger = EventLogger(db_path=temp_db)
        now = datetime.now()

        agents = ["momentum_agent", "mean_reversion_agent", "volume_agent"]

        for i, agent_id in enumerate(agents):
            logger.log(
                Event(
                    timestamp=now + timedelta(milliseconds=i * 10),
                    event_type=EventType.AGENT_DECISION,
                    agent_id=agent_id,
                    data={"decision": "BUY", "confidence": 0.70 + i * 0.05},
                )
            )

        # Verify all agents logged
        for agent_id in agents:
            agent_events = logger.query().by_agent(agent_id)
            assert len(agent_events) == 1

    def test_error_event_logging(self, temp_db):
        """Test logging error events"""
        logger = EventLogger(db_path=temp_db)

        logger.log(
            Event(
                timestamp=datetime.now(),
                event_type=EventType.ERROR,
                agent_id="system",
                data={
                    "error_type": "ConnectionError",
                    "message": "Failed to connect to exchange",
                    "traceback": "...",
                },
            )
        )

        errors = logger.query().by_type(EventType.ERROR)
        assert len(errors) == 1
        assert errors[0].data["error_type"] == "ConnectionError"
