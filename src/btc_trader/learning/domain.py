"""Phase 3 learning layer domain models."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID


class LessonCategory(str, Enum):
    """Categorization of lessons extracted from trades."""

    PATTERN_DETECTION = "pattern_detection"
    TIMING_INSIGHT = "timing_insight"
    REGIME_DEPENDENCY = "regime_dependency"
    CORRELATION_DISCOVERY = "correlation_discovery"
    RISK_MANAGEMENT = "risk_management"
    OPPORTUNITY_MISSED = "opportunity_missed"
    FALSE_SIGNAL = "false_signal"
    EDGE_CONDITION = "edge_condition"


class ReflectionStatus(str, Enum):
    """Status of trade reflection processing."""

    PENDING = "pending"
    REFLECTING = "reflecting"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"


class ExitReason(str, Enum):
    """Why a trade was exited."""

    TARGET_HIT = "target_hit"
    STOP_LOSS = "stop_loss"
    SIGNAL_REVERSED = "signal_reversed"
    DRAWDOWN_HALT = "drawdown_halt"
    TIMEOUT = "timeout"


class MarketRegime(str, Enum):
    """Current market regime classification."""

    BULL = "bull"
    BEAR = "bear"
    SIDEWAYS = "sideways"
    UNKNOWN = "unknown"


class ConsolidationStatus(str, Enum):
    """Status of consolidation pipeline run."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class OutcomeExpectation:
    """What the strategy expected from a trade."""

    direction: str  # 'up', 'down', 'neutral'
    magnitude: Decimal  # Expected price change percentage
    confidence: Decimal  # Strategy confidence (0.0-1.0)


@dataclass(frozen=True)
class OutcomeActual:
    """What actually happened in the trade."""

    entry_price: Decimal
    exit_price: Decimal
    exit_reason: ExitReason
    pnl: Decimal  # Profit/loss in absolute terms
    pnl_percent: Decimal  # Profit/loss percentage
    fee_cost: Decimal  # Fees paid
    holding_minutes: int


@dataclass(frozen=True)
class MarketContext:
    """Market conditions when trade was executed."""

    regime: MarketRegime
    volatility_percentile: Decimal | None = None  # 0-100
    funding_rate_extreme: bool = False


@dataclass(frozen=True)
class Trade:
    """Completed trade record for reflection."""

    id: UUID
    session_id: int
    decision_id: int
    signal: str  # 'hold', 'buy', 'sell'
    expected_outcome: OutcomeExpectation
    actual_outcome: OutcomeActual
    market_context: MarketContext
    reflection_status: ReflectionStatus = ReflectionStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    reflection_completed_at: datetime | None = None


@dataclass(frozen=True)
class Lesson:
    """Extracted lesson from a trade outcome."""

    id: UUID
    trade_id: UUID
    lesson_text: str
    lesson_category: LessonCategory
    llm_confidence: Decimal  # LLM's confidence (0.0-1.0)
    validation_score: Decimal = Decimal("0.5")  # Initial validation (0.0-1.0)
    confirmation_count: int = 0
    decay_weight: Decimal = Decimal("1.0")
    is_active: bool = True
    is_promoted_belief: bool = False
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_confirmed_at: datetime | None = None


@dataclass(frozen=True)
class Belief:
    """Promoted lesson (high confidence, multiply confirmed)."""

    id: UUID
    belief_text: str
    confirmation_count: int  # Must be >= 20
    statistical_confidence: Decimal  # Must be >= 0.7
    decay_weight: Decimal = Decimal("1.0")
    is_active: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_reconfirmed_at: datetime = field(default_factory=datetime.utcnow)


@dataclass(frozen=True)
class ReflectionInput:
    """Input to reflection service."""

    trade: Trade
    strategy_name: str = "moving_average_crossover"


@dataclass(frozen=True)
class ReflectionOutput:
    """Output from reflection service."""

    trade_id: UUID
    lessons: list[Lesson] = field(default_factory=list)
    reflection_confidence: Decimal = Decimal("0.5")
    llm_model: str = "gpt-4"
    tokens_used: int = 0


@dataclass(frozen=True)
class ConsolidationReport:
    """Report from consolidation pipeline run."""

    lessons_processed: int
    lessons_deduplicated: int
    lessons_pruned: int
    new_beliefs_created: int
    beliefs_decayed: int
    total_duration_seconds: Decimal
    status: ConsolidationStatus
    error_message: str | None = None
