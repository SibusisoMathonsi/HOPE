"""SQLAlchemy ORM models for HOPE Trading System"""
from sqlalchemy import Column, Integer, String, DateTime, Numeric, Boolean, JSON, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class EventLog(Base):
    """Tier 0: Immutable event log"""
    __tablename__ = "event_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(50), nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=func.now())
    source = Column(String(50), index=True)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now())


class ExecutedTrade(Base):
    """Tier 2: Executed trades"""
    __tablename__ = "executed_trades"

    trade_id = Column(Integer, primary_key=True, autoincrement=True)
    entry_timestamp = Column(DateTime(timezone=True), nullable=False)
    exit_timestamp = Column(DateTime(timezone=True))
    symbol = Column(String(10), nullable=False, index=True)
    side = Column(String(10))  # 'long' or 'short'
    entry_price = Column(Numeric(20, 8), nullable=False)
    exit_price = Column(Numeric(20, 8))
    position_size = Column(Numeric(20, 8))
    pnl = Column(Numeric(20, 8))
    pnl_percent = Column(Numeric(5, 2))
    status = Column(String(20), index=True)  # 'open', 'closed', 'stopped'
    initiating_agent = Column(String(100))
    entry_event_id = Column(Integer, ForeignKey("event_log.id"))
    exit_event_id = Column(Integer, ForeignKey("event_log.id"))
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now())


class AgentDecision(Base):
    """Tier 2: Agent voting decisions"""
    __tablename__ = "agent_decisions"

    decision_id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=func.now())
    agent_name = Column(String(100), index=True)
    agent_type = Column(String(50))
    market_state = Column(JSON)
    decision = Column(JSON)  # {action, confidence, reasoning}
    reasoning = Column(String)
    event_log_id = Column(Integer, ForeignKey("event_log.id"))


class TradeAnalysis(Base):
    """Tier 2: Post-trade reflection output"""
    __tablename__ = "trade_analysis"

    analysis_id = Column(Integer, primary_key=True, autoincrement=True)
    trade_id = Column(Integer, ForeignKey("executed_trades.trade_id"))
    analysis_timestamp = Column(DateTime(timezone=True), nullable=False, default=func.now())
    reflection_agent_output = Column(String)
    lessons_extracted = Column(JSON)
    confidence_score = Column(Numeric(3, 2))
    market_context = Column(JSON)
    predicted_vs_actual = Column(JSON)


class Lesson(Base):
    """Tier 3: Semantic lessons with vector embeddings"""
    __tablename__ = "lessons"

    lesson_id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, default=func.now(), onupdate=func.now())
    title = Column(String(255))
    description = Column(String)
    # embedding = Column(Vector(1536))  # Will be handled by pgvector separately
    confidence_score = Column(Numeric(3, 2))
    decay_weight = Column(Numeric(3, 2))
    half_life_days = Column(Integer, default=30)
    times_applied = Column(Integer, default=0)
    times_correct = Column(Integer, default=0)
    market_context = Column(JSON)
    applicable_symbols = Column(JSON)  # Array of symbols
    cross_regime = Column(Boolean)
    source_trade_id = Column(Integer, ForeignKey("executed_trades.trade_id"))
    reflected_by_agent = Column(String(100))
    promoted_to_graph = Column(Boolean, default=False)
    graph_edge_id = Column(String(255))


class RiskLimit(Base):
    """Hard-coded risk limits"""
    __tablename__ = "risk_limits"

    limit_id = Column(Integer, primary_key=True)
    limit_type = Column(String(50))
    limit_value = Column(Numeric(20, 8))
    description = Column(String)
    enforced_by = Column(String(50))  # 'rust_daemon' or 'python'
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now())


class SessionState(Base):
    """Session state for quick recovery"""
    __tablename__ = "session_state"

    session_id = Column(Integer, primary_key=True)
    session_key = Column(String(255), unique=True, index=True)
    session_value = Column(JSON)
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, default=func.now(), onupdate=func.now())
