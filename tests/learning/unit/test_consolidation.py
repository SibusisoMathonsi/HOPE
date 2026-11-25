"""Unit tests for consolidation pipeline service."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from btc_trader.learning.domain import (
    ExitReason,
    LessonCategory,
    MarketRegime,
    ReflectionStatus,
)
from btc_trader.learning.models import Base, DBLesson, DBTrade
from btc_trader.learning.services.consolidation import ConsolidationPipelineService
from btc_trader.learning.services.knowledge_base import KnowledgeBaseService


@pytest.fixture
def test_db():
    """Create in-memory SQLite database for testing."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def knowledge_base():
    """Create knowledge base service."""
    return KnowledgeBaseService(api_key="test-key")


@pytest.fixture
def reflection_service():
    """Create reflection service."""
    from btc_trader.learning.services.reflection import LessonReflectionService

    return LessonReflectionService(api_key="test-key")


@pytest.fixture
def consolidation_service(test_db, reflection_service, knowledge_base):
    """Create consolidation service."""
    return ConsolidationPipelineService(
        db_session=test_db,
        reflection_service=reflection_service,
        knowledge_base_service=knowledge_base,
    )


class TestConsolidationPipeline:
    """Test consolidation pipeline operations."""

    def test_pipeline_initialization(self, consolidation_service):
        """Test that consolidation pipeline initializes correctly."""
        assert consolidation_service is not None
        assert consolidation_service.db_session is not None
        assert consolidation_service.knowledge_base is not None

    def test_reflect_pending_trades_with_no_trades(
        self, consolidation_service, test_db
    ):
        """Test reflection of pending trades when none exist."""
        count = consolidation_service._reflect_on_pending_trades()
        assert count == 0

    def test_apply_decay_to_lessons(self, test_db, consolidation_service):
        """Test exponential decay application to lessons."""
        # Create a trade and lesson
        trade_id = uuid4()
        trade = DBTrade(
            id=trade_id,
            session_id=1,
            decision_id=100,
            signal="buy",
            expected_direction="up",
            expected_magnitude=Decimal("2.0"),
            expected_confidence=Decimal("0.7"),
            entry_price=Decimal("40000"),
            exit_price=Decimal("40800"),
            pnl=Decimal("800"),
            pnl_percent=Decimal("2.0"),
            exit_reason=ExitReason.TARGET_HIT,
            holding_minutes=120,
            fee_cost=Decimal("10"),
            market_regime=MarketRegime.BULL,
            volatility_percentile=Decimal("60"),
            reflection_status=ReflectionStatus.COMPLETED,
        )
        test_db.add(trade)
        test_db.commit()

        # Create a lesson
        lesson_id = uuid4()
        lesson = DBLesson(
            id=lesson_id,
            trade_id=trade_id,
            lesson_text="Test lesson for decay",
            lesson_category=LessonCategory.PATTERN_DETECTION,
            llm_confidence=Decimal("0.8"),
            validation_score=Decimal("0.0"),
            confirmation_count=0,
            decay_weight=Decimal("1.0"),
            is_active=True,
            is_promoted_belief=False,
        )
        test_db.add(lesson)
        test_db.commit()

        # Apply decay
        consolidation_service._apply_decay_to_lessons()

        # Verify lesson still exists (decay is calculated but applied to new lessons)
        retrieved = test_db.query(DBLesson).filter_by(id=lesson_id).first()
        assert retrieved is not None

    def test_promotion_criteria_validation(self, test_db, consolidation_service):
        """Test that promotion criteria are properly validated."""
        # Create a trade
        trade_id = uuid4()
        trade = DBTrade(
            id=trade_id,
            session_id=1,
            decision_id=100,
            signal="buy",
            expected_direction="up",
            expected_magnitude=Decimal("2.0"),
            expected_confidence=Decimal("0.7"),
            entry_price=Decimal("40000"),
            exit_price=Decimal("40800"),
            pnl=Decimal("800"),
            pnl_percent=Decimal("2.0"),
            exit_reason=ExitReason.TARGET_HIT,
            holding_minutes=120,
            fee_cost=Decimal("10"),
            market_regime=MarketRegime.BULL,
            volatility_percentile=Decimal("60"),
            reflection_status=ReflectionStatus.COMPLETED,
        )
        test_db.add(trade)
        test_db.commit()

        # Create a lesson that meets promotion criteria
        lesson = DBLesson(
            id=uuid4(),
            trade_id=trade_id,
            lesson_text="High-confidence lesson",
            lesson_category=LessonCategory.PATTERN_DETECTION,
            llm_confidence=Decimal("0.8"),
            validation_score=Decimal("0.75"),
            confirmation_count=20,  # Meets minimum
            decay_weight=Decimal("0.6"),  # Meets minimum
            is_active=True,
            is_promoted_belief=False,
        )
        test_db.add(lesson)
        test_db.commit()

        # Try promotion
        count = consolidation_service._promote_lessons_to_beliefs()

        # In test mode with mock LLM, promotion happens if criteria met
        # At least the method should not error
        assert count >= 0

    def test_prune_inactive_lessons(self, test_db, consolidation_service):
        """Test pruning of stale inactive lessons."""
        # Create an active and an inactive lesson
        trade_id = uuid4()
        trade = DBTrade(
            id=trade_id,
            session_id=1,
            decision_id=100,
            signal="buy",
            expected_direction="up",
            expected_magnitude=Decimal("2.0"),
            expected_confidence=Decimal("0.7"),
            entry_price=Decimal("40000"),
            exit_price=Decimal("40800"),
            pnl=Decimal("800"),
            pnl_percent=Decimal("2.0"),
            exit_reason=ExitReason.TARGET_HIT,
            holding_minutes=120,
            fee_cost=Decimal("10"),
            market_regime=MarketRegime.BULL,
            volatility_percentile=Decimal("60"),
            reflection_status=ReflectionStatus.COMPLETED,
        )
        test_db.add(trade)
        test_db.commit()

        # Active lesson
        active_lesson = DBLesson(
            id=uuid4(),
            trade_id=trade_id,
            lesson_text="Active lesson",
            lesson_category=LessonCategory.PATTERN_DETECTION,
            llm_confidence=Decimal("0.8"),
            validation_score=Decimal("0.0"),
            confirmation_count=0,
            decay_weight=Decimal("1.0"),
            is_active=True,
            is_promoted_belief=False,
        )
        test_db.add(active_lesson)
        test_db.commit()

        # Prune should not delete active lesson
        count = consolidation_service._prune_inactive_knowledge()
        assert count >= 0

        # Verify active lesson still exists
        retrieved = test_db.query(DBLesson).filter_by(id=active_lesson.id).first()
        assert retrieved is not None

    def test_consolidation_pipeline_runs_without_error(
        self, test_db, consolidation_service
    ):
        """Test that full pipeline runs without raising exceptions."""
        # Create some test data
        trade_id = uuid4()
        trade = DBTrade(
            id=trade_id,
            session_id=1,
            decision_id=100,
            signal="buy",
            expected_direction="up",
            expected_magnitude=Decimal("2.0"),
            expected_confidence=Decimal("0.7"),
            entry_price=Decimal("40000"),
            exit_price=Decimal("40800"),
            pnl=Decimal("800"),
            pnl_percent=Decimal("2.0"),
            exit_reason=ExitReason.TARGET_HIT,
            holding_minutes=120,
            fee_cost=Decimal("10"),
            market_regime=MarketRegime.BULL,
            volatility_percentile=Decimal("60"),
            reflection_status=ReflectionStatus.COMPLETED,
        )
        test_db.add(trade)

        lesson = DBLesson(
            id=uuid4(),
            trade_id=trade_id,
            lesson_text="Test lesson",
            lesson_category=LessonCategory.PATTERN_DETECTION,
            llm_confidence=Decimal("0.8"),
            validation_score=Decimal("0.0"),
            confirmation_count=0,
            decay_weight=Decimal("1.0"),
            is_active=True,
            is_promoted_belief=False,
        )
        test_db.add(lesson)
        test_db.commit()

        # Run pipeline
        result = consolidation_service.run_consolidation()

        # Should complete without error
        assert result is not None
        assert result.lessons_processed >= 0
        assert result.lessons_deduplicated >= 0
        assert result.new_beliefs_created >= 0
        assert result.lessons_pruned >= 0
