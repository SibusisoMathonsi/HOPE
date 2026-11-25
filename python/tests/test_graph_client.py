"""
Test suite for Neo4j Knowledge Graph (Layer 3 of Persistence)
TDD: All tests written first, then implementation follows
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Dict

from python.persistence.graph_client import (
    GraphClient,
    PatternNode,
    RegimeNode,
    InstrumentNode,
    NodeType,
)


class TestPatternNode:
    """Tests for PatternNode"""

    def test_pattern_node_creation(self):
        """Test creating a PatternNode"""
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Mean Reversion at Support",
            description="Detects mean reversion at support levels",
            rules={"support_level": 42000, "rsi_threshold": 30},
            accuracy=Decimal("0.72"),
            trades_count=50,
            created_at=datetime.now(),
        )

        assert pattern.pattern_id == "pattern_001"
        assert pattern.name == "Mean Reversion at Support"
        assert pattern.accuracy == Decimal("0.72")
        assert pattern.trades_count == 50

    def test_pattern_node_trust_tier(self):
        """Test trust tier calculation"""
        pattern_high = PatternNode(
            pattern_id="pattern_001",
            name="High Accuracy Pattern",
            description="A pattern with high accuracy",
            rules={},
            accuracy=Decimal("0.85"),
            trades_count=100,
            created_at=datetime.now(),
        )

        pattern_medium = PatternNode(
            pattern_id="pattern_002",
            name="Medium Accuracy Pattern",
            description="A pattern with medium accuracy",
            rules={},
            accuracy=Decimal("0.65"),
            trades_count=50,
            created_at=datetime.now(),
        )

        pattern_low = PatternNode(
            pattern_id="pattern_003",
            name="Low Accuracy Pattern",
            description="A pattern with low accuracy",
            rules={},
            accuracy=Decimal("0.40"),
            trades_count=20,
            created_at=datetime.now(),
        )

        # High accuracy, many trades = Tier 1
        assert pattern_high.get_trust_tier() == "TIER_1"
        # Medium accuracy with 50 trades = Tier 2
        assert pattern_medium.get_trust_tier() == "TIER_2"
        # Low accuracy = Tier 3
        assert pattern_low.get_trust_tier() == "TIER_3"

    def test_pattern_node_update_accuracy(self):
        """Test updating pattern accuracy"""
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="Test",
            rules={},
            accuracy=Decimal("0.50"),
            trades_count=10,
            created_at=datetime.now(),
        )

        pattern.update_accuracy(Decimal("0.60"), 5)
        # Should average the accuracies weighted by trade count
        expected = (
            Decimal("0.50") * Decimal("10") + Decimal("0.60") * Decimal("5")
        ) / Decimal("15")
        assert pattern.accuracy == expected
        assert pattern.trades_count == 15


class TestRegimeNode:
    """Tests for RegimeNode"""

    def test_regime_node_creation(self):
        """Test creating a RegimeNode"""
        regime = RegimeNode(
            regime_id="regime_001",
            name="Uptrend",
            description="Strong upward price movement",
            indicators={"rsi": 70, "trend_slope": 0.5},
            started_at=datetime.now(),
        )

        assert regime.regime_id == "regime_001"
        assert regime.name == "Uptrend"
        assert regime.indicators["rsi"] == 70

    def test_regime_node_duration(self):
        """Test calculating regime duration"""
        start = datetime.now()
        regime = RegimeNode(
            regime_id="regime_001",
            name="Uptrend",
            description="Strong upward price movement",
            indicators={},
            started_at=start,
            ended_at=start + timedelta(hours=2),
        )

        duration = regime.get_duration()
        assert duration == timedelta(hours=2)

    def test_regime_node_active_status(self):
        """Test checking if regime is active"""
        regime_active = RegimeNode(
            regime_id="regime_001",
            name="Uptrend",
            description="Strong upward price movement",
            indicators={},
            started_at=datetime.now(),
            ended_at=None,
        )

        regime_ended = RegimeNode(
            regime_id="regime_002",
            name="Downtrend",
            description="Strong downward price movement",
            indicators={},
            started_at=datetime.now() - timedelta(hours=2),
            ended_at=datetime.now(),
        )

        assert regime_active.is_active()
        assert not regime_ended.is_active()


class TestInstrumentNode:
    """Tests for InstrumentNode"""

    def test_instrument_node_creation(self):
        """Test creating an InstrumentNode"""
        instrument = InstrumentNode(
            symbol="BTC-USD",
            name="Bitcoin USD",
            asset_class="Crypto",
            current_price=Decimal("43500.00"),
            updated_at=datetime.now(),
        )

        assert instrument.symbol == "BTC-USD"
        assert instrument.name == "Bitcoin USD"
        assert instrument.current_price == Decimal("43500.00")

    def test_instrument_node_update_price(self):
        """Test updating instrument price"""
        instrument = InstrumentNode(
            symbol="BTC-USD",
            name="Bitcoin USD",
            asset_class="Crypto",
            current_price=Decimal("43000.00"),
            updated_at=datetime.now(),
        )

        instrument.update_price(Decimal("43500.00"))
        assert instrument.current_price == Decimal("43500.00")


class TestGraphClientBasics:
    """Tests for GraphClient basic operations"""

    @pytest.fixture
    def client(self):
        """Create a GraphClient instance"""
        # Using in-memory mode for testing
        return GraphClient(neo4j_uri=None, use_memory=True)

    def test_client_creation(self, client):
        """Test GraphClient is created successfully"""
        assert client is not None

    def test_create_pattern_node(self, client):
        """Test creating a pattern node"""
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="A test pattern",
            rules={"threshold": 30},
            accuracy=Decimal("0.70"),
            trades_count=50,
            created_at=datetime.now(),
        )

        created = client.create_pattern_node(pattern)
        assert created.pattern_id == pattern.pattern_id
        assert created.name == pattern.name

    def test_get_pattern_node(self, client):
        """Test retrieving a pattern node"""
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="A test pattern",
            rules={},
            accuracy=Decimal("0.70"),
            trades_count=50,
            created_at=datetime.now(),
        )

        client.create_pattern_node(pattern)
        retrieved = client.get_pattern_node("pattern_001")

        assert retrieved is not None
        assert retrieved.pattern_id == pattern.pattern_id
        assert retrieved.name == pattern.name

    def test_get_pattern_node_not_found(self, client):
        """Test retrieving non-existent pattern returns None"""
        retrieved = client.get_pattern_node("non_existent")
        assert retrieved is None

    def test_update_pattern_node(self, client):
        """Test updating a pattern node"""
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="A test pattern",
            rules={},
            accuracy=Decimal("0.70"),
            trades_count=50,
            created_at=datetime.now(),
        )

        client.create_pattern_node(pattern)

        # Update accuracy
        pattern.accuracy = Decimal("0.75")
        updated = client.update_pattern_node(pattern)

        retrieved = client.get_pattern_node("pattern_001")
        assert retrieved.accuracy == Decimal("0.75")

    def test_create_regime_node(self, client):
        """Test creating a regime node"""
        regime = RegimeNode(
            regime_id="regime_001",
            name="Uptrend",
            description="Strong uptrend",
            indicators={"rsi": 70},
            started_at=datetime.now(),
        )

        created = client.create_regime_node(regime)
        assert created.regime_id == regime.regime_id
        assert created.name == regime.name

    def test_get_regime_node(self, client):
        """Test retrieving a regime node"""
        regime = RegimeNode(
            regime_id="regime_001",
            name="Uptrend",
            description="Strong uptrend",
            indicators={},
            started_at=datetime.now(),
        )

        client.create_regime_node(regime)
        retrieved = client.get_regime_node("regime_001")

        assert retrieved is not None
        assert retrieved.regime_id == regime.regime_id

    def test_create_instrument_node(self, client):
        """Test creating an instrument node"""
        instrument = InstrumentNode(
            symbol="BTC-USD",
            name="Bitcoin USD",
            asset_class="Crypto",
            current_price=Decimal("43500.00"),
            updated_at=datetime.now(),
        )

        created = client.create_instrument_node(instrument)
        assert created.symbol == instrument.symbol

    def test_get_instrument_node(self, client):
        """Test retrieving an instrument node"""
        instrument = InstrumentNode(
            symbol="BTC-USD",
            name="Bitcoin USD",
            asset_class="Crypto",
            current_price=Decimal("43500.00"),
            updated_at=datetime.now(),
        )

        client.create_instrument_node(instrument)
        retrieved = client.get_instrument_node("BTC-USD")

        assert retrieved is not None
        assert retrieved.symbol == instrument.symbol


class TestGraphClientRelationships:
    """Tests for GraphClient relationship management"""

    @pytest.fixture
    def client_with_nodes(self):
        """Create a GraphClient with test nodes"""
        client = GraphClient(neo4j_uri=None, use_memory=True)

        # Create nodes
        pattern = PatternNode(
            pattern_id="pattern_001",
            name="Test Pattern",
            description="Test",
            rules={},
            accuracy=Decimal("0.70"),
            trades_count=50,
            created_at=datetime.now(),
        )
        client.create_pattern_node(pattern)

        regime = RegimeNode(
            regime_id="regime_001",
            name="Uptrend",
            description="Uptrend",
            indicators={},
            started_at=datetime.now(),
        )
        client.create_regime_node(regime)

        instrument = InstrumentNode(
            symbol="BTC-USD",
            name="Bitcoin USD",
            asset_class="Crypto",
            current_price=Decimal("43500.00"),
            updated_at=datetime.now(),
        )
        client.create_instrument_node(instrument)

        return client

    def test_link_pattern_to_regime(self, client_with_nodes):
        """Test linking a pattern to a regime"""
        linked = client_with_nodes.link_pattern_to_regime(
            pattern_id="pattern_001",
            regime_id="regime_001",
            confidence=Decimal("0.85"),
            win_rate=Decimal("0.70"),
        )

        assert linked

    def test_link_pattern_to_instrument(self, client_with_nodes):
        """Test linking a pattern to an instrument"""
        linked = client_with_nodes.link_pattern_to_instrument(
            pattern_id="pattern_001",
            symbol="BTC-USD",
            confidence=Decimal("0.80"),
        )

        assert linked

    def test_get_patterns_by_regime(self, client_with_nodes):
        """Test getting patterns associated with a regime"""
        client_with_nodes.link_pattern_to_regime(
            pattern_id="pattern_001",
            regime_id="regime_001",
            confidence=Decimal("0.85"),
            win_rate=Decimal("0.70"),
        )

        patterns = client_with_nodes.get_patterns_by_regime("regime_001")
        assert len(patterns) >= 1

    def test_get_patterns_by_instrument(self, client_with_nodes):
        """Test getting patterns associated with an instrument"""
        client_with_nodes.link_pattern_to_instrument(
            pattern_id="pattern_001",
            symbol="BTC-USD",
            confidence=Decimal("0.80"),
        )

        patterns = client_with_nodes.get_patterns_by_instrument("BTC-USD")
        assert len(patterns) >= 1


class TestGraphClientSearch:
    """Tests for GraphClient search functionality"""

    @pytest.fixture
    def populated_client(self):
        """Create a GraphClient with multiple patterns"""
        client = GraphClient(neo4j_uri=None, use_memory=True)

        # Create multiple patterns
        for i in range(5):
            pattern = PatternNode(
                pattern_id=f"pattern_{i:03d}",
                name=f"Pattern {i}",
                description=f"Test pattern {i}",
                rules={},
                accuracy=Decimal("0.50") + (i * Decimal("0.10")),
                trades_count=10 + (i * 10),
                created_at=datetime.now(),
            )
            client.create_pattern_node(pattern)

        return client

    def test_search_patterns_by_accuracy(self, populated_client):
        """Test searching patterns by accuracy threshold"""
        patterns = populated_client.search_patterns_by_accuracy(
            min_accuracy=Decimal("0.70")
        )

        # Should find patterns with accuracy >= 0.70
        for pattern in patterns:
            assert pattern.accuracy >= Decimal("0.70")

    def test_search_patterns_by_trades(self, populated_client):
        """Test searching patterns by minimum trade count"""
        patterns = populated_client.search_patterns_by_trades(min_trades=30)

        # Should find patterns with at least 30 trades
        for pattern in patterns:
            assert pattern.trades_count >= 30

    def test_search_patterns_by_name(self, populated_client):
        """Test searching patterns by name"""
        patterns = populated_client.search_patterns_by_name("Pattern 1")

        # Should find patterns containing "Pattern 1"
        assert len(patterns) > 0


class TestGraphClientAnalytics:
    """Tests for GraphClient analytics functionality"""

    @pytest.fixture
    def client(self):
        """Create a GraphClient instance"""
        return GraphClient(neo4j_uri=None, use_memory=True)

    def test_get_top_patterns_by_accuracy(self, client):
        """Test getting top patterns by accuracy"""
        for i in range(5):
            pattern = PatternNode(
                pattern_id=f"pattern_{i:03d}",
                name=f"Pattern {i}",
                description=f"Test pattern {i}",
                rules={},
                accuracy=Decimal("0.50") + (i * Decimal("0.10")),
                trades_count=10 + (i * 10),
                created_at=datetime.now(),
            )
            client.create_pattern_node(pattern)

        top = client.get_top_patterns_by_accuracy(limit=3)
        assert len(top) <= 3

        # Should be sorted by accuracy descending
        for i in range(len(top) - 1):
            assert top[i].accuracy >= top[i + 1].accuracy

    def test_cross_regime_pattern_discovery(self, client):
        """Test discovering patterns that work across regimes"""
        # Create patterns
        for i in range(3):
            pattern = PatternNode(
                pattern_id=f"pattern_{i:03d}",
                name=f"Pattern {i}",
                description=f"Test pattern {i}",
                rules={},
                accuracy=Decimal("0.70"),
                trades_count=50,
                created_at=datetime.now(),
            )
            client.create_pattern_node(pattern)

        # Create regimes
        for i in range(2):
            regime = RegimeNode(
                regime_id=f"regime_{i:03d}",
                name=f"Regime {i}",
                description=f"Test regime {i}",
                indicators={},
                started_at=datetime.now(),
            )
            client.create_regime_node(regime)

        # Link patterns to regimes
        for p_id in ["pattern_000", "pattern_001", "pattern_002"]:
            client.link_pattern_to_regime(
                pattern_id=p_id,
                regime_id="regime_000",
                confidence=Decimal("0.80"),
                win_rate=Decimal("0.70"),
            )
            client.link_pattern_to_regime(
                pattern_id=p_id,
                regime_id="regime_001",
                confidence=Decimal("0.75"),
                win_rate=Decimal("0.68"),
            )

        # Find patterns that work in multiple regimes
        cross_regime = client.find_cross_regime_patterns()
        assert len(cross_regime) > 0

    def test_pattern_clustering(self, client):
        """Test pattern clustering by similarity"""
        # Create similar patterns
        for i in range(3):
            pattern = PatternNode(
                pattern_id=f"similar_pattern_{i:03d}",
                name=f"Similar Pattern {i}",
                description="Similar trading pattern",
                rules={"base_rule": "mean_reversion"},
                accuracy=Decimal("0.70"),
                trades_count=50,
                created_at=datetime.now(),
            )
            client.create_pattern_node(pattern)

        # Create dissimilar patterns
        for i in range(2):
            pattern = PatternNode(
                pattern_id=f"different_pattern_{i:03d}",
                name=f"Different Pattern {i}",
                description="Different trading pattern",
                rules={"base_rule": "trend_following"},
                accuracy=Decimal("0.65"),
                trades_count=40,
                created_at=datetime.now(),
            )
            client.create_pattern_node(pattern)

        clusters = client.cluster_patterns_by_similarity()
        # Should have at least 1 cluster (all similar patterns cluster together)
        assert len(clusters) >= 1
