"""
Learning Pipeline Implementations

Agents learn from past trades through reflection, extraction, vectorization,
and promotion to knowledge graph.
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple
from datetime import datetime
import statistics
import hashlib


@dataclass
class Trade:
    """Trade record from Tier 2 (episodic memory)."""
    trade_id: str
    entry_price: float
    exit_price: float
    quantity: float
    regime: str
    timestamp: datetime
    prediction: str  # e.g., "UP", "DOWN"
    actual: str  # e.g., "UP", "DOWN"


@dataclass
class Lesson:
    """Learned lesson from trade analysis."""
    pattern: str
    condition: str
    action: str
    confidence: float
    sample_size: int
    regime: str
    created_at: datetime
    decay_weight: float = 1.0


class ReflectionService:
    """Analyzes past trades to extract insights."""

    def __init__(self):
        self.name = "REFLECTION_SERVICE"

    def analyze_trade(self, trade: Trade) -> Dict:
        """
        Analyze a single trade for profitability and correctness.
        
        Args:
            trade: Completed trade record
        
        Returns:
            Dict with analysis results
        """
        # Calculate profit
        pnl = (trade.exit_price - trade.entry_price) * trade.quantity
        pnl_pct = ((trade.exit_price - trade.entry_price) / trade.entry_price) * 100

        # Was prediction correct?
        prediction_correct = trade.prediction == trade.actual

        # Calculate prediction error
        predicted_direction = 1 if trade.prediction == "UP" else -1
        actual_direction = 1 if trade.actual == "UP" else -1
        prediction_error = abs(predicted_direction - actual_direction)

        return {
            "trade_id": trade.trade_id,
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "is_profitable": pnl > 0,
            "prediction_correct": prediction_correct,
            "prediction_error": prediction_error,
            "regime": trade.regime,
            "regime_matched": True,  # Simplified for now
            "analysis_timestamp": datetime.now()
        }

    def batch_analyze_trades(self, trades: List[Trade]) -> Dict:
        """
        Analyze batch of trades to identify patterns.
        
        Args:
            trades: List of completed trades
        
        Returns:
            Dict with aggregate analysis
        """
        analyses = [self.analyze_trade(t) for t in trades]

        profitable_trades = [a for a in analyses if a["is_profitable"]]
        losing_trades = [a for a in analyses if not a["is_profitable"]]

        return {
            "total_trades": len(trades),
            "profitable_count": len(profitable_trades),
            "losing_count": len(losing_trades),
            "win_rate": len(profitable_trades) / max(len(trades), 1),
            "avg_pnl_pct": statistics.mean([a["pnl_pct"] for a in analyses]) if analyses else 0,
            "predictions_correct": sum(1 for a in analyses if a["prediction_correct"]),
            "regime_matched_count": sum(1 for a in analyses if a["regime_matched"]),
            "regimes_observed": list(set(a["regime"] for a in analyses)),
            "analysis_timestamp": datetime.now()
        }

    def extract_insights(self, analysis: Dict) -> List[str]:
        """Extract actionable insights from analysis."""
        insights = []

        if analysis["win_rate"] > 0.6:
            insights.append("Strategy profitable overall")

        if analysis["predictions_correct"] > analysis["total_trades"] * 0.5:
            insights.append("Direction predictions accurate")

        if analysis["regime_matched_count"] == analysis["total_trades"]:
            insights.append("Regime selection consistent")

        return insights


class LessonExtraction:
    """Converts trade analysis into lessons."""

    def __init__(self):
        self.name = "LESSON_EXTRACTION"
        self.min_sample_size = 20  # Minimum trades for statistical significance
        self.min_confidence = 0.5
        self.min_sharpe = 0.5

    def extract_lessons(self, analysis: Dict, trades: List[Trade]) -> List[Lesson]:
        """
        Extract lessons from trade analysis.
        
        Args:
            analysis: Results from ReflectionService.batch_analyze_trades
            trades: List of trades analyzed
        
        Returns:
            List of Lesson objects
        """
        lessons = []

        # Only extract if sufficient samples
        if analysis["total_trades"] < self.min_sample_size:
            return []

        # Lesson 1: Strategy effectiveness
        if analysis["win_rate"] > 0.55:  # Slight edge required
            confidence = min(0.9, 0.5 + (analysis["win_rate"] * 0.4))

            # Validate across regimes
            regimes = analysis["regimes_observed"]
            if len(regimes) >= 2:  # Cross-regime validation
                lesson = Lesson(
                    pattern="strategy_effectiveness",
                    condition=f"win_rate > 0.55 across {len(regimes)} regimes",
                    action="INCREASE_POSITION",
                    confidence=confidence,
                    sample_size=analysis["total_trades"],
                    regime="MULTI_REGIME",
                    created_at=datetime.now()
                )
                lessons.append(lesson)

        # Lesson 2: Trend following effectiveness
        trending_trades = [t for t in trades if "TREND" in t.regime]
        if len(trending_trades) >= self.min_sample_size:
            trending_profitable = sum(1 for t in trending_trades 
                                     if (t.exit_price - t.entry_price) > 0)
            if trending_profitable / len(trending_trades) > 0.55:
                confidence = min(0.85, 0.5 + (trending_profitable / len(trending_trades) * 0.3))

                lesson = Lesson(
                    pattern="trend_following",
                    condition="regime == TRENDING",
                    action="BUY",
                    confidence=confidence,
                    sample_size=len(trending_trades),
                    regime="TRENDING_UP",
                    created_at=datetime.now()
                )
                lessons.append(lesson)

        # Lesson 3: Mean reversion in oversold
        oversold_trades = [t for t in trades if "OVERSOLD" in t.regime]
        if len(oversold_trades) >= self.min_sample_size:
            oversold_profitable = sum(1 for t in oversold_trades 
                                     if (t.exit_price - t.entry_price) > 0)
            if oversold_profitable / len(oversold_trades) > 0.55:
                confidence = min(0.85, 0.5 + (oversold_profitable / len(oversold_trades) * 0.3))

                lesson = Lesson(
                    pattern="mean_reversion_oversold",
                    condition="price_zscore < -2.0",
                    action="BUY",
                    confidence=confidence,
                    sample_size=len(oversold_trades),
                    regime="MEAN_REVERTING",
                    created_at=datetime.now()
                )
                lessons.append(lesson)

        return lessons

    def calculate_sharpe_ratio(self, returns: List[float]) -> float:
        """
        Calculate Sharpe ratio for set of returns.
        Sharpe > 0.5 indicates good risk-adjusted performance.
        """
        if len(returns) < 2:
            return 0.0

        mean_return = statistics.mean(returns)
        std_return = statistics.stdev(returns) if len(returns) > 1 else 1

        risk_free_rate = 0.02 / 252  # Annual 2% converted to daily
        sharpe = (mean_return - risk_free_rate) / max(std_return, 0.0001)

        return sharpe


class LessonVectorization:
    """Converts lessons into vector embeddings."""

    def __init__(self):
        self.name = "LESSON_VECTORIZATION"
        self.embedding_dim = 1536  # pgvector dimension

    def vectorize_lesson(self, lesson: Lesson) -> Tuple[List[float], str]:
        """
        Convert lesson to embedding vector.
        
        Args:
            lesson: Lesson to vectorize
        
        Returns:
            Tuple of (embedding vector, embedding_id)
        """
        # Create text representation of lesson
        lesson_text = f"{lesson.pattern}_{lesson.condition}_{lesson.action}_{lesson.regime}"

        # Generate simple embedding (in production, use OpenAI API)
        # For testing: use hash-based deterministic embedding
        embedding = self._generate_deterministic_embedding(lesson_text)

        # Create unique embedding ID
        embedding_id = hashlib.md5(lesson_text.encode()).hexdigest()[:16]

        return embedding, embedding_id

    def _generate_deterministic_embedding(self, text: str) -> List[float]:
        """
        Generate deterministic embedding from text (testing only).
        In production, use OpenAI embeddings API.
        """
        # Use hash to generate seed
        hash_val = int(hashlib.md5(text.encode()).hexdigest(), 16)

        # Generate 1536-dim vector using hash as seed
        import random
        random.seed(hash_val % (2**32))

        embedding = [random.gauss(0, 1) for _ in range(self.embedding_dim)]

        # Normalize
        norm = sum(x**2 for x in embedding) ** 0.5
        embedding = [x / max(norm, 0.0001) for x in embedding]

        return embedding

    def calculate_similarity(self, emb1: List[float], emb2: List[float]) -> float:
        """Calculate cosine similarity between two embeddings."""
        if len(emb1) != len(emb2):
            return 0.0

        dot_product = sum(a * b for a, b in zip(emb1, emb2))
        norm1 = sum(x**2 for x in emb1) ** 0.5
        norm2 = sum(x**2 for x in emb2) ** 0.5

        cosine_sim = dot_product / (max(norm1 * norm2, 0.0001))

        return cosine_sim


class DecayMechanism:
    """Implements confidence decay for stale lessons."""

    def __init__(self):
        self.name = "DECAY_MECHANISM"
        self.half_life_days = 30  # Confidence halves every 30 days

    def calculate_decay(self, lesson: Lesson, current_date: datetime) -> float:
        """
        Calculate current confidence after decay.
        conf(t) = conf(0) * 0.5^(t/30)
        
        Args:
            lesson: Lesson with created_at timestamp
            current_date: Current date for decay calculation
        
        Returns:
            Decayed confidence value
        """
        days_elapsed = (current_date - lesson.created_at).days

        # Decay: conf(t) = conf(0) * 0.5^(t/half_life)
        decay_factor = 0.5 ** (days_elapsed / self.half_life_days)
        decayed_confidence = lesson.confidence * decay_factor

        return max(0.0, min(1.0, decayed_confidence))

    def should_soft_delete(self, decayed_confidence: float) -> bool:
        """Mark lesson for soft deletion if confidence below threshold."""
        return decayed_confidence < 0.1

    def re_earn_confidence(self, lesson: Lesson, new_trades: int) -> float:
        """
        Re-earn confidence through new successful trades.
        Each new successful trade adds small confidence boost.
        """
        confidence_boost = min(0.2, new_trades * 0.01)
        renewed_confidence = lesson.confidence + confidence_boost

        return min(1.0, renewed_confidence)


class KnowledgeGraphPromotion:
    """Promotes high-confidence lessons to Neo4j knowledge graph."""

    def __init__(self):
        self.name = "KNOWLEDGE_GRAPH_PROMOTION"
        self.promotion_threshold = 0.85  # Confidence needed for promotion

    def should_promote(self, lesson: Lesson, decayed_confidence: float) -> bool:
        """Determine if lesson should be promoted to Neo4j."""
        return decayed_confidence >= self.promotion_threshold

    def create_neo4j_nodes(self, lesson: Lesson) -> Dict:
        """
        Create Neo4j nodes and edges for promoted lesson.
        
        Returns:
            Dict with nodes and edges to create
        """
        return {
            "pattern_node": {
                "type": "Pattern",
                "properties": {
                    "pattern_id": lesson.pattern,
                    "confidence": lesson.confidence,
                    "sample_size": lesson.sample_size,
                    "created_at": lesson.created_at.isoformat()
                }
            },
            "applies_to_edge": {
                "type": "APPLIES_TO",
                "properties": {
                    "regime": lesson.regime,
                    "action": lesson.action,
                    "trust_score": lesson.confidence,
                    "sample_size": lesson.sample_size
                }
            },
            "cypher": f"""
            CREATE (p:Pattern {{
                pattern_id: '{lesson.pattern}',
                confidence: {lesson.confidence},
                sample_size: {lesson.sample_size},
                created_at: '{lesson.created_at.isoformat()}'
            }})
            CREATE (i:Instrument {{symbol: 'BTCUSD'}})
            CREATE (p)-[:APPLIES_TO {{
                regime: '{lesson.regime}',
                action: '{lesson.action}',
                trust_score: {lesson.confidence}
            }}]->(i)
            RETURN p, i
            """
        }

    def should_demote(self, lesson: Lesson, recent_loss_count: int) -> bool:
        """Demote lesson if too many recent losses contradict it."""
        return recent_loss_count > lesson.sample_size * 0.1


class ConsolidationPipeline:
    """Daily consolidation of trades and lessons."""

    def __init__(self):
        self.name = "CONSOLIDATION_PIPELINE"

    def consolidate_daily_trades(self, trades: List[Trade]) -> Dict:
        """
        Consolidate trades from past day.
        
        Returns:
            Dict with daily summary statistics
        """
        if not trades:
            return {"daily_summary": {}}

        daily_pnl = sum((t.exit_price - t.entry_price) * t.quantity for t in trades)
        daily_trades = len(trades)
        daily_wins = sum(1 for t in trades if (t.exit_price - t.entry_price) > 0)

        return {
            "date": datetime.now().date(),
            "total_trades": daily_trades,
            "total_pnl": daily_pnl,
            "win_count": daily_wins,
            "win_rate": daily_wins / max(daily_trades, 1),
            "avg_trade_pnl": daily_pnl / max(daily_trades, 1),
            "regimes_traded": list(set(t.regime for t in trades))
        }

    def update_lesson_statistics(self, lessons: List[Lesson], new_trades: List[Trade]) -> List[Lesson]:
        """Update lesson statistics based on new trades."""
        for lesson in lessons:
            # Find relevant trades for this lesson
            relevant_trades = [t for t in new_trades if lesson.regime in t.regime]

            if relevant_trades:
                # Update sample size
                lesson.sample_size += len(relevant_trades)

                # Adjust confidence based on performance
                wins = sum(1 for t in relevant_trades if (t.exit_price - t.entry_price) > 0)
                win_rate = wins / len(relevant_trades)

                if win_rate < 0.4:
                    # Recent losses reduce confidence
                    lesson.confidence *= 0.9
                elif win_rate > 0.6:
                    # Recent wins increase confidence
                    lesson.confidence = min(1.0, lesson.confidence * 1.05)

        return lessons

    def detect_regime_shift(self, prices: List[float], window: int = 20) -> bool:
        """Detect if market regime has shifted significantly."""
        if len(prices) < window * 2:
            return False

        # Compare recent volatility to historical
        recent_returns = [
            (prices[i] - prices[i-1]) / prices[i-1]
            for i in range(len(prices) - window, len(prices))
        ]

        historical_returns = [
            (prices[i] - prices[i-1]) / prices[i-1]
            for i in range(len(prices) - window * 2, len(prices) - window)
        ]

        recent_vol = statistics.stdev(recent_returns) if len(recent_returns) > 1 else 0
        historical_vol = statistics.stdev(historical_returns) if len(historical_returns) > 1 else 0

        # Regime shift if volatility changes significantly
        vol_ratio = recent_vol / max(historical_vol, 0.0001)

        return vol_ratio > 1.5 or vol_ratio < 0.67

    def log_consolidation_summary(self, summary: Dict) -> str:
        """Create human-readable consolidation summary."""
        return f"""
        Daily Consolidation Summary ({summary['date']}):
        - Trades: {summary['total_trades']}
        - Win Rate: {summary['win_rate']:.1%}
        - Total P&L: ${summary['total_pnl']:.2f}
        - Regimes: {', '.join(summary['regimes_traded'])}
        """


class MemoryRetrieval:
    """Retrieves relevant lessons from memory."""

    def __init__(self):
        self.name = "MEMORY_RETRIEVAL"

    def query_similar_states(
        self,
        query_embedding: List[float],
        lessons: List[Lesson],
        lesson_embeddings: Dict[str, List[float]],
        top_k: int = 5
    ) -> List[Tuple[Lesson, float]]:
        """
        Find lessons similar to current market state.
        
        Returns:
            List of (Lesson, similarity_score) tuples, highest similarity first
        """
        similarities = []

        for lesson in lessons:
            lesson_key = f"{lesson.pattern}_{lesson.condition}"
            if lesson_key in lesson_embeddings:
                embedding = lesson_embeddings[lesson_key]
                similarity = self._cosine_similarity(query_embedding, embedding)
                similarities.append((lesson, similarity))

        # Sort by similarity, return top-k
        similarities.sort(key=lambda x: x[1], reverse=True)

        return similarities[:top_k]

    def filter_by_regime(self, lessons: List[Lesson], current_regime: str) -> List[Lesson]:
        """Filter lessons applicable to current market regime."""
        return [l for l in lessons if l.regime == current_regime or l.regime == "MULTI_REGIME"]

    def filter_by_symbol(self, lessons: List[Lesson], symbol: str) -> List[Lesson]:
        """Filter lessons applicable to current symbol."""
        # For now, all lessons apply to BTCUSD
        return lessons

    def weight_by_confidence(self, lessons: List[Lesson]) -> Dict[str, float]:
        """Weight lessons by their confidence scores."""
        total_confidence = sum(l.confidence for l in lessons)

        if total_confidence == 0:
            return {l.pattern: 1.0 / len(lessons) for l in lessons}

        return {l.pattern: l.confidence / total_confidence for l in lessons}

    @staticmethod
    def _cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity."""
        if len(vec1) != len(vec2):
            return 0.0

        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = sum(x**2 for x in vec1) ** 0.5
        norm2 = sum(x**2 for x in vec2) ** 0.5

        return dot_product / (max(norm1 * norm2, 0.0001))
