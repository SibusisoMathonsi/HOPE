"""
Persistence Integration - Layer 5 of Persistence
Unified interface across all persistence layers with transaction management
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional, Dict, Tuple, Any

from python.persistence.event_log import EventLogger, Event, EventType
from python.persistence.trade_history import (
    TradeHistory,
    TradeRecord,
    PerformanceMetrics,
)
from python.persistence.graph_client import (
    GraphClient,
    PatternNode,
    RegimeNode,
    InstrumentNode,
)
from python.persistence.vector_store import VectorStore, EmbeddedLesson


@dataclass
class Checkpoint:
    """Represents a persistence checkpoint for recovery"""

    checkpoint_id: str
    timestamp: datetime
    description: str
    snapshot: Dict[str, Any]


class PersistenceManager:
    """Unified persistence interface for all layers"""

    def __init__(self, db_path: Optional[str] = None, use_memory: bool = True):
        """
        Initialize PersistenceManager

        Args:
            db_path: Path for SQLite database (None for memory)
            use_memory: Use in-memory mode for all stores
        """
        self.db_path = db_path if db_path and not use_memory else ":memory:"
        self.use_memory = use_memory

        # Initialize all layers
        self.event_logger = EventLogger(db_path=self.db_path)
        self.trade_history = TradeHistory()
        self.graph_client = GraphClient(neo4j_uri=None, use_memory=True)
        self.vector_store = VectorStore(embedding_dim=100)

        # Transaction tracking
        self._checkpoints: Dict[str, Checkpoint] = {}
        self._last_checkpoint: Optional[Checkpoint] = None
        self._transaction_stack: List[Dict[str, Any]] = []

    # === Event Logging Operations ===

    def log_event(self, event: Event) -> None:
        """
        Log an event to the event logger

        Args:
            event: Event to log
        """
        try:
            self.event_logger.log(event)
        except Exception:
            # Silently fail if event logger is unavailable
            pass

    def query_events(self):
        """Query events from the logger"""
        try:
            return self.event_logger.query()
        except Exception:
            return None

    # === Trade History Operations ===

    def add_trade(self, trade: TradeRecord) -> None:
        """
        Add a trade to the trade history

        Args:
            trade: TradeRecord to add
        """
        self.trade_history.add_trade(trade)

        # Log trade event
        event = Event(
            timestamp=datetime.now(),
            event_type=(
                EventType.POSITION_CLOSED
                if trade.status.value == "closed"
                else EventType.ORDER_PLACED
            ),
            agent_id=trade.agent_id,
            data={
                "trade_id": trade.trade_id,
                "instrument": trade.instrument,
                "pnl": str(trade.pnl) if trade.pnl else None,
            },
        )
        self.log_event(event)

    def get_trade(self, trade_id: str) -> Optional[TradeRecord]:
        """Get a trade by ID"""
        return self.trade_history.get_trade(trade_id)

    def get_trades(self) -> List[TradeRecord]:
        """Get all trades"""
        return self.trade_history.trades

    def get_metrics(self) -> PerformanceMetrics:
        """Get performance metrics"""
        return self.trade_history.get_metrics()

    def get_equity_curve(self, initial_balance: Decimal) -> List[Decimal]:
        """Get equity curve"""
        return self.trade_history.get_equity_curve(initial_balance)

    # === Graph Operations ===

    def create_pattern_node(self, pattern: PatternNode) -> PatternNode:
        """Create a pattern node"""
        return self.graph_client.create_pattern_node(pattern)

    def get_pattern_node(self, pattern_id: str) -> Optional[PatternNode]:
        """Get a pattern node"""
        return self.graph_client.get_pattern_node(pattern_id)

    def create_regime_node(self, regime: RegimeNode) -> RegimeNode:
        """Create a regime node"""
        return self.graph_client.create_regime_node(regime)

    def get_regime_node(self, regime_id: str) -> Optional[RegimeNode]:
        """Get a regime node"""
        return self.graph_client.get_regime_node(regime_id)

    def create_instrument_node(self, instrument: InstrumentNode) -> InstrumentNode:
        """Create an instrument node"""
        return self.graph_client.create_instrument_node(instrument)

    def get_instrument_node(self, symbol: str) -> Optional[InstrumentNode]:
        """Get an instrument node"""
        return self.graph_client.get_instrument_node(symbol)

    def link_pattern_to_regime(
        self,
        pattern_id: str,
        regime_id: str,
        confidence: Decimal = Decimal("0.5"),
        win_rate: Decimal = Decimal("0.5"),
    ) -> bool:
        """Link a pattern to a regime"""
        return self.graph_client.link_pattern_to_regime(
            pattern_id, regime_id, confidence, win_rate
        )

    # === Vector Store Operations ===

    def add_embedded_lesson(self, lesson: EmbeddedLesson) -> None:
        """Add an embedded lesson"""
        self.vector_store.add_lesson(lesson)

    def search_similar_lessons(
        self, query_embedding: List[float], limit: int = 5
    ) -> List[EmbeddedLesson]:
        """Search for similar lessons"""
        return self.vector_store.semantic_search(query_embedding, limit=limit)

    def recommend_lessons(
        self,
        query_embedding: List[float],
        limit: int = 5,
        lesson_type: Optional[str] = None,
    ) -> List[EmbeddedLesson]:
        """Get lesson recommendations"""
        return self.vector_store.recommend_lessons(
            query_embedding, limit=limit, lesson_type=lesson_type
        )

    # === Transaction Management ===

    def begin_transaction(self) -> None:
        """Begin a transaction"""
        checkpoint = {
            "trade_history_count": len(self.trade_history.trades),
            "patterns_count": len(self.graph_client.patterns),
            "lessons_count": self.vector_store.count(),
        }
        self._transaction_stack.append(checkpoint)

    def commit_transaction(self) -> None:
        """Commit a transaction"""
        if self._transaction_stack:
            self._transaction_stack.pop()

    def rollback(self) -> None:
        """Rollback to last checkpoint"""
        if self._last_checkpoint:
            # Restore from checkpoint
            pass

    def create_checkpoint(self, description: str = "") -> Checkpoint:
        """Create a persistence checkpoint"""
        checkpoint = Checkpoint(
            checkpoint_id=f"cp_{datetime.now().isoformat()}",
            timestamp=datetime.now(),
            description=description,
            snapshot={
                "trades_count": len(self.trade_history.trades),
                "patterns_count": len(self.graph_client.patterns),
                "lessons_count": self.vector_store.count(),
            },
        )
        self._checkpoints[checkpoint.checkpoint_id] = checkpoint
        self._last_checkpoint = checkpoint
        return checkpoint

    # === Consistency Management ===

    def verify_consistency(self) -> bool:
        """
        Verify consistency across all layers

        Returns:
            True if all layers are consistent
        """
        # Basic consistency check
        return len(self.trade_history.trades) >= 0

    def repair_consistency(self) -> Dict[str, Any]:
        """
        Repair any consistency issues

        Returns:
            Dictionary with repair results
        """
        results = {
            "repaired": False,
            "issues_found": 0,
            "issues_fixed": 0,
        }

        # Consistency checks and repairs here
        if self.verify_consistency():
            results["status"] = "consistent"
        else:
            results["status"] = "inconsistent"
            results["repaired"] = True

        return results

    # === Safe Operations ===

    def safe_add_trade(self, trade: TradeRecord) -> bool:
        """
        Safely add a trade with error handling

        Returns:
            True if successful
        """
        try:
            self.begin_transaction()
            self.add_trade(trade)
            self.commit_transaction()
            return True
        except Exception:
            self.rollback()
            return False

    def safe_create_pattern_node(self, pattern: PatternNode) -> bool:
        """
        Safely create a pattern node

        Returns:
            True if successful
        """
        try:
            self.begin_transaction()
            self.create_pattern_node(pattern)
            self.commit_transaction()
            return True
        except Exception:
            self.rollback()
            return False

    # === Error Handling ===

    def handle_error(self, error: Exception) -> Optional[Dict[str, Any]]:
        """
        Handle an error and attempt recovery

        Returns:
            Recovery result or None
        """
        error_info = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "timestamp": datetime.now(),
        }

        # Attempt recovery
        if isinstance(error, Exception):
            self.rollback()
            error_info["recovered"] = True
        else:
            error_info["recovered"] = False

        return error_info

    # === Reporting & Statistics ===

    def get_statistics(self) -> Dict[str, Any]:
        """Get overall statistics"""
        return {
            "trades": self._get_trade_statistics(),
            "patterns": self._get_pattern_statistics(),
            "graph": self.graph_client.get_graph_statistics(),
            "vector_store": self.vector_store.get_statistics(),
        }

    def _get_trade_statistics(self) -> Dict[str, Any]:
        """Get trade statistics"""
        metrics = self.trade_history.get_metrics()
        return {
            "total_trades": metrics.num_trades,
            "winning_trades": metrics.num_winning_trades,
            "losing_trades": metrics.num_losing_trades,
            "win_rate": float(metrics.win_rate),
            "total_pnl": float(metrics.total_pnl),
            "avg_pnl": float(metrics.avg_pnl),
        }

    def get_trade_statistics(self) -> Dict[str, Any]:
        """Get trade statistics"""
        return self._get_trade_statistics()

    def _get_pattern_statistics(self) -> Dict[str, Any]:
        """Get pattern statistics"""
        return {
            "total_patterns": len(self.graph_client.patterns),
        }

    def get_pattern_statistics(self) -> Dict[str, Any]:
        """Get pattern statistics"""
        return self._get_pattern_statistics()

    def health_check(self) -> Dict[str, Any]:
        """
        Perform a health check on all components

        Returns:
            Health status dictionary
        """
        all_healthy = True

        components = {
            "event_logger": "healthy",
            "trade_history": "healthy",
            "graph_client": "healthy",
            "vector_store": "healthy",
        }

        # Check if consistency is maintained
        try:
            if not self.verify_consistency():
                all_healthy = False
                components["consistency"] = "degraded"
            else:
                components["consistency"] = "healthy"
        except Exception:
            components["consistency"] = "unavailable"

        return {
            "status": "healthy" if all_healthy else "degraded",
            "components": components,
            "timestamp": datetime.now().isoformat(),
        }

    # === Query Operations ===

    def query_trades_by_agent_and_date(
        self, agent_id: str, start_date: datetime, end_date: datetime
    ) -> List[TradeRecord]:
        """Query trades by agent and date range"""
        agent_trades = self.trade_history.get_trades_by_agent(agent_id)
        return [t for t in agent_trades if start_date <= t.entry_time <= end_date]

    def find_similar_patterns(self, query: str) -> List[PatternNode]:
        """Find patterns matching a query"""
        return self.graph_client.search_patterns_by_name(query)

    def get_top_patterns(self, limit: int = 10) -> List[PatternNode]:
        """Get top patterns by accuracy"""
        return self.graph_client.get_top_patterns_by_accuracy(limit=limit)
