# Phase 3: Learning Layer Architecture & Blueprint

**Scope:** Episodic trade memory, LLM-based reflection, semantic knowledge base, and consolidation pipeline  
**Status:** Architecture & Design (before implementation)  
**Date:** November 25, 2026

---

## Overview

Phase 3 transforms the deterministic paper-trading system into a **learning-capable system** that:
1. Records every trade outcome with its context (expectations vs. reality)
2. Uses LLM-based reflection to extract lessons from successful and failed trades
3. Stores lessons in a semantic knowledge base for retrieval-augmented decision making
4. Automatically consolidates knowledge with statistical validation and decay

**Safety-First Design:** Learning outputs remain informational only. They do NOT bypass hard-coded risk limits or autonomy gates. Phase 1-2 deterministic safety is preserved.

---

## Phase 3 Objectives

✅ **Objective 1: Episodic Trade Memory**
- Record every trade: timestamp, signal, expected outcome, actual outcome, P&L
- Link decisions to market regime, strategy version, and agent inputs
- Enable outcome analysis (win/loss, Sharpe contribution, surprise metric)
- Store in Postgres with ACID guarantees

✅ **Objective 2: Reflection Agent**
- LLM analyzes each closed trade: "Why did this trade succeed/fail?"
- Compares expectation (from strategy) vs. reality (actual market move)
- Extracts one or more lessons (causal relationships, edge detection)
- Validates lessons against trade metadata (confidence scoring)
- Stores lessons with:
  - Lesson text (human-readable)
  - Associated trade ID
  - Confidence score (0.0-1.0)
  - Decay weight (exponential, re-confirmation needed)

✅ **Objective 3: Semantic Knowledge Base**
- Vector embeddings (pgvector) for similarity search across lessons
- Example queries:
  - "Find lessons about extreme funding rates causing reversals"
  - "What do we know about BTC breakouts after 20+ day consolidations?"
- Lessons automatically expire if not re-confirmed by new trades
- Statistical gating: Lesson must be confirmed by N≥20 trades before "promotion"

✅ **Objective 4: Consolidation Pipeline**
- Scheduled worker (runs daily/weekly)
- Deduplicates similar lessons
- Applies decay to old lessons
- Promotes high-confidence lessons to "beliefs"
- Prunes low-confidence or stale knowledge
- Logs consolidation decisions for audit

---

## Detailed Design

### 1. Database Schema (Postgres)

#### Table: `trades`
```sql
CREATE TABLE trades (
    id UUID PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES paper_sessions(id),
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    signal TEXT NOT NULL CHECK (signal IN ('hold', 'buy', 'sell')),
    
    -- Expected outcome (from strategy perspective)
    expected_direction TEXT NOT NULL CHECK (expected_direction IN ('up', 'down', 'neutral')),
    expected_magnitude NUMERIC NOT NULL CHECK (expected_magnitude > 0),
    expected_confidence NUMERIC NOT NULL CHECK (expected_confidence >= 0 AND expected_confidence <= 1),
    
    -- Actual outcome
    entry_price NUMERIC NOT NULL CHECK (entry_price > 0),
    exit_price NUMERIC NOT NULL CHECK (exit_price > 0),
    exit_reason TEXT NOT NULL CHECK (exit_reason IN ('target_hit', 'stop_loss', 'signal_reversed', 'drawdown_halt', 'timeout')),
    
    -- Metrics
    pnl NUMERIC NOT NULL,  -- -100.0 to 300.0+
    pnl_percent NUMERIC NOT NULL,  -- -100.0 to 500.0+
    fee_cost NUMERIC NOT NULL CHECK (fee_cost >= 0),
    holding_minutes INTEGER NOT NULL CHECK (holding_minutes > 0),
    
    -- Context
    market_regime TEXT NOT NULL,  -- 'bull', 'bear', 'sideways', 'unknown'
    volatility_percentile NUMERIC CHECK (volatility_percentile >= 0 AND volatility_percentile <= 100),
    funding_rate_extreme BOOLEAN DEFAULT FALSE,
    
    -- Tracking
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    reflection_status TEXT DEFAULT 'pending' CHECK (reflection_status IN ('pending', 'reflecting', 'completed', 'skipped')),
    reflection_completed_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_trades_session ON trades(session_id);
CREATE INDEX idx_trades_reflection_status ON trades(reflection_status);
```

