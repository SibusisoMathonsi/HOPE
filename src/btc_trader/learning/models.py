"""SQLAlchemy models for Phase 3 learning layer."""

from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

from btc_trader.learning.domain import (
    ConsolidationStatus,
    ExitReason,
    LessonCategory,
    MarketRegime,
    ReflectionStatus,
)

Base = declarative_base()


class DBTrade(Base):
    """Trade outcome record for reflection."""

    __tablename__ = "trades"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, nullable=False)
    session_id = Column(Integer, nullable=False)  # FK to paper_sessions
    decision_id = Column(Integer, nullable=False)  # FK to decisions
    signal = Column(String(10), nullable=False)  # 'hold', 'buy', 'sell'

    # Expected outcome
    expected_direction = Column(String(20), nullable=False)  # 'up', 'down', 'neutral'
    expected_magnitude = Column(Numeric(10, 4), nullable=False)
    expected_confidence = Column(Numeric(3, 2), nullable=False)

    # Actual outcome
    entry_price = Column(Numeric(20, 8), nullable=False)
    exit_price = Column(Numeric(20, 8), nullable=False)
    exit_reason = Column(Enum(ExitReason), nullable=False)

    # Metrics
    pnl = Column(Numeric(20, 8), nullable=False)
    pnl_percent = Column(Numeric(10, 4), nullable=False)
    fee_cost = Column(Numeric(20, 8), nullable=False, default=0)
    holding_minutes = Column(Integer, nullable=False)

    # Context
    market_regime = Column(Enum(MarketRegime), nullable=False)
    volatility_percentile = Column(Numeric(5, 2), nullable=True)
    funding_rate_extreme = Column(Boolean, default=False)

    # Tracking
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reflection_status = Column(
        Enum(ReflectionStatus), nullable=False, default=ReflectionStatus.PENDING
    )
    reflection_completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    lessons = relationship("DBLesson", back_populates="trade", cascade="all, delete")

    # Indexes
    __table_args__ = (
        Index("idx_trades_session", "session_id"),
        Index("idx_trades_reflection_status", "reflection_status"),
    )


class DBLesson(Base):
    """Extracted lesson from a trade outcome."""

    __tablename__ = "lessons"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, nullable=False)
    trade_id = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("trades.id", ondelete="CASCADE"),
        nullable=False,
    )
    lesson_text = Column(Text, nullable=False)
    lesson_category = Column(Enum(LessonCategory), nullable=False)

    # Confidence and validation
    llm_confidence = Column(Numeric(3, 2), nullable=False)
    validation_score = Column(Numeric(3, 2), nullable=False, default=0.5)

    # Decay and re-confirmation
    confirmation_count = Column(Integer, default=0)
    last_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    decay_weight = Column(Numeric(3, 2), nullable=False, default=1.0)

    # Status
    is_active = Column(Boolean, default=True)
    is_promoted_belief = Column(Boolean, default=False)

    # Tracking
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Relationships
    trade = relationship("DBTrade", back_populates="lessons")

    # Indexes
    __table_args__ = (
        Index("idx_lessons_trade", "trade_id"),
        Index("idx_lessons_active", "is_active"),
        Index("idx_lessons_category", "lesson_category"),
    )


class DBBelief(Base):
    """Promoted lesson (high confidence, multiply confirmed)."""

    __tablename__ = "beliefs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, nullable=False)
    belief_text = Column(Text, nullable=False)

    # Confidence
    confirmation_count = Column(Integer, nullable=False)
    statistical_confidence = Column(Numeric(3, 2), nullable=False)

    # Decay
    decay_weight = Column(Numeric(3, 2), nullable=False, default=1.0)
    last_reconfirmed_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Status
    is_active = Column(Boolean, default=True)

    # Tracking
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Indexes
    __table_args__ = (Index("idx_beliefs_active", "is_active"),)


class DBConsolidationRun(Base):
    """Record of a consolidation pipeline run."""

    __tablename__ = "consolidation_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    # Counts
    lessons_processed = Column(Integer, nullable=False, default=0)
    lessons_deduplicated = Column(Integer, nullable=False, default=0)
    lessons_pruned = Column(Integer, nullable=False, default=0)
    new_beliefs_created = Column(Integer, nullable=False, default=0)
    beliefs_decayed = Column(Integer, nullable=False, default=0)

    # Metrics
    total_duration_seconds = Column(Numeric(10, 2), nullable=False)
    status = Column(
        Enum(ConsolidationStatus), nullable=False, default=ConsolidationStatus.RUNNING
    )
    error_message = Column(Text, nullable=True)
