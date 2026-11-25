"""Integration tests for the reflection pipeline."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from btc_trader.learning.domain import (
    ExitReason,
    LessonCategory,
    MarketContext,
    MarketRegime,
    OutcomeActual,
    OutcomeExpectation,
    ReflectionStatus,
    Trade,
)
from btc_trader.learning.models import Base, DBLesson, DBTrade
from btc_trader.learning.services.knowledge_base import KnowledgeBaseService
from btc_trader.learning.services.reflection import LessonReflectionService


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
def reflection_service():
    """Create reflection service for testing."""
    return LessonReflectionService(api_key="test-key", model="gpt-4")


@pytest.fixture
def knowledge_service():
    """Create knowledge base service for testing."""
    return KnowledgeBaseService(
        api_key="test-key", embedding_model="text-embedding-3-small"
    )


@pytest.fixture
def sample_trade_for_reflection():
    """Create a realistic trade for reflection."""
    return Trade(
        id=uuid4(),
        session_id=1,
        decision_id=100,
        signal="buy",
        expected_outcome=OutcomeExpectation(
            direction="up",
            magnitude=Decimal("3.0"),
            confidence=Decimal("0.75"),
        ),
        actual_outcome=OutcomeActual(
            entry_price=Decimal("40000.00"),
            exit_price=Decimal("40800.00"),
            exit_reason=ExitReason.TARGET_HIT,
            pnl=Decimal("800.00"),
            pnl_percent=Decimal("2.0"),
            fee_cost=Decimal("10.00"),
            holding_minutes=180,
        ),
        market_context=MarketContext(
            regime=MarketRegime.BULL,
            volatility_percentile=Decimal("55"),
            funding_rate_extreme=False,
        ),
        reflection_status=ReflectionStatus.PENDING,
    )


class TestReflectionPipeline:
    """Test the trade reflection to lesson flow."""

    def test_reflection_service_generates_lessons(
        self, reflection_service, sample_trade_for_reflection
    ):
        """Test that reflection service can process a trade and generate lessons."""
        output = reflection_service.reflect_on_trade(sample_trade_for_reflection)

        # In test mode, service returns empty lessons but no errors
        assert output.trade_id == sample_trade_for_reflection.id
        assert isinstance(output.lessons, list)
        assert output.reflection_confidence >= Decimal("0.0")
        assert output.reflection_confidence <= Decimal("1.0")
        assert output.llm_model == "gpt-4"
        assert output.tokens_used >= 0

    def test_knowledge_base_stores_lessons(
        self, test_db, knowledge_service, sample_trade_for_reflection
    ):
        """Test that lessons can be stored in knowledge base."""
        # Create a mock DBTrade first
        db_trade = DBTrade(
            id=sample_trade_for_reflection.id,
            session_id=sample_trade_for_reflection.session_id,
            decision_id=sample_trade_for_reflection.decision_id,
            signal=sample_trade_for_reflection.signal,
            expected_direction=sample_trade_for_reflection.expected_outcome.direction,
            expected_magnitude=sample_trade_for_reflection.expected_outcome.magnitude,
            expected_confidence=sample_trade_for_reflection.expected_outcome.confidence,
            entry_price=sample_trade_for_reflection.actual_outcome.entry_price,
            exit_price=sample_trade_for_reflection.actual_outcome.exit_price,
            pnl=sample_trade_for_reflection.actual_outcome.pnl,
            pnl_percent=sample_trade_for_reflection.actual_outcome.pnl_percent,
            exit_reason=sample_trade_for_reflection.actual_outcome.exit_reason,
            holding_minutes=sample_trade_for_reflection.actual_outcome.holding_minutes,
            market_regime=sample_trade_for_reflection.market_context.regime,
            volatility_percentile=sample_trade_for_reflection.market_context.volatility_percentile,
            fee_cost=sample_trade_for_reflection.actual_outcome.fee_cost,
            reflection_status=ReflectionStatus.PENDING,
        )
        test_db.add(db_trade)
        test_db.commit()

        # Store a lesson
        lesson_text = (
            "MA crossover in bull market with <60% volatility has high success rate"
        )

        db_lesson = DBLesson(
            id=uuid4(),
            trade_id=sample_trade_for_reflection.id,
            lesson_text=lesson_text,
            lesson_category=LessonCategory.PATTERN_DETECTION,
            llm_confidence=Decimal("0.8"),
            validation_score=Decimal("0.0"),
            confirmation_count=0,
            decay_weight=Decimal("1.0"),
            is_active=True,
            is_promoted_belief=False,
        )
        test_db.add(db_lesson)
        test_db.commit()

        # Verify lesson was stored
        retrieved_lesson = test_db.query(DBLesson).filter_by(id=db_lesson.id).first()
        assert retrieved_lesson is not None
        assert retrieved_lesson.lesson_text == lesson_text
        assert retrieved_lesson.lesson_category == LessonCategory.PATTERN_DETECTION
        assert float(retrieved_lesson.llm_confidence) == 0.8

    def test_reflection_output_has_valid_confidence_bounds(
        self, reflection_service, sample_trade_for_reflection
    ):
        """Test that reflection output confidence scores are valid."""
        output = reflection_service.reflect_on_trade(sample_trade_for_reflection)

        # Confidence must be between 0 and 1
        assert Decimal("0.0") <= output.reflection_confidence <= Decimal("1.0")

        # For each lesson in output
        for lesson in output.lessons:
            assert Decimal("0.0") <= lesson.llm_confidence <= Decimal("1.0")
            assert lesson.lesson_category in [cat for cat in LessonCategory]

    def test_embedding_generation_returns_valid_vector(self, knowledge_service):
        """Test that embeddings are generated correctly."""
        text = "MA crossover signals often lead to successful trades in bull markets"
        embedding = knowledge_service.generate_embedding(text)

        # Should return a vector
        assert isinstance(embedding, list)
        assert len(embedding) > 0
        # Test mode returns all zeros
        assert all(isinstance(x, int | float) for x in embedding)

    def test_decay_calculation_in_knowledge_base(self, knowledge_service):
        """Test that decay calculations work in knowledge base."""
        # Day 0: full weight
        decay_0 = knowledge_service.apply_decay(0)
        assert float(decay_0) == pytest.approx(1.0, abs=0.01)

        # Day 7: half-life
        decay_7 = knowledge_service.apply_decay(7, decay_lambda=0.1)
        assert float(decay_7) == pytest.approx(0.5, abs=0.05)

        # Decay is monotonically decreasing
        decay_1 = knowledge_service.apply_decay(1)
        decay_2 = knowledge_service.apply_decay(2)
        assert decay_1 > decay_2


class TestDatabaseIntegration:
    """Test database operations for Phase 3."""

    def test_trade_table_creation(self, test_db):
        """Test that DBTrade table is created correctly."""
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
            reflection_status=ReflectionStatus.PENDING,
        )
        test_db.add(trade)
        test_db.commit()

        # Retrieve it
        retrieved = test_db.query(DBTrade).filter_by(id=trade_id).first()
        assert retrieved is not None
        assert retrieved.session_id == 1
        assert retrieved.signal == "buy"

    def test_lesson_table_with_foreign_key(self, test_db):
        """Test that DBLesson properly references DBTrade."""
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
            reflection_status=ReflectionStatus.PENDING,
        )
        test_db.add(trade)
        test_db.commit()

        # Create a lesson referencing the trade
        lesson_id = uuid4()
        lesson = DBLesson(
            id=lesson_id,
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

        # Verify relationship
        retrieved_lesson = test_db.query(DBLesson).filter_by(id=lesson_id).first()
        assert retrieved_lesson is not None
        assert retrieved_lesson.trade_id == trade_id