#### Table: `lessons`
```sql
CREATE TABLE lessons (
    id UUID PRIMARY KEY,
    trade_id UUID NOT NULL REFERENCES trades(id),
    lesson_text TEXT NOT NULL,
    lesson_embedding VECTOR(1536),  -- pgvector OpenAI embedding
    
    -- Confidence and validation
    llm_confidence NUMERIC NOT NULL CHECK (llm_confidence >= 0 AND llm_confidence <= 1),
    validation_score NUMERIC NOT NULL DEFAULT 0.5 CHECK (validation_score >= 0 AND validation_score <= 1),
    
    -- Decay and re-confirmation
    confirmation_count INTEGER DEFAULT 0,
    last_confirmed_at TIMESTAMP WITH TIME ZONE,
    decay_weight NUMERIC NOT NULL DEFAULT 1.0 CHECK (decay_weight >= 0 AND decay_weight <= 1),
    
    -- Categorization
    lesson_category TEXT NOT NULL CHECK (lesson_category IN (
        'pattern_detection',      -- Market pattern leading to X outcome
        'timing_insight',         -- Timing matters for this signal
        'regime_dependency',      -- Outcome depends on market regime
        'correlation_discovery',  -- Asset correlation insight
        'risk_management',        -- Position sizing or stop insight
        'opportunity_missed',     -- When we should have traded but didn't
        'false_signal',          -- When signal was unreliable
        'edge_condition'         -- Condition that creates trading edge
    )),
    
    -- Tracking
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    is_active BOOLEAN DEFAULT TRUE,
    is_promoted_belief BOOLEAN DEFAULT FALSE
);

CREATE INDEX idx_lessons_trade ON lessons(trade_id);
CREATE INDEX idx_lessons_active ON lessons(is_active);
CREATE INDEX idx_lessons_embedding ON lessons USING ivfflat(lesson_embedding vector_cosine_ops);
```

#### Table: `beliefs`
```sql
CREATE TABLE beliefs (
    id UUID PRIMARY KEY,
    belief_text TEXT NOT NULL,
    belief_embedding VECTOR(1536),
    
    -- Confidence from multiple confirmed lessons
    confirmation_count INTEGER NOT NULL CHECK (confirmation_count >= 20),
    statistical_confidence NUMERIC NOT NULL CHECK (statistical_confidence >= 0.7),
    
    -- Decay
    decay_weight NUMERIC NOT NULL DEFAULT 1.0,
    last_reconfirmed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    
    -- Tracking
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    source_lessons TEXT[] NOT NULL,  -- Array of lesson IDs that led to belief
    is_active BOOLEAN DEFAULT TRUE
);

CREATE INDEX idx_beliefs_active ON beliefs(is_active);
CREATE INDEX idx_beliefs_embedding ON beliefs USING ivfflat(belief_embedding vector_cosine_ops);
```

#### Table: `consolidation_runs`
```sql
CREATE TABLE consolidation_runs (
    id SERIAL PRIMARY KEY,
    run_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    lessons_processed INTEGER NOT NULL,
    lessons_deduplicated INTEGER NOT NULL,
    lessons_pruned INTEGER NOT NULL,
    new_beliefs_created INTEGER NOT NULL,
    beliefs_decayed INTEGER NOT NULL,
    total_duration_seconds NUMERIC NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('running', 'completed', 'failed')),
    error_message TEXT
);
```

---

### 2. Services Layer

