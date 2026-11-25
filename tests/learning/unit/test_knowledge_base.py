"""Unit tests for Phase 3 learning layer."""

from decimal import Decimal

import pytest

from btc_trader.learning.domain import (
    LessonCategory,
    MarketContext,
    MarketRegime,
)
from btc_trader.learning.services.knowledge_base import KnowledgeBaseService


class TestKnowledgeBaseService:
    """Tests for semantic knowledge base service."""

    def test_decay_calculation_half_life(self):
        """Test exponential decay with 7-day half-life."""
        service = KnowledgeBaseService(api_key="test", embedding_model="test")

        # At day 0: decay = 1.0
        decay_0 = service.apply_decay(0)
        assert float(decay_0) == pytest.approx(1.0, abs=0.01)

        # At day 7: decay ≈ 0.5 (half-life)
        decay_7 = service.apply_decay(7, decay_lambda=0.1)
        assert float(decay_7) == pytest.approx(0.5, abs=0.05)

        # At day 14: decay ≈ 0.25 (quarter-life)
        decay_14 = service.apply_decay(14, decay_lambda=0.1)
        assert float(decay_14) == pytest.approx(0.25, abs=0.05)

        # At day 100: decay ≈ 0 (very old)
        decay_100 = service.apply_decay(100, decay_lambda=0.1)
        assert float(decay_100) < 0.01

    def test_decay_clamped_to_zero_one(self):
        """Test that decay is always between 0 and 1."""
        service = KnowledgeBaseService(api_key="test", embedding_model="test")

        for days in [0, 7, 14, 30, 100, 365]:
            decay = service.apply_decay(days)
            assert Decimal("0.0") <= decay <= Decimal("1.0")

    def test_decay_lambda_affects_rate(self):
        """Test that higher decay_lambda causes faster decay."""
        service = KnowledgeBaseService(api_key="test", embedding_model="test")

        decay_fast = service.apply_decay(7, decay_lambda=0.2)
        decay_slow = service.apply_decay(7, decay_lambda=0.05)

        # Faster decay should be lower
        assert decay_fast < decay_slow


class TestMarketContext:
    """Tests for market context."""

    def test_market_regime_values(self):
        """Test that market regime enum has all expected values."""
        assert MarketRegime.BULL.value == "bull"
        assert MarketRegime.BEAR.value == "bear"
        assert MarketRegime.SIDEWAYS.value == "sideways"
        assert MarketRegime.UNKNOWN.value == "unknown"

    def test_market_context_creation(self):
        """Test creating market context."""
        context = MarketContext(
            regime=MarketRegime.BULL,
            volatility_percentile=Decimal("75"),
            funding_rate_extreme=True,
        )

        assert context.regime == MarketRegime.BULL
        assert context.volatility_percentile == Decimal("75")
        assert context.funding_rate_extreme is True

    def test_market_context_volatility_optional(self):
        """Test that volatility is optional."""
        context = MarketContext(regime=MarketRegime.SIDEWAYS)
        assert context.volatility_percentile is None


class TestLessonCategory:
    """Tests for lesson categorization."""

    def test_all_categories_valid(self):
        """Test that all lesson categories are defined."""
        categories = [
            LessonCategory.PATTERN_DETECTION,
            LessonCategory.TIMING_INSIGHT,
            LessonCategory.REGIME_DEPENDENCY,
            LessonCategory.CORRELATION_DISCOVERY,
            LessonCategory.RISK_MANAGEMENT,
            LessonCategory.OPPORTUNITY_MISSED,
            LessonCategory.FALSE_SIGNAL,
            LessonCategory.EDGE_CONDITION,
        ]

        assert len(categories) == 8

    def test_category_enum_values(self):
        """Test category enum string values."""
        assert LessonCategory.PATTERN_DETECTION.value == "pattern_detection"
        assert LessonCategory.TIMING_INSIGHT.value == "timing_insight"
        assert LessonCategory.FALSE_SIGNAL.value == "false_signal"


class TestLessonValidation:
    """Tests for lesson validation logic."""

    def test_lesson_confidence_bounded(self, sample_lesson):
        """Test that confidence is properly bounded."""
        # Create lesson with valid confidence
        lesson = sample_lesson
        assert Decimal("0.0") <= lesson.llm_confidence <= Decimal("1.0")

    def test_lesson_decay_weight_bounded(self, sample_lesson):
        """Test that decay weight is properly bounded."""
        lesson = sample_lesson
        assert Decimal("0.0") <= lesson.decay_weight <= Decimal("1.0")


class TestDecayCalculations:
    """Tests for decay-related calculations."""

    def test_negative_days_handled(self):
        """Test that negative days don't crash decay calculation."""
        service = KnowledgeBaseService(api_key="test", embedding_model="test")
        decay = service.apply_decay(-5, decay_lambda=0.1)
        # Negative days should give decay > 1.0, clamped to 1.0
        assert decay == Decimal("1.0")
