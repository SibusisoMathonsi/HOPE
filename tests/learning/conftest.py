"""Pytest fixtures for Phase 3 learning layer tests."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from btc_trader.learning.domain import (
    ExitReason,
    Lesson,
    LessonCategory,
    MarketContext,
    MarketRegime,
    OutcomeActual,
    OutcomeExpectation,
    Trade,
)
from btc_trader.learning.models import Base


@pytest.fixture(scope="session")
def test_db_url():
    """Use in-memory SQLite for tests (pgvector not available in test)."""
    return "sqlite:///:memory:"


@pytest.fixture(scope="function")
def db_engine(test_db_url):
    """Create test database engine."""
    engine = create_engine(test_db_url, echo=False)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Create test database session."""
    Session = sessionmaker(bind=db_engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture
def sample_trade():
    """Create a sample trade for testing."""
    return Trade(
        id=uuid4(),
        session_id=1,
        decision_id=100,
        signal="buy",
        expected_outcome=OutcomeExpectation(
            direction="up",
            magnitude=Decimal("2.0"),
            confidence=Decimal("0.65"),
        ),
        actual_outcome=OutcomeActual(
            entry_price=Decimal("45000.00"),
            exit_price=Decimal("45500.00"),
            exit_reason=ExitReason.TARGET_HIT,
            pnl=Decimal("500.00"),
            pnl_percent=Decimal("1.11"),
            fee_cost=Decimal("5.00"),
            holding_minutes=120,
        ),
        market_context=MarketContext(
            regime=MarketRegime.BULL,
            volatility_percentile=Decimal("65"),
            funding_rate_extreme=False,
        ),
    )


@pytest.fixture
def sample_lesson(sample_trade):
    """Create a sample lesson for testing."""
    return Lesson(
        id=uuid4(),
        trade_id=sample_trade.id,
        lesson_text="BTC breakouts after 20+ day consolidations tend to hold gains",
        lesson_category=LessonCategory.PATTERN_DETECTION,
        llm_confidence=Decimal("0.78"),
        validation_score=Decimal("0.6"),
        confirmation_count=0,
        decay_weight=Decimal("1.0"),
        is_active=True,
        is_promoted_belief=False,
    )


@pytest.fixture
def mock_openai_api_key():
    """Return a mock OpenAI API key for testing."""
    return "sk-test-" + "0" * 48