#### `LessonReflectionService`
```python
class ReflectionInput:
    trade: Trade  # Completed trade
    strategy_name: str
    expected_outcome: OutcomeExpectation
    actual_outcome: OutcomeActual
    market_context: MarketContext  # Regime, volatility, etc.

class ReflectionOutput:
    trade_id: UUID
    lessons: List[Lesson]  # 0 to N lessons extracted
    reflection_confidence: Decimal  # Overall confidence in this reflection

class LessonReflectionService:
    """
    Uses LLM to analyze trade outcomes and extract lessons.
    
    Temperature: 0.7 (deterministic but creative)
    Max tokens: 1024
    Model: OpenAI GPT-4 or Claude
    
    Fail-safe: If LLM fails, trade is marked 'skipped', not errored.
    """
    
    def reflect_on_trade(self, reflection_input: ReflectionInput) -> ReflectionOutput:
        """
        1. Build detailed prompt with trade context
        2. Call LLM to analyze outcome
        3. Parse structured JSON response (lessons + confidence)
        4. Validate each lesson (not contradicting beliefs)
        5. Store lessons in database
        6. Return output
        """
        pass
    
    def build_reflection_prompt(self, trade: Trade) -> str:
        """
        Example prompt:
        
        "You are a trading analyst reviewing a BTC trade outcome.
        
        TRADE CONTEXT:
        - Signal: BUY (MA Crossover)
        - Entry: $45,000
        - Exit: $45,500
        - Exit Reason: Target Hit
        - P&L: +$500 (+1.1%)
        - Holding Time: 2 hours
        
        EXPECTATION:
        - Expected direction: UP (confidence 0.65)
        - Expected magnitude: +2% over 24 hours
        
        MARKET CONTEXT:
        - Regime: Bull
        - Volatility: 65th percentile
        - Funding Rate: Normal
        
        ANALYSIS TASK:
        Explain why this trade succeeded or failed. Extract up to 3 specific, testable lessons.
        
        Return JSON:
        {
            \"outcome_analysis\": \"string\",
            \"lessons\": [
                {
                    \"lesson_text\": \"string\",
                    \"category\": \"pattern_detection|timing_insight|...\",
                    \"confidence\": 0.0-1.0
                }
            ],
            \"reflection_confidence\": 0.0-1.0
        }"
        """
        pass
    
    def validate_lesson(self, lesson: Lesson, existing_beliefs: List[Belief]) -> bool:
        """
        Check if lesson contradicts known beliefs.
        Return False if it does (contradictions not allowed).
        """
        pass
```

#### `KnowledgeBaseService`
```python
class KnowledgeBaseService:
    """
    Manages semantic knowledge base using pgvector.
    Handles lesson storage, similarity search, and embedding generation.
    """
    
    def store_lesson(self, lesson: Lesson, embedding: Vector) -> UUID:
        """Store lesson with embedding for similarity search."""
        pass
    
    def find_similar_lessons(
        self, 
        query_text: str, 
        limit: int = 5,
        min_decay_weight: Decimal = 0.3
    ) -> List[Lesson]:
        """
        Find lessons similar to query using vector similarity.
        Only return active lessons with sufficient decay weight.
        
        Uses cosine similarity on pgvector embeddings.
        """
        pass
    
    def search_by_category(
        self, 
        category: str, 
        limit: int = 10
    ) -> List[Lesson]:
        """Find all lessons in a category, ordered by confidence."""
        pass
    
    def apply_decay(self, days_old: int) -> Decimal:
        """
        Exponential decay: lessons lose weight over time.
        Formula: decay_weight = exp(-lambda * days_old)
        Lambda = 0.1 (half-life ≈ 7 days)
        
        Lessons with decay_weight < 0.1 are candidates for removal.
        """
        pass
```

#### `ConsolidationPipelineService`
```python
class ConsolidationPipelineService:
    """
    Runs scheduled (daily/weekly) consolidation:
    1. Identify duplicate/redundant lessons
    2. Apply decay to old lessons
    3. Promote high-confidence lessons to beliefs
    4. Prune low-confidence knowledge
    5. Log all decisions for audit
    """
    
    def run_consolidation(self) -> ConsolidationReport:
        """
        Main consolidation job.
        Called by scheduler (e.g., celery beat, APScheduler).
        """
        # 1. Reflect on all pending trades
        pending_trades = self.get_pending_trades()
        for trade in pending_trades:
            self.reflect_on_trade(trade)
        
        # 2. Identify and deduplicate lessons
        self.deduplicate_similar_lessons()
        
        # 3. Apply decay
        self.apply_decay_to_lessons()
        
        # 4. Promote lessons to beliefs
        self.promote_lessons_to_beliefs()
        
        # 5. Prune stale knowledge
        self.prune_inactive_knowledge()
        
        # 6. Log consolidation run
        self.log_consolidation_run(report)
        
        return report
    
    def deduplicate_similar_lessons(self) -> int:
        """
        Find highly similar lessons (cosine similarity > 0.9).
        Merge them: keep highest confidence, sum confirmation counts.
        Return number of deduplicates merged.
        """
        pass
    
    def promote_lessons_to_beliefs(self) -> int:
        """
        Criteria for promotion:
        - confirmation_count >= 20
        - statistical_confidence >= 0.7
        - decay_weight >= 0.5
        - Not contradicting existing beliefs
        
        Return number of new beliefs created.
        """
        pass
    
    def prune_inactive_knowledge(self) -> int:
        """
        Remove:
        - Lessons with decay_weight < 0.1 and not re-confirmed
        - Lessons marked inactive for > 90 days
        - Beliefs with zero recent confirmations
        
        Return number of items pruned.
        """
        pass
```

