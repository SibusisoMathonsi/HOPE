"""
Neo4j Knowledge Graph - Layer 3 of Persistence
Manages pattern nodes, market regimes, instruments, and their relationships
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import List, Optional, Dict, Tuple
from collections import defaultdict


class NodeType(Enum):
    """Types of nodes in the knowledge graph"""

    PATTERN = "pattern"
    REGIME = "regime"
    INSTRUMENT = "instrument"


@dataclass
class PatternNode:
    """Represents a trading pattern in the knowledge graph"""

    pattern_id: str
    name: str
    description: str
    rules: Dict[str, any]
    accuracy: Decimal
    trades_count: int
    created_at: datetime
    trust_tier: str = field(init=False)
    metadata: Dict[str, any] = field(default_factory=dict)

    def __post_init__(self):
        """Calculate trust tier after initialization"""
        self.trust_tier = self.get_trust_tier()

    def get_trust_tier(self) -> str:
        """
        Calculate trust tier based on accuracy and trade count

        Returns:
            Trust tier string (TIER_1, TIER_2, or TIER_3)
        """
        # Tier 1: High accuracy (>75%) with many trades (>80)
        if self.accuracy > Decimal("0.75") and self.trades_count > 80:
            return "TIER_1"
        # Tier 2: Medium accuracy (>55%) with reasonable trades (>30)
        elif self.accuracy > Decimal("0.55") and self.trades_count > 30:
            return "TIER_2"
        # Tier 3: Lower accuracy or fewer trades
        else:
            return "TIER_3"

    def update_accuracy(self, new_accuracy: Decimal, new_trades: int) -> None:
        """
        Update accuracy with weighted average

        Args:
            new_accuracy: New accuracy value
            new_trades: Number of new trades
        """
        # Weight by trade count
        total_trades = self.trades_count + new_trades
        self.accuracy = (
            (self.accuracy * Decimal(self.trades_count))
            + (new_accuracy * Decimal(new_trades))
        ) / Decimal(total_trades)
        self.trades_count = total_trades
        self.trust_tier = self.get_trust_tier()


@dataclass
class RegimeNode:
    """Represents a market regime in the knowledge graph"""

    regime_id: str
    name: str
    description: str
    indicators: Dict[str, any]
    started_at: datetime
    ended_at: Optional[datetime] = None
    metadata: Dict[str, any] = field(default_factory=dict)

    def get_duration(self) -> Optional[timedelta]:
        """
        Calculate regime duration

        Returns:
            timedelta if ended, None if ongoing
        """
        if self.ended_at is None:
            return None
        return self.ended_at - self.started_at

    def is_active(self) -> bool:
        """
        Check if regime is currently active

        Returns:
            True if regime has no end time
        """
        return self.ended_at is None


@dataclass
class InstrumentNode:
    """Represents a trading instrument in the knowledge graph"""

    symbol: str
    name: str
    asset_class: str
    current_price: Decimal
    updated_at: datetime
    metadata: Dict[str, any] = field(default_factory=dict)

    def update_price(self, new_price: Decimal) -> None:
        """
        Update the current price

        Args:
            new_price: New price value
        """
        self.current_price = new_price
        self.updated_at = datetime.now()


class GraphClient:
    """In-memory and Neo4j-backed knowledge graph client"""

    def __init__(self, neo4j_uri: Optional[str] = None, use_memory: bool = False):
        """
        Initialize GraphClient

        Args:
            neo4j_uri: URI for Neo4j connection (None for memory mode)
            use_memory: Whether to use in-memory storage
        """
        self.neo4j_uri = neo4j_uri
        self.use_memory = use_memory or (neo4j_uri is None)
        self.driver = None

        # In-memory storage
        self.patterns: Dict[str, PatternNode] = {}
        self.regimes: Dict[str, RegimeNode] = {}
        self.instruments: Dict[str, InstrumentNode] = {}

        # Relationships
        self.pattern_regime_links: Dict[str, List[Tuple[str, Decimal, Decimal]]] = (
            defaultdict(list)
        )
        self.pattern_instrument_links: Dict[str, List[Tuple[str, Decimal]]] = (
            defaultdict(list)
        )

    def create_pattern_node(self, pattern: PatternNode) -> PatternNode:
        """
        Create a pattern node

        Args:
            pattern: PatternNode to create

        Returns:
            Created PatternNode
        """
        self.patterns[pattern.pattern_id] = pattern
        return pattern

    def get_pattern_node(self, pattern_id: str) -> Optional[PatternNode]:
        """
        Get a pattern node by ID

        Args:
            pattern_id: ID of the pattern

        Returns:
            PatternNode if found, None otherwise
        """
        return self.patterns.get(pattern_id)

    def update_pattern_node(self, pattern: PatternNode) -> PatternNode:
        """
        Update a pattern node

        Args:
            pattern: Updated PatternNode

        Returns:
            Updated PatternNode
        """
        self.patterns[pattern.pattern_id] = pattern
        return pattern

    def delete_pattern_node(self, pattern_id: str) -> bool:
        """
        Delete a pattern node

        Args:
            pattern_id: ID of the pattern to delete

        Returns:
            True if deleted, False if not found
        """
        if pattern_id in self.patterns:
            del self.patterns[pattern_id]
            # Clean up relationships
            if pattern_id in self.pattern_regime_links:
                del self.pattern_regime_links[pattern_id]
            if pattern_id in self.pattern_instrument_links:
                del self.pattern_instrument_links[pattern_id]
            return True
        return False

    def create_regime_node(self, regime: RegimeNode) -> RegimeNode:
        """
        Create a regime node

        Args:
            regime: RegimeNode to create

        Returns:
            Created RegimeNode
        """
        self.regimes[regime.regime_id] = regime
        return regime

    def get_regime_node(self, regime_id: str) -> Optional[RegimeNode]:
        """
        Get a regime node by ID

        Args:
            regime_id: ID of the regime

        Returns:
            RegimeNode if found, None otherwise
        """
        return self.regimes.get(regime_id)

    def update_regime_node(self, regime: RegimeNode) -> RegimeNode:
        """
        Update a regime node

        Args:
            regime: Updated RegimeNode

        Returns:
            Updated RegimeNode
        """
        self.regimes[regime.regime_id] = regime
        return regime

    def create_instrument_node(self, instrument: InstrumentNode) -> InstrumentNode:
        """
        Create an instrument node

        Args:
            instrument: InstrumentNode to create

        Returns:
            Created InstrumentNode
        """
        self.instruments[instrument.symbol] = instrument
        return instrument

    def get_instrument_node(self, symbol: str) -> Optional[InstrumentNode]:
        """
        Get an instrument node by symbol

        Args:
            symbol: Instrument symbol

        Returns:
            InstrumentNode if found, None otherwise
        """
        return self.instruments.get(symbol)

    def update_instrument_node(self, instrument: InstrumentNode) -> InstrumentNode:
        """
        Update an instrument node

        Args:
            instrument: Updated InstrumentNode

        Returns:
            Updated InstrumentNode
        """
        self.instruments[instrument.symbol] = instrument
        return instrument

    def link_pattern_to_regime(
        self,
        pattern_id: str,
        regime_id: str,
        confidence: Decimal = Decimal("0.5"),
        win_rate: Decimal = Decimal("0.5"),
    ) -> bool:
        """
        Link a pattern to a regime

        Args:
            pattern_id: ID of the pattern
            regime_id: ID of the regime
            confidence: Confidence score for the link
            win_rate: Win rate for the pattern in this regime

        Returns:
            True if linked, False if pattern or regime not found
        """
        if pattern_id not in self.patterns or regime_id not in self.regimes:
            return False

        self.pattern_regime_links[pattern_id].append((regime_id, confidence, win_rate))
        return True

    def link_pattern_to_instrument(
        self, pattern_id: str, symbol: str, confidence: Decimal = Decimal("0.5")
    ) -> bool:
        """
        Link a pattern to an instrument

        Args:
            pattern_id: ID of the pattern
            symbol: Instrument symbol
            confidence: Confidence score for the link

        Returns:
            True if linked, False if pattern or instrument not found
        """
        if pattern_id not in self.patterns or symbol not in self.instruments:
            return False

        self.pattern_instrument_links[pattern_id].append((symbol, confidence))
        return True

    def get_patterns_by_regime(self, regime_id: str) -> List[PatternNode]:
        """
        Get all patterns associated with a regime

        Args:
            regime_id: ID of the regime

        Returns:
            List of PatternNodes
        """
        patterns = []
        for pattern_id, links in self.pattern_regime_links.items():
            for linked_regime_id, _, _ in links:
                if linked_regime_id == regime_id:
                    if pattern_id in self.patterns:
                        patterns.append(self.patterns[pattern_id])
                    break
        return patterns

    def get_patterns_by_instrument(self, symbol: str) -> List[PatternNode]:
        """
        Get all patterns associated with an instrument

        Args:
            symbol: Instrument symbol

        Returns:
            List of PatternNodes
        """
        patterns = []
        for pattern_id, links in self.pattern_instrument_links.items():
            for linked_symbol, _ in links:
                if linked_symbol == symbol:
                    if pattern_id in self.patterns:
                        patterns.append(self.patterns[pattern_id])
                    break
        return patterns

    def search_patterns_by_accuracy(
        self, min_accuracy: Decimal = Decimal("0.5")
    ) -> List[PatternNode]:
        """
        Search patterns by minimum accuracy

        Args:
            min_accuracy: Minimum accuracy threshold

        Returns:
            List of matching PatternNodes
        """
        return [p for p in self.patterns.values() if p.accuracy >= min_accuracy]

    def search_patterns_by_trades(self, min_trades: int = 10) -> List[PatternNode]:
        """
        Search patterns by minimum trade count

        Args:
            min_trades: Minimum number of trades

        Returns:
            List of matching PatternNodes
        """
        return [p for p in self.patterns.values() if p.trades_count >= min_trades]

    def search_patterns_by_name(self, name_query: str) -> List[PatternNode]:
        """
        Search patterns by name

        Args:
            name_query: Search query string

        Returns:
            List of matching PatternNodes
        """
        query_lower = name_query.lower()
        return [p for p in self.patterns.values() if query_lower in p.name.lower()]

    def get_top_patterns_by_accuracy(self, limit: int = 10) -> List[PatternNode]:
        """
        Get top patterns sorted by accuracy

        Args:
            limit: Maximum number of patterns to return

        Returns:
            List of top PatternNodes
        """
        sorted_patterns = sorted(
            self.patterns.values(), key=lambda p: p.accuracy, reverse=True
        )
        return sorted_patterns[:limit]

    def get_top_patterns_by_trades(self, limit: int = 10) -> List[PatternNode]:
        """
        Get top patterns sorted by trade count

        Args:
            limit: Maximum number of patterns to return

        Returns:
            List of top PatternNodes
        """
        sorted_patterns = sorted(
            self.patterns.values(), key=lambda p: p.trades_count, reverse=True
        )
        return sorted_patterns[:limit]

    def find_cross_regime_patterns(self) -> List[PatternNode]:
        """
        Find patterns that work across multiple regimes

        Returns:
            List of PatternNodes that work in multiple regimes
        """
        cross_regime = []
        for pattern_id, links in self.pattern_regime_links.items():
            # Patterns linked to 2+ regimes
            if len(set(regime_id for regime_id, _, _ in links)) >= 2:
                if pattern_id in self.patterns:
                    cross_regime.append(self.patterns[pattern_id])
        return cross_regime

    def cluster_patterns_by_similarity(self) -> List[List[PatternNode]]:
        """
        Cluster patterns by similarity of rules

        Returns:
            List of pattern clusters
        """
        clusters: List[List[PatternNode]] = []
        clustered_ids = set()

        for pattern in self.patterns.values():
            if pattern.pattern_id in clustered_ids:
                continue

            # Start a new cluster
            cluster = [pattern]
            clustered_ids.add(pattern.pattern_id)

            # Find similar patterns
            for other in self.patterns.values():
                if other.pattern_id in clustered_ids:
                    continue

                # Simple similarity: shared rule keys
                pattern_keys = set(pattern.rules.keys())
                other_keys = set(other.rules.keys())

                if pattern_keys and other_keys:
                    similarity = len(pattern_keys & other_keys) / len(
                        pattern_keys | other_keys
                    )
                    if similarity > 0.5:  # 50% similarity threshold
                        cluster.append(other)
                        clustered_ids.add(other.pattern_id)

            if cluster:
                clusters.append(cluster)

        return clusters

    def get_regime_statistics(self) -> Dict[str, any]:
        """
        Get statistics about regimes

        Returns:
            Dictionary with regime statistics
        """
        active_regimes = sum(1 for r in self.regimes.values() if r.is_active())
        total_regimes = len(self.regimes)

        return {
            "total_regimes": total_regimes,
            "active_regimes": active_regimes,
            "inactive_regimes": total_regimes - active_regimes,
        }

    def get_graph_statistics(self) -> Dict[str, any]:
        """
        Get overall graph statistics

        Returns:
            Dictionary with graph statistics
        """
        return {
            "total_patterns": len(self.patterns),
            "total_regimes": len(self.regimes),
            "total_instruments": len(self.instruments),
            "pattern_regime_links": sum(
                len(links) for links in self.pattern_regime_links.values()
            ),
            "pattern_instrument_links": sum(
                len(links) for links in self.pattern_instrument_links.values()
            ),
        }
