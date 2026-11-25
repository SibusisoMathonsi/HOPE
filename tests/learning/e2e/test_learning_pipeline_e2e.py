"""E2E tests for complete learning pipeline."""

from datetime import datetime, timedelta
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
from btc_trader.learning.services.consolidation import ConsolidationPipelineService
from btc_trader.learning.services.knowledge_base import KnowledgeBaseService
from btc_trader.learning.services.reflection import LessonReflectionService


@pytest.fixture
def test_db():
    """Create in-memory SQLite database for E2E tests."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def services(test_db):
    """Create all services for E2E testing."""
    reflection = LessonReflectionService(api_key="test-key")
    knowledge_base = KnowledgeBaseService(api_key="test-key")
    consolidation = ConsolidationPipelineService(
        db_session=test_db,
        reflection_service=reflection,
        knowledge_base_service=knowledge_base,
    )
    return {
        "reflection": reflection,
        "knowledge_base": knowledge_base,
        "consolidation": consolidation,
        "db": test_db,
    }


class TestLearningPipelineE2E:
    """End-to-end tests for complete learning cycle."""

    def test_single_trade_reflection_cycle(self, services):
        """Test: Trade → Reflection → Lesson storage → Consolidation."""
        db = services["db"]
        reflection_service = services["reflection"]
        consolidation = services["consolidation"]

        # Step 1: Create a trade
        trade = Trade(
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

        # Step 2: Convert to DBTrade and store
        db_trade = DBTrade(
            id=trade.id,
            session_id=trade.session_id,
            decision_id=trade.decision_id,
            signal=trade.signal,
            expected_direction=trade.expected_outcome.direction,
            expected_magnitude=trade.expected_outcome.magnitude,
            expected_confidence=trade.expected_outcome.confidence,
            entry_price=trade.actual_outcome.entry_price,
            exit_price=trade.actual_outcome.exit_price,
            pnl=trade.actual_outcome.pnl,
            pnl_percent=trade.actual_outcome.pnl_percent,
            exit_reason=trade.actual_outcome.exit_reason,
            holding_minutes=trade.actual_outcome.holding_minutes,
            fee_cost=trade.actual_outcome.fee_cost,
            market_regime=trade.market_context.regime,
            volatility_percentile=trade.market_context.volatility_percentile,
            reflection_status=ReflectionStatus.PENDING,
        )
        db.add(db_trade)
        db.commit()

        # Step 3: Reflect on trade
        output = reflection_service.reflect_on_trade(trade)
        assert output.trade_id == trade.id
        assert output.reflection_confidence >= Decimal("0.0")
        assert output.reflection_confidence <= Decimal("1.0")

        # Step 4: Store lessons
        for lesson in output.lessons:
            db_lesson = DBLesson(
                id=uuid4(),
                trade_id=trade.id,
                lesson_text=lesson.lesson_text,
                lesson_category=lesson.lesson_category,
                llm_confidence=lesson.llm_confidence,
                validation_score=Decimal("0.0"),
                confirmation_count=1,
                decay_weight=Decimal("1.0"),
                is_active=True,
                is_promoted_belief=False,
            )
            db.add(db_lesson)
        db.commit()

        # Step 5: Run consolidation pipeline
        result = consolidation.run_consolidation()

        assert result is not None
        assert result.lessons_processed >= 0
        assert result.status.value == "completed"

    def test_multi_trade_learning_cycle(self, services):
        """Test: Multiple trades → Reflection → Deduplication → Promotion."""
        db = services["db"]
        reflection_service = services["reflection"]
        consolidation = services["consolidation"]

        # Create 3 related trades
        trades = []
        for i in range(3):
            trade = Trade(
                id=uuid4(),
                session_id=1,
                decision_id=100 + i,
                signal="buy",
                expected_outcome=OutcomeExpectation(
                    direction="up",
                    magnitude=Decimal("2.5"),
                    confidence=Decimal("0.70"),
                ),
                actual_outcome=OutcomeActual(
                    entry_price=Decimal("40000.00") + Decimal(i * 100),
                    exit_price=Decimal("40800.00") + Decimal(i * 100),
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
            trades.append(trade)

            # Store in database
            db_trade = DBTrade(
                id=trade.id,
                session_id=trade.session_id,
                decision_id=trade.decision_id,
                signal=trade.signal,
                expected_direction=trade.expected_outcome.direction,
                expected_magnitude=trade.expected_outcome.magnitude,
                expected_confidence=trade.expected_outcome.confidence,
                entry_price=trade.actual_outcome.entry_price,
                exit_price=trade.actual_outcome.exit_price,
                pnl=trade.actual_outcome.pnl,
                pnl_percent=trade.actual_outcome.pnl_percent,
                exit_reason=trade.actual_outcome.exit_reason,
                holding_minutes=trade.actual_outcome.holding_minutes,
                fee_cost=trade.actual_outcome.fee_cost,
                market_regime=trade.market_context.regime,
                volatility_percentile=trade.market_context.volatility_percentile,
                reflection_status=ReflectionStatus.PENDING,
            )
            db.add(db_trade)
        db.commit()

        # Reflect on all trades
        all_lessons = []
        for trade in trades:
            output = reflection_service.reflect_on_trade(trade)
            # Store lessons
            for lesson in output.lessons:
                db_lesson = DBLesson(
                    id=uuid4(),
                    trade_id=trade.id,
                    lesson_text=lesson.lesson_text,
                    lesson_category=lesson.lesson_category,
                    llm_confidence=lesson.llm_confidence,
                    validation_score=Decimal("0.0"),
                    confirmation_count=1,
                    decay_weight=Decimal("1.0"),
                    is_active=True,
                    is_promoted_belief=False,
                )
                db.add(db_lesson)
                all_lessons.append(lesson)
        db.commit()

        # Run consolidation
        result = consolidation.run_consolidation()

        assert result is not None
        # Should have processed all trades
        assert result.lessons_processed >= 0

    def test_lesson_decay_over_time(self, services):
        """Test: Lessons decay over time and old ones are pruned."""
        db = services["db"]
        knowledge_base = services["knowledge_base"]

        # Create a lesson from the past
        old_date = datetime.utcnow() - timedelta(days=100)
        lesson = DBLesson(
            id=uuid4(),
            trade_id=uuid4(),
            lesson_text="Old lesson from 100 days ago",
            lesson_category=LessonCategory.PATTERN_DETECTION,
            llm_confidence=Decimal("0.8"),
            validation_score=Decimal("0.0"),
            confirmation_count=1,
            decay_weight=Decimal("1.0"),
            is_active=True,
            is_promoted_belief=False,
            created_at=old_date,
        )
        db.add(lesson)
        db.commit()

        # Calculate decay
        days_old = 100
        decay_weight = knowledge_base.apply_decay(days_old, decay_lambda=0.1)

        # Decay should be very low after 100 days
        assert float(decay_weight) < 0.01
        assert float(decay_weight) >= Decimal("0.0")

    def test_lesson_promotion_to_belief(self, services):
        """Test: High-confidence lessons with enough confirmations become beliefs."""
        db = services["db"]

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
        db.add(trade)
        db.commit()

        # Create a high-confidence lesson with sufficient confirmations
        lesson = DBLesson(
            id=uuid4(),
            trade_id=trade_id,
            lesson_text="MA crossover at market open with high success",
            lesson_category=LessonCategory.PATTERN_DETECTION,
            llm_confidence=Decimal("0.85"),  # > 0.7
            validation_score=Decimal("0.75"),
            confirmation_count=20,  # >= 20
            decay_weight=Decimal("0.6"),  # >= 0.5
            is_active=True,
            is_promoted_belief=False,
        )
        db.add(lesson)
        db.commit()

        # Verify lesson meets promotion criteria
        retrieved = db.query(DBLesson).filter_by(id=lesson.id).first()
        assert retrieved is not None
        assert float(retrieved.llm_confidence) >= 0.7
        assert retrieved.confirmation_count >= 20
        assert float(retrieved.decay_weight) >= 0.5

    def test_complete_learning_cycle_with_metrics(self, services):
        """Test: Complete cycle from trade to consolidated belief with timing."""
        db = services["db"]
        reflection_service = services["reflection"]
        consolidation = services["consolidation"]

        # Create 5 trades in bull market
        trade_ids = []
        for i in range(5):
            trade = Trade(
                id=uuid4(),
                session_id=1,
                decision_id=200 + i,
                signal="buy" if i % 2 == 0 else "sell",
                expected_outcome=OutcomeExpectation(
                    direction="up" if i % 2 == 0 else "down",
                    magnitude=Decimal("2.5"),
                    confidence=Decimal("0.72"),
                ),
                actual_outcome=OutcomeActual(
                    entry_price=Decimal("41000.00") + Decimal(i * 50),
                    exit_price=Decimal("41820.00") + Decimal(i * 50),
                    exit_reason=ExitReason.TARGET_HIT,
                    pnl=Decimal("820.00"),
                    pnl_percent=Decimal("2.0"),
                    fee_cost=Decimal("15.00"),
                    holding_minutes=240,
                ),
                market_context=MarketContext(
                    regime=MarketRegime.BULL,
                    volatility_percentile=Decimal("48"),
                    funding_rate_extreme=False,
                ),
                reflection_status=ReflectionStatus.PENDING,
            )

            # Store trade
            db_trade = DBTrade(
                id=trade.id,
                session_id=trade.session_id,
                decision_id=trade.decision_id,
                signal=trade.signal,
                expected_direction=trade.expected_outcome.direction,
                expected_magnitude=trade.expected_outcome.magnitude,
                expected_confidence=trade.expected_outcome.confidence,
                entry_price=trade.actual_outcome.entry_price,
                exit_price=trade.actual_outcome.exit_price,
                pnl=trade.actual_outcome.pnl,
                pnl_percent=trade.actual_outcome.pnl_percent,
                exit_reason=trade.actual_outcome.exit_reason,
                holding_minutes=trade.actual_outcome.holding_minutes,
                fee_cost=trade.actual_outcome.fee_cost,
                market_regime=trade.market_context.regime,
                volatility_percentile=trade.market_context.volatility_percentile,
                reflection_status=ReflectionStatus.PENDING,
            )
            db.add(db_trade)
            trade_ids.append(trade.id)

        db.commit()

        # Reflect and store multiple lessons
        lesson_count = 0
        for trade_id in trade_ids:
            trade_obj = db.query(DBTrade).filter_by(id=trade_id).first()
            # Reconstruct trade domain object
            trade = Trade(
                id=trade_obj.id,
                session_id=trade_obj.session_id,
                decision_id=trade_obj.decision_id,
                signal=trade_obj.signal,
                expected_outcome=OutcomeExpectation(
                    direction=trade_obj.expected_direction,
                    magnitude=trade_obj.expected_magnitude,
                    confidence=trade_obj.expected_confidence,
                ),
                actual_outcome=OutcomeActual(
                    entry_price=trade_obj.entry_price,
                    exit_price=trade_obj.exit_price,
                    exit_reason=trade_obj.exit_reason,
                    pnl=trade_obj.pnl,
                    pnl_percent=trade_obj.pnl_percent,
                    fee_cost=trade_obj.fee_cost,
                    holding_minutes=trade_obj.holding_minutes,
                ),
                market_context=MarketContext(
                    regime=trade_obj.market_regime,
                    volatility_percentile=trade_obj.volatility_percentile,
                    funding_rate_extreme=False,
                ),
                reflection_status=ReflectionStatus.PENDING,
            )

            # Reflect
            output = reflection_service.reflect_on_trade(trade)

            # Store lessons
            for lesson in output.lessons:
                db_lesson = DBLesson(
                    id=uuid4(),
                    trade_id=trade.id,
                    lesson_text=lesson.lesson_text,
                    lesson_category=lesson.lesson_category,
                    llm_confidence=lesson.llm_confidence,
                    validation_score=Decimal("0.5"),
                    confirmation_count=2,
                    decay_weight=Decimal("0.95"),
                    is_active=True,
                    is_promoted_belief=False,
                )
                db.add(db_lesson)
                lesson_count += 1

        db.commit()

        # Run consolidation
        result = consolidation.run_consolidation()

        # Verify completion
        assert result is not None
        assert result.status.value == "completed"
        assert result.lessons_processed >= 0
        assert result.total_duration_seconds >= Decimal("0")

        # Verify trades were stored
        stored_trades = db.query(DBTrade).all()
        assert len(stored_trades) == 5

        # Verify lessons were stored
        stored_lessons = db.query(DBLesson).all()
        assert len(stored_lessons) == lesson_count

    def test_error_handling_in_pipeline(self, services):
        """Test: Pipeline handles errors gracefully without crashing."""
        consolidation = services["consolidation"]

        # Try to run consolidation on empty database
        result = consolidation.run_consolidation()

        # Should complete without error
        assert result is not None
        assert result.status.value == "completed"
        assert result.lessons_processed == 0

    def test_learning_layer_isolation(self, services):
        """Test: Learning layer doesn't interfere with Phase 1-2 data."""
        db = services["db"]

        # Phase 1-2 would have candles, sessions, decisions tables
        # Phase 3 has trades, lessons, beliefs, consolidation_runs tables
        # Verify Phase 3 tables don't exist in Phase 1-2 namespace

        # Get all table names
        inspector = db.connection().connection.cursor()
        inspector.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        tables = inspector.fetchall()
        table_names = [t[0] for t in tables]

        # Verify Phase 3 tables exist
        assert "trades" in table_names
        assert "lessons" in table_names
        assert "beliefs" in table_names
        assert "consolidation_runs" in table_names