---

### 3. API Changes

#### New Endpoints

**`GET /api/v1/learning/trades`**
- List closed trades with outcomes
- Query: `session_id`, `signal`, `status` (pending/reflected/etc.)
- Response: paginated trades with P&L, reflection status

**`GET /api/v1/learning/trades/{trade_id}`**
- Get detailed trade outcome
- Response: trade + associated lessons

**`POST /api/v1/learning/reflect`**
- Manually trigger reflection on a specific trade
- Request: `trade_id`
- Response: lessons extracted

**`GET /api/v1/learning/lessons`**
- List all lessons
- Query: `category`, `active_only`, `min_confidence`
- Response: paginated lessons with metadata

**`GET /api/v1/learning/lessons/search`**
- Semantic search using pgvector
- Query: `q` (text query), `limit`, `min_decay_weight`
- Response: similar lessons ranked by similarity

**`GET /api/v1/learning/beliefs`**
- List promoted beliefs
- Response: paginated beliefs with confirmation counts

**`GET /api/v1/learning/consolidation/status`**
- Read status of last consolidation run
- Response: when last ran, how many lessons processed, etc.

**`POST /api/v1/learning/consolidation/run`**
- Manually trigger consolidation
- Response: report of deduplication, pruning, promotion

---

### 4. Worker & Scheduling

#### `ReflectionWorker` (Celery/APScheduler)
```python
class ReflectionWorker:
    """
    Background worker that runs reflection on completed trades.
    Triggered by:
    1. Scheduled daily job (run reflection batch)
    2. Event-driven: when paper session completes a trade
    
    Idempotency: If trade already reflected, skip.
    Failure handling: Mark trade 'skipped', log error, continue.
    """
    
    def process_pending_trades(self):
        """Find trades with status='pending', reflect on each."""
        pass
```

#### `ConsolidationScheduler` (APScheduler)
```python
class ConsolidationScheduler:
    """
    Runs consolidation pipeline on a schedule:
    - Daily: Deduplicate and apply decay
    - Weekly: Promote lessons to beliefs, prune stale knowledge
    """
    
    def configure_schedule(self):
        """
        scheduler.add_job(
            ConsolidationPipelineService.run_consolidation,
            'cron',
            day_of_week='mon-sun',  # Daily
            hour=23,  # Run at 11 PM UTC
            minute=0
        )
        """
        pass
```

---

### 5. Configuration

#### Environment Variables (New)
```bash
# PostgreSQL
PHASE_3_DATABASE_URL="postgresql://user:password@localhost:5432/btc_trader_phase3"
PHASE_3_DB_POOL_SIZE=10

# Embedding Model
PHASE_3_EMBEDDING_MODEL="text-embedding-3-small"  # OpenAI
PHASE_3_EMBEDDING_DIMENSION=1536

# LLM Reflection
PHASE_3_LLM_MODEL="gpt-4"  # or "claude-3-sonnet"
PHASE_3_LLM_TEMPERATURE=0.7
PHASE_3_LLM_MAX_TOKENS=1024
PHASE_3_LLM_API_KEY=<secret>

# Knowledge Management
PHASE_3_LESSON_DECAY_LAMBDA=0.1  # Half-life ≈ 7 days
PHASE_3_BELIEF_MIN_CONFIRMATION_COUNT=20
PHASE_3_BELIEF_MIN_CONFIDENCE=0.7
PHASE_3_PRUNE_AGE_DAYS=90

# Scheduling
PHASE_3_REFLECTION_BATCH_INTERVAL_HOURS=1  # Reflect every hour
PHASE_3_CONSOLIDATION_SCHEDULE="cron:23:00"  # Daily at 11 PM UTC
```

---

### 6. Testing Strategy

#### Unit Tests (Target: 40+ tests)
- Reflection prompt generation
- Embedding generation and similarity search
- Lesson validation (non-contradiction)
- Decay calculations
- Consolidation deduplication logic
- Belief promotion criteria

#### Integration Tests (Target: 15+ tests)
- Trade → Reflection → Lesson flow
- pgvector similarity search with real embeddings
- Consolidation pipeline end-to-end
- API endpoints with database

#### E2E Tests (Target: 3+ tests)
- Complete learning cycle: Trade → Reflect → Consolidate → Promote
- Knowledge retrieval via search
- Decay over time

---

### 7. Safety Boundaries (Preserved from Phase 1)

