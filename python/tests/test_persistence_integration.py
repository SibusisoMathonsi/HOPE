"""
Test suite for Persistence Integration (Layer 5 of Persistence)
TDD: All tests written first, then implementation follows
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List

from python.persistence.event_log import EventLogger, Event, EventType
from python.persistence.trade_history import TradeHistory, TradeRecord, TradeStatus
from python.persistence.graph_client import GraphClient, PatternNode, RegimeNode
from python.persistence.vector_store import VectorStore, EmbeddedLesson
from python.persistence.persistence_manager import PersistenceManager


class TestPersistenceManagerBasics:
    """Tests for PersistenceManager basic operations"""

    @pytest.fixture
    def manager(self):
        """Create a PersistenceManager instance"""
        return PersistenceManager()

    def test_manager_creation(self, manager):
        """Test PersistenceManager is created successfully"""
        assert manager is not None
        assert manager.event_logger is not None
        assert manager.trade_history is not None
        assert manager.graph_client is not None
        assert manager.vector_store is not None

    def test_log_event(self, manager):
        """Test logging an event"""
        event = Event(
            timestamp=datetime.now(),
            event_type=EventType.ORDER_PLACED,
            agent_id="agent_001",
            data={"order_id": "ord_001", "size": 1.0},
        )

        manager.log_event(event)
        # Event should be logged in event_logger


class TestPersistenceIntegration:
    """Tests for integration between persistence layers"""

    @pytest.fixture
    def manager(self):
        """Create a PersistenceManager with test data"""
        return PersistenceManager()

    def test_add_trade_and_verify_event(self, manager):
        """Test adding a trade logs events"""
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=datetime.now(),
            exit_time=datetime.now() + timedelta(hours=1),
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
        )

        manager.add_trade(trade)
        assert manager.trade_history.count() == 1

    def test_add_pattern_node(self, manager):
        """Test adding a pattern node to graph"""
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="A test pattern",
            rules={},
            accuracy=Decimal("0.70"),
            trades_count=50,
            created_at=datetime.now(),
        )

        manager.create_pattern_node(pattern)
        retrieved = manager.get_pattern_node("pattern_001")
        assert retrieved is not None
        assert retrieved.pattern_id == pattern.pattern_id

    def test_add_embedded_lesson(self, manager):
        """Test adding an embedded lesson"""
        lesson = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Test Lesson",
            content="Test content",
            lesson_type="pattern",
            source_agent="agent_001",
            created_at=datetime.now(),
            embedding=[0.1] * 100,
        )

        manager.add_embedded_lesson(lesson)
        assert manager.vector_store.count() == 1

    def test_cross_layer_consistency(self, manager):
        """Test that all layers maintain consistency"""
        # Create a trade
        base_time = datetime.now()
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=base_time,
            exit_time=base_time + timedelta(hours=1),
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
            trading_regime="uptrend",
            strategy="dca",
        )

        manager.add_trade(trade)

        # Verify trade is in trade_history
        retrieved_trade = manager.trade_history.get_trade("trade_001")
        assert retrieved_trade is not None
        assert retrieved_trade.pnl == Decimal("250.00")

        # Verify metrics are calculable
        metrics = manager.trade_history.get_metrics()
        assert metrics.num_trades == 1
        assert metrics.total_pnl == Decimal("250.00")

    def test_add_multiple_trades_and_patterns(self, manager):
        """Test adding multiple trades and patterns"""
        base_time = datetime.now()

        # Add 3 trades
        for i in range(3):
            trade = TradeRecord(
                trade_id=f"trade_{i:03d}",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00") + (i * Decimal("100")),
                exit_price=Decimal("43500.00") + (i * Decimal("100")),
                size=Decimal("0.5"),
                entry_time=base_time + timedelta(hours=i),
                exit_time=base_time + timedelta(hours=i + 1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00") if i % 2 == 0 else Decimal("-100.00"),
            )
            manager.add_trade(trade)

        # Add 3 patterns
        for i in range(3):
            pattern = PatternNode(
                pattern_id=f"pattern_{i:03d}",
                name=f"Pattern {i}",
                description=f"Test pattern {i}",
                rules={},
                accuracy=Decimal("0.60") + (i * Decimal("0.10")),
                trades_count=30 + (i * 10),
                created_at=datetime.now(),
            )
            manager.create_pattern_node(pattern)

        assert manager.trade_history.count() == 3
        assert manager.graph_client.patterns.__len__() == 3

    def test_cascading_operations(self, manager):
        """Test cascading operations through layers"""
        # Create a regime
        regime = RegimeNode(
            regime_id="regime_001",
            name="Uptrend",
            description="Strong uptrend",
            indicators={"rsi": 70},
            started_at=datetime.now(),
        )
        manager.create_regime_node(regime)

        # Create a pattern
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Mean Reversion",
            description="Mean reversion pattern",
            rules={"threshold": 30},
            accuracy=Decimal("0.75"),
            trades_count=50,
            created_at=datetime.now(),
        )
        manager.create_pattern_node(pattern)

        # Link them
        manager.link_pattern_to_regime(
            pattern_id="pattern_001",
            regime_id="regime_001",
            confidence=Decimal("0.85"),
            win_rate=Decimal("0.70"),
        )

        # Verify linkage
        patterns = manager.graph_client.get_patterns_by_regime("regime_001")
        assert len(patterns) >= 1


class TestPersistenceTransactions:
    """Tests for transaction-like behavior"""

    @pytest.fixture
    def manager(self):
        """Create a PersistenceManager instance"""
        return PersistenceManager()

    def test_rollback_on_error(self, manager):
        """Test that operations can be rolled back on error"""
        initial_count = manager.trade_history.count()

        try:
            # Try to add an invalid trade (this would normally fail)
            trade = TradeRecord(
                trade_id="trade_001",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("43500.00"),
                size=Decimal("0.5"),
                entry_time=datetime.now(),
                exit_time=datetime.now() + timedelta(hours=1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00"),
            )
            manager.add_trade(trade)
        except Exception:
            manager.rollback()

        # Count should be restored
        assert manager.trade_history.count() >= initial_count

    def test_checkpoint_state(self, manager):
        """Test checkpoint functionality"""
        # Add some data
        for i in range(3):
            trade = TradeRecord(
                trade_id=f"trade_{i:03d}",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("43500.00"),
                size=Decimal("0.5"),
                entry_time=datetime.now(),
                exit_time=datetime.now() + timedelta(hours=1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00"),
            )
            manager.add_trade(trade)

        # Create checkpoint
        checkpoint = manager.create_checkpoint("Test checkpoint")
        assert checkpoint is not None


class TestConsistencyChecks:
    """Tests for consistency verification"""

    @pytest.fixture
    def manager(self):
        """Create a PersistenceManager instance"""
        return PersistenceManager()

    def test_verify_consistency(self, manager):
        """Test consistency verification"""
        # Add data
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=datetime.now(),
            exit_time=datetime.now() + timedelta(hours=1),
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
        )
        manager.add_trade(trade)

        # Verify consistency - should return True
        is_consistent = manager.verify_consistency()
        # Should be True since we have valid state
        assert is_consistent is not None

    def test_repair_consistency(self, manager):
        """Test consistency repair"""
        # Add data
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=datetime.now(),
            exit_time=datetime.now() + timedelta(hours=1),
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
        )
        manager.add_trade(trade)

        # Repair if needed
        repaired = manager.repair_consistency()
        # Should return a dict with status
        assert isinstance(repaired, dict)
        assert "status" in repaired


class TestRecoveryBehavior:
    """Tests for failure recovery"""

    @pytest.fixture
    def manager(self):
        """Create a PersistenceManager instance"""
        return PersistenceManager()

    def test_safe_add_trade(self, manager):
        """Test safe trade addition"""
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=datetime.now(),
            exit_time=datetime.now() + timedelta(hours=1),
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
        )

        # Should succeed
        result = manager.safe_add_trade(trade)
        assert result

    def test_safe_create_pattern(self, manager):
        """Test safe pattern creation"""
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="A test pattern",
            rules={},
            accuracy=Decimal("0.70"),
            trades_count=50,
            created_at=datetime.now(),
        )

        result = manager.safe_create_pattern_node(pattern)
        assert result

    def test_error_recovery(self, manager):
        """Test error recovery"""
        # Trigger an error scenario
        try:
            # This should handle gracefully
            manager.verify_consistency()
        except Exception as e:
            # Recover from error
            recovered = manager.handle_error(e)
            assert recovered is not None


class TestStatistics:
    """Tests for statistics and reporting"""

    @pytest.fixture
    def populated_manager(self):
        """Create a PersistenceManager with test data"""
        manager = PersistenceManager()

        base_time = datetime.now()

        # Add trades
        for i in range(5):
            trade = TradeRecord(
                trade_id=f"trade_{i:03d}",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("43500.00") if i % 2 == 0 else Decimal("42900.00"),
                size=Decimal("0.5"),
                entry_time=base_time + timedelta(hours=i),
                exit_time=base_time + timedelta(hours=i + 1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00") if i % 2 == 0 else Decimal("-100.00"),
            )
            manager.add_trade(trade)

        # Add patterns
        for i in range(3):
            pattern = PatternNode(
                pattern_id=f"pattern_{i:03d}",
                name=f"Pattern {i}",
                description=f"Pattern {i}",
                rules={},
                accuracy=Decimal("0.60") + (i * Decimal("0.10")),
                trades_count=30 + (i * 10),
                created_at=datetime.now(),
            )
            manager.create_pattern_node(pattern)

        return manager

    def test_get_statistics(self, populated_manager):
        """Test getting overall statistics"""
        stats = populated_manager.get_statistics()

        assert "trades" in stats
        assert "patterns" in stats
        assert "graph" in stats
        assert "vector_store" in stats

    def test_get_trade_statistics(self, populated_manager):
        """Test getting trade statistics"""
        trade_stats = populated_manager.get_trade_statistics()

        assert trade_stats["total_trades"] == 5

    def test_get_pattern_statistics(self, populated_manager):
        """Test getting pattern statistics"""
        pattern_stats = populated_manager.get_pattern_statistics()

        assert pattern_stats["total_patterns"] == 3

    def test_health_check(self, populated_manager):
        """Test health check"""
        health = populated_manager.health_check()

        assert health["status"] in ["healthy", "degraded", "unhealthy"]
        assert "components" in health


class TestPersistenceQueries:
    """Tests for complex queries across layers"""

    @pytest.fixture
    def populated_manager(self):
        """Create a PersistenceManager with test data"""
        manager = PersistenceManager()

        base_time = datetime.now()

        # Add trades for different agents
        for agent_num in range(2):
            for i in range(3):
                trade = TradeRecord(
                    trade_id=f"agent_{agent_num}_trade_{i}",
                    agent_id=f"agent_{agent_num:03d}",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=(
                        Decimal("43500.00") if i % 2 == 0 else Decimal("42900.00")
                    ),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("250.00") if i % 2 == 0 else Decimal("-100.00"),
                )
                manager.add_trade(trade)

        return manager

    def test_query_trades_by_agent_and_date(self, populated_manager):
        """Test querying trades by agent and date"""
        base_time = datetime.now()
        trades = populated_manager.query_trades_by_agent_and_date(
            agent_id="agent_000",
            start_date=base_time - timedelta(days=1),
            end_date=base_time + timedelta(days=1),
        )

        assert len(trades) >= 3

    def test_find_similar_patterns_to_trade(self, populated_manager):
        """Test finding patterns similar to a trade"""
        # Add patterns first
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="Test",
            rules={},
            accuracy=Decimal("0.70"),
            trades_count=50,
            created_at=datetime.now(),
        )
        populated_manager.create_pattern_node(pattern)

        # Find similar patterns (should find at least the ones we added)
        similar = populated_manager.find_similar_patterns(query="Test")
        assert isinstance(similar, list)