✅ **Learning is Informational Only**
- Lessons do NOT bypass hard-coded risk limits
- Lessons do NOT autonomously execute trades
- Lessons inform future decisions but don't override deterministic checks

✅ **LLM Containment**
- Temperature 0.7 (not 0, not 1.0)
- Max tokens limited (1024)
- Structured JSON output validation
- Trust tiers: external content never written directly
- Lessons must be validated before storage

✅ **Auditability**
- All reflections logged (which trade, what lesson, what confidence)
- Consolidation runs logged (dedup count, promotions, pruning)
- Lesson decay tracked with timestamps
- Full replay from raw trades possible

✅ **Fail-Safe**
- If LLM fails: trade marked 'skipped', not errored
- If embedding fails: lesson stored without embedding
- If consolidation fails: logged, retried next run
- No cascade failures

✅ **Statistical Discipline**
- Lessons require N≥20 confirmations before "promotion"
- Contradictions forbidden (validation gate)
- Decay requires re-confirmation (no eternal lessons)
- Empirical validation before belief elevation

---

### 8. Database Migration Strategy

Phase 3 adds Postgres while keeping SQLite for Phase 1-2:

```python
# Hybrid Approach:
# - Phase 1-2 continues using SQLite (paper_sessions, candles, etc.)
# - Phase 3 uses Postgres (trades, lessons, beliefs, consolidation_runs)
# - Bridge: Link via session_id foreign keys

# Migration script:
# 1. Create Postgres tables
# 2. Create migration history table
# 3. Load all closed trades from SQLite
# 4. Optionally reflect on historical trades
# 5. Mark migration complete
```

---

### 9. Integration with Phase 1-2

**No Breaking Changes:**
- Phase 1-2 continues unchanged (SQLite, deterministic strategy)
- Paper trading session lifecycle untouched
- API changes are additive (/api/v1/learning/* routes)
- Existing dashboard still works

**New Capabilities:**
- After each paper trade closes, reflection is triggered (async)
- Dashboard can optionally show lessons/beliefs (new panel)
- Future strategy (Phase 4) can retrieve lessons for decision-making

---

## Implementation Roadmap

### Week 1: Database & Schema
- [ ] Set up Postgres locally
- [ ] Create all tables and indexes
- [ ] Write migration scripts
- [ ] Test schema with queries

### Week 2: Core Services
- [ ] `LessonReflectionService` with LLM integration
- [ ] `KnowledgeBaseService` with pgvector
- [ ] Unit tests for both services

### Week 3: Consolidation Pipeline
- [ ] `ConsolidationPipelineService`
- [ ] Deduplication logic
- [ ] Decay calculations
- [ ] Belief promotion
- [ ] Unit tests

### Week 4: API & Integration
- [ ] New API endpoints
- [ ] Integration with paper trading
- [ ] Background workers (reflection, consolidation)
- [ ] Integration tests
- [ ] Dashboard updates (optional)

### Week 5: Testing & Documentation
- [ ] E2E tests
- [ ] Edge case testing
- [ ] Load testing (consolidation performance)
- [ ] Documentation update
- [ ] Handover

---

## Success Criteria

✅ Episodic trade memory fully captured  
✅ Reflection generates lessons for 100% of trades  
✅ Semantic search returns relevant lessons  
✅ Consolidation pipeline deduplicates and promotes correctly  
✅ All safety boundaries preserved  
✅ 60+ new tests, all passing  
✅ Zero technical debt  
✅ Production-ready deployment  

---

## Known Limitations & Deferred

- **No external data ingestion** (news, social media) - deferred to Phase 4
- **No LLM-based decision making** - Phase 4 ensemble uses lessons but doesn't trade autonomously
- **No distributed reflection workers** - single worker sufficient for research scale
- **No vector index optimization** - pgvector ivfflat adequate for N < 100K lessons

---

## Questions for Implementation

1. **LLM Provider:** OpenAI GPT-4, Claude 3, or other? (Affects costs, latency)
2. **Postgres Deployment:** Local, Docker, managed service (RDS/etc.)?
3. **Embedding Dimension:** 1536 (OpenAI) or 768 (others)?
4. **Reflection Trigger:** Async worker or inline after trade close?
5. **Historical Reflection:** Reflect on all past trades on Phase 3 startup?

---

**This blueprint is ready for Phase 2 (Scaffolding) implementation.**

Next: Begin Phase 2 with dependency installation and schema creation.
