# PRODUCTION POLYGLOT AI BTC TRADING SYSTEM - ARCHITECTURE

**Status:** Phase 1 - Architecture Blueprint  
**Scope:** Full 5-layer polyglot architecture with amnesia-proof memory  
**Languages:** Python, Rust, Go  
**Databases:** PostgreSQL (pgvector), Neo4j, Redis, TimescaleDB  
**Safety Model:** Rust hard-boundary execution daemon with microsecond precision  

---

## 1. SYSTEM OVERVIEW

```
┌──────────────────────────────────────────────────────────────────────┐
│                    ORCHESTRATION LAYER (Python)                      │
│  - LangGraph agent coordinator                                       │
│  - Analysis agents (Trend, Mean-Reversion, Regime, Risk)             │
│  - Deliberation layer (Risk officer, drawdown manager)               │
│  - Reflection service (learning pipeline)                            │
│  - REST API server                                                   │
│  - Websocket: dashboard telemetry                                    │
└──────────────┬───────────────────────────────────────────────────────┘
               │ gRPC (NATS message bus)
               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    INGESTION LAYER (Rust + Go)                       │
│  Rust:                          Go:                                  │
│  - Binance/Kraken tick feed    - News aggregator                     │
│  - Order book stream           - On-chain monitor                    │
│  - Backtest engine             - Funding rates, liquidations         │
│  - Event validation            - WebSocket manager (1000s)           │
└──────────────┬───────────────────────────────────────────────────────┘
               │ Events logged
               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                   TIER 0: EVENT LOG (PostgreSQL)                     │
│  - Append-only immutable log                                         │
│  - Every tick, decision, execution logged                            │
│  - 100% audit trail for compliance                                   │
└──────────────────────────────────────────────────────────────────────┘
               │ Analyzed by
               ▼
┌──────────────────────────────────────────────────────────────────────┐
│          TIER 1-2: EPISODIC MEMORY (PostgreSQL + Redis)              │
│  - executed_trades: every trade with entry/exit/PnL                 │
│  - trade_analysis: post-trade reflection outcomes                   │
│  - agent_decisions: each agent vote timestamped                     │
│  - Redis cache: current session state (positions, votes)             │
└──────────────────────────────────────────────────────────────────────┘
               │ Reflected on
               ▼
┌──────────────────────────────────────────────────────────────────────┐
│          TIER 3: SEMANTIC KNOWLEDGE (pgvector + Neo4j)               │
│  pgvector:                      Neo4j:                               │
│  - Lessons: (embedding, text,   - Nodes: patterns, instruments      │
│    confidence, decay_weight,    - Edges: correlation, causation     │
│    market_context_jsonb)        - Relationship weights               │
│  - Similarity search: top-k     - Graph queries: "if X then Y"       │
│    past situations before trade - Trust tiers: confidence scoring    │
└──────────────────────────────────────────────────────────────────────┘
               │ Decision approval
               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                EXECUTION LAYER (Rust Hard-Boundary)                  │
│  - gRPC endpoint: ONLY entry point to exchanges                      │
│  - Hard-coded position limits (compile-time constants)               │
│  - Hard-coded max drawdown limits                                    │
│  - Order signing (private keys NEVER leave Rust)                     │
│  - Submission to exchange API                                        │
│  - Response validation & confirmation logging                        │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 2. FOLDER STRUCTURE

```
btc-trading-system/
│
├── python/                           # Python orchestration
│   ├── orchestrator/
│   │   ├── __init__.py
│   │   ├── langgraph_orchestrator.py # Main LangGraph agent coordinator
│   │   ├── state_machine.py          # State management
│   │   └── message_bus.py            # NATS client
│   │
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── strategy_agents.py        # Trend, mean-reversion agents
│   │   ├── regime_classifier.py      # Volatility/market regime
│   │   ├── risk_agent.py             # Correlation, VaR checks
│   │   └── deliberation_layer.py     # Risk officer, drawdown manager
│   │
│   ├── learning/
│   │   ├── __init__.py
│   │   ├── reflection_service.py     # Post-trade analysis
│   │   ├── consolidation_pipeline.py # Nightly reflection → lessons
│   │   ├── vector_embedder.py        # Lesson → embedding
│   │   └── graph_promoter.py         # Lessons → graph edges
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── rest_server.py            # FastAPI server
│   │   ├── grpc_client.py            # Rust execution daemon gRPC client
│   │   └── websocket_handler.py      # Telemetry broadcast
│   │
│   ├── database/
│   │   ├── __init__.py
│   │   ├── postgres_client.py        # PostgreSQL connection + queries
│   │   ├── neo4j_client.py           # Neo4j KG queries
│   │   ├── redis_client.py           # Redis session cache
│   │   ├── models.py                 # SQLAlchemy ORM models
│   │   └── migrations/               # Alembic migrations
│   │
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_agents.py            # Unit tests for strategy agents
│   │   ├── test_learning.py          # Learning pipeline tests
│   │   ├── test_integration.py       # End-to-end integration
│   │   └── fixtures.py               # Mock market data
│   │
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py               # Environment-based config
│   │   └── constants.py              # Hardcoded safety limits
│   │
│   ├── requirements.txt              # Python dependencies
│   ├── pyproject.toml                # Poetry config (alternative)
│   └── main.py                       # Entry point
│
├── rust/                             # Rust execution daemon + ingestion
│   ├── Cargo.toml                    # Cargo manifest
│   ├── Cargo.lock
│   │
│   ├── src/
│   │   ├── main.rs                   # Daemon entry point
│   │   ├── lib.rs
│   │   │
│   │   ├── execution/
│   │   │   ├── mod.rs
│   │   │   ├── order_validator.rs    # Hard-coded position/drawdown checks
│   │   │   ├── order_signer.rs       # Private key management
│   │   │   └── exchange_client.rs    # Binance/Kraken REST client
│   │   │
│   │   ├── ingestion/
│   │   │   ├── mod.rs
│   │   │   ├── binance_feed.rs       # Binance WebSocket tick stream
│   │   │   ├── kraken_feed.rs        # Kraken WebSocket tick stream
│   │   │   ├── order_book.rs         # Order book aggregator
│   │   │   └── event_logger.rs       # PostgreSQL event log writer
│   │   │
│   │   ├── backtest/
│   │   │   ├── mod.rs
│   │   │   ├── engine.rs             # Ultra-fast backtester
│   │   │   ├── fee_model.rs          # Realistic slippage/fees
│   │   │   └── metrics.rs            # Sharpe, drawdown, Calmar
│   │   │
│   │   ├── grpc/
│   │   │   ├── mod.rs
│   │   │   ├── service.rs            # gRPC server
│   │   │   └── proto/                # Protocol Buffer definitions
│   │   │       └── execution.proto
│   │   │
│   │   ├── safety/
│   │   │   ├── mod.rs
│   │   │   ├── position_limits.rs    # Hard-coded caps
│   │   │   ├── drawdown_guard.rs     # Max underwater %
│   │   │   └── risk_check.rs         # Validation engine
│   │   │
│   │   └── config.rs                 # Compile-time constants
│   │
│   ├── tests/
│   │   ├── order_validation_tests.rs
│   │   ├── backtest_tests.rs
│   │   └── integration_tests.rs
│   │
│   └── benches/
│       └── backtest_benchmarks.rs
│
├── go/                               # Go concurrency layer
│   ├── go.mod
│   ├── go.sum
│   │
│   ├── cmd/
│   │   ├── market_aggregator/
│   │   │   └── main.go               # Market data aggregator daemon
│   │   ├── news_ingester/
│   │   │   └── main.go               # News feed aggregator
│   │   └── onchain_monitor/
│   │       └── main.go               # On-chain data fetcher
│   │
│   ├── pkg/
│   │   ├── market/
│   │   │   ├── binance.go
│   │   │   ├── kraken.go
│   │   │   └── types.go
│   │   ├── news/
│   │   │   ├── fetcher.go
│   │   │   └── parsers.go
│   │   ├── onchain/
│   │   │   ├── coinglass.go
│   │   │   ├── funding_rates.go
│   │   │   └── liquidations.go
│   │   ├── nats/
│   │   │   └── publisher.go          # NATS event publisher
│   │   └── health/
│   │       └── checks.go             # Service health probes
│   │
│   └── tests/
│       ├── market_test.go
│       ├── news_test.go
│       └── onchain_test.go
│
├── databases/                        # Database schemas + init scripts
│   ├── postgres/
│   │   ├── init.sql                  # Schema: event_log, trades, decisions
│   │   ├── pgvector_setup.sql        # pgvector extension + lessons table
│   │   └── timescale_setup.sql       # TimescaleDB OHLCV hypertables
│   │
│   ├── neo4j/
│   │   ├── init.cypher               # Knowledge graph initialization
│   │   └── indexes.cypher            # Graph indexes for performance
│   │
│   └── redis/
│       └── init.lua                  # Lua scripts for atomic operations
│
├── docker/
│   ├── Dockerfile.python
│   ├── Dockerfile.rust
│   ├── Dockerfile.go
│   └── docker-compose.yml            # PostgreSQL, Neo4j, Redis, NATS
│
├── proto/                            # Protocol Buffer definitions
│   ├── execution.proto               # gRPC service: order submission
│   ├── market_data.proto             # gRPC service: tick streaming
│   └── learning.proto                # gRPC service: lesson queries
│
├── tests/
│   ├── e2e/
│   │   ├── test_full_trading_loop.py      # Complete cycle test
│   │   ├── test_learning_cycle.py         # Memory → decision → outcome
│   │   ├── test_risk_limits.py            # Drawdown/position enforcement
│   │   └── test_polyglot_integration.py   # Rust ↔ Python ↔ Go
│   │
│   └── fixtures/
│       ├── market_data_fixtures.csv       # Mock OHLCV data
│       ├── trade_outcomes.json            # Sample trade results
│       └── news_articles.json             # Sample news feed
│
├── docs/
│   ├── ARCHITECTURE.md                    # This file
│   ├── API.md                             # REST + gRPC API specs
│   ├── SAFETY_MODEL.md                    # Rust safety layer details
│   ├── MEMORY_TIERS.md                    # Amnesia-proof design
│   ├── DEPLOYMENT.md                      # Production deployment guide
│   └── RUNBOOK.md                         # Operational procedures
│
├── scripts/
│   ├── setup_databases.sh                 # Initialize all DBs
│   ├── deploy.sh                          # Production deployment
│   ├── health_check.sh                    # Service health monitoring
│   ├── backtest_runner.py                 # Backtest executor
│   └── performance_reporter.py            # Metrics aggregator
│
├── docker-compose.yml                # Complete stack provisioning
├── Makefile                          # Build shortcuts
├── README.md                          # Getting started
└── .env.example                       # Environment template
```

---

## 3. DATABASE SCHEMAS

### PostgreSQL: Tier 0 (Event Log) + Tier 2 (Episodic Memory)

```sql
-- TIER 0: APPEND-ONLY EVENT LOG (Immutable)
CREATE TABLE event_log (
  id BIGSERIAL PRIMARY KEY,
  event_type VARCHAR(50) NOT NULL,  -- 'market_tick', 'agent_vote', 'trade_executed', etc.
  timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  source VARCHAR(50),                -- 'binance', 'kraken', 'agent_xyz', 'execution'
  payload JSONB NOT NULL,            -- Event-specific data
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY RANGE (timestamp);    -- Monthly partitions for performance

-- TIER 2: EXECUTED TRADES
CREATE TABLE executed_trades (
  trade_id BIGSERIAL PRIMARY KEY,
  entry_timestamp TIMESTAMPTZ NOT NULL,
  exit_timestamp TIMESTAMPTZ,
  symbol VARCHAR(10) NOT NULL,       -- BTCUSDT, ETHUSDT, etc.
  side VARCHAR(10),                  -- 'long', 'short'
  entry_price DECIMAL(20,8) NOT NULL,
  exit_price DECIMAL(20,8),
  position_size DECIMAL(20,8),
  pnl DECIMAL(20,8),                 -- Profit/loss in USDT
  pnl_percent DECIMAL(5,2),          -- P&L as percentage
  status VARCHAR(20),                -- 'open', 'closed', 'stopped'
  initiating_agent VARCHAR(100),     -- Which agent triggered this
  entry_event_id BIGINT REFERENCES event_log(id),
  exit_event_id BIGINT REFERENCES event_log(id)
);

-- TIER 2: AGENT DECISIONS
CREATE TABLE agent_decisions (
  decision_id BIGSERIAL PRIMARY KEY,
  timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  agent_name VARCHAR(100),
  agent_type VARCHAR(50),            -- 'trend_follower', 'mean_revertant', etc.
  market_state JSONB,                -- Current OHLCV, indicators
  decision JSONB,                    -- {action: 'BUY'|'SELL'|'HOLD', confidence: 0.0-1.0, ...}
  reasoning TEXT,                    -- LLM reasoning
  event_log_id BIGINT REFERENCES event_log(id)
);

-- TIER 2: TRADE ANALYSIS (Post-Trade Reflection)
CREATE TABLE trade_analysis (
  analysis_id BIGSERIAL PRIMARY KEY,
  trade_id BIGINT REFERENCES executed_trades(trade_id),
  analysis_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  reflection_agent_output TEXT,      -- LLM reflection on what happened
  lessons_extracted JSONB,           -- Structured lessons
  confidence_score DECIMAL(3,2),     -- 0.0 - 1.0
  market_context JSONB,              -- Regime, vol, correlation at time of trade
  predicted_vs_actual JSONB          -- Agent prediction vs outcome
);
```

### PostgreSQL: Tier 3 (pgvector Semantic Knowledge)

```sql
-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- TIER 3: SEMANTIC LESSONS (Vector Embeddings)
CREATE TABLE lessons (
  lesson_id BIGSERIAL PRIMARY KEY,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  
  -- Lesson content
  title VARCHAR(255),
  description TEXT,                  -- Semantic lesson text
  embedding vector(1536),            -- OpenAI embeddings (1536-dim)
  
  -- Trust & decay
  confidence_score DECIMAL(3,2),     -- 0.0 - 1.0
  decay_weight DECIMAL(3,2),         -- Halving period: days since creation
  half_life_days INT DEFAULT 30,     -- Lessons decay over time
  times_applied INT DEFAULT 0,       -- How many trades referenced this lesson
  times_correct INT DEFAULT 0,       -- Positive outcomes
  
  -- Market context
  market_context JSONB,              -- {regime: 'trending', vol: 'high', ...}
  applicable_symbols TEXT[],         -- ['BTCUSDT', 'ETHUSDT']
  cross_regime BOOLEAN,              -- True if works across regimes
  
  -- Lineage
  source_trade_id BIGINT REFERENCES executed_trades(trade_id),
  reflected_by_agent VARCHAR(100),
  promoted_to_graph BOOLEAN DEFAULT FALSE,
  graph_edge_id VARCHAR(255)         -- Neo4j edge ID if promoted
);

-- Vector similarity search index
CREATE INDEX ON lessons USING ivfflat (embedding vector_cosine_ops) WITH (lists=100);
```

### Neo4j: Knowledge Graph (Trust Tiers)

```cypher
-- Node types
CREATE CONSTRAINT uniqueness_market_patterns ON (p:Pattern) ASSERT p.id IS UNIQUE;
CREATE CONSTRAINT uniqueness_instruments ON (i:Instrument) ASSERT i.symbol IS UNIQUE;

-- Nodes
CREATE (pattern_a:Pattern {
  id: "uuid",
  name: "High Vol + Bearish Divergence",
  confidence: 0.85,
  decay_weight: 0.92,
  times_observed: 24,
  times_correct: 20,
  created_at: timestamp(),
  half_life_days: 30
});

CREATE (instrument:Instrument {
  symbol: "BTCUSDT",
  exchange: "BINANCE",
  type: "perpetual"
});

-- Edges (relationships with trust tiers)
CREATE (pattern_a)-[:APPLIES_TO {
  confidence: 0.80,
  success_rate: 0.75,
  sample_size: 20,
  avg_pnl_percent: 2.5,
  std_dev: 1.2,
  last_occurrence: timestamp()
}]->(instrument);

-- Causation edges
CREATE (pattern_a)-[:PREDICTS {
  prediction: "Market reversal within 4h",
  accuracy: 0.78,
  lead_time_minutes: 240
}]->(another_pattern);
```

### Redis: Session State (Tier 1 Working Memory)

```
# Current session state
session:current:position                    # {symbol, side, entry_price, size}
session:current:risk_state                  # {max_drawdown_allowed, current_drawdown}
session:current:agent_votes                 # {agent_xyz: 'BUY', agent_abc: 'HOLD'}
session:current:market_ticks                # Latest OHLCV for active symbols

# Cache TTLs
session:trades_30d                          # Last 30 days of closed trades (1800s)
session:recent_lessons_top_k                # Top-k lessons for similarity (600s)
session:market_regime                       # Current regime classification (300s)
```

---

## 4. API SPECIFICATIONS

### Python REST Server (FastAPI)

```
GET  /health                                 # Service health
GET  /dashboard                              # Current state telemetry
GET  /trades?limit=100&offset=0              # Trade history
GET  /trades/{trade_id}/analysis             # Post-trade analysis
GET  /agent/{agent_name}/decisions           # Agent vote history
GET  /lessons?symbol=BTCUSDT&top_k=10        # Semantic lesson retrieval
POST /backtest                               # Trigger backtest job
GET  /backtest/{job_id}                      # Backtest results
POST /learning/consolidate                   # Trigger nightly consolidation
GET  /risk/status                            # Current risk metrics
WS   /telemetry                              # WebSocket: real-time updates
```

### Rust gRPC Server (Execution Daemon)

```proto
service ExecutionService {
  rpc SubmitOrder(OrderRequest) returns (OrderResponse);
  rpc QueryPosition(PositionRequest) returns (PositionResponse);
  rpc GetOrderStatus(OrderStatusRequest) returns (OrderStatusResponse);
}

message OrderRequest {
  string symbol = 1;
  string side = 2;              // 'BUY' or 'SELL'
  double quantity = 3;
  double price = 4;
  string order_type = 5;        // 'LIMIT', 'MARKET', 'STOP_LOSS'
}

message OrderResponse {
  bool success = 1;
  string order_id = 2;
  string error_message = 3;
  string hard_limit_violation = 4;  // If rejected by safety layer
}
```

---

## 5. MESSAGE BUS (NATS)

```
Events Published:
  market.tick.{symbol}            → Rust ingestion → Python analysis
  agent.vote.{agent_name}         → Python agents → Deliberation layer
  trade.executed                  → Rust execution → Event log
  trade.closed                    → Deliberation → Learning pipeline
  lesson.promoted                 → Learning → Neo4j graph
  risk.alert                      → Risk layer → Dashboard
```

---

## 6. SAFETY MODEL: Rust Hard-Boundary

### Compile-Time Constants (Immutable)

```rust
// MAX POSITION SIZE (in USDT)
pub const MAX_POSITION_USDT: f64 = 100_000.0;

// MAX DRAWDOWN BEFORE PANIC-SELL
pub const MAX_DRAWDOWN_PERCENT: f64 = 15.0;

// MAX LEVERAGE
pub const MAX_LEVERAGE: f64 = 1.0;  // No margin

// EXECUTION TIMEOUT (microseconds)
pub const ORDER_TIMEOUT_MICROS: u64 = 500_000;  // 500ms hard limit

// Private key storage: NEVER logged, NEVER exposed
static PRIVATE_KEY: &str = env!("SIGNING_KEY_SECRET");
```

### Order Validation Pipeline

```
Python decision (gRPC call)
  ↓
Rust daemon receives: {symbol, side, quantity, price}
  ↓
[1] Validate quantity ≤ MAX_POSITION_USDT
  ↓
[2] Check current drawdown ≤ MAX_DRAWDOWN_PERCENT
  ↓
[3] Validate price within reasonable bounds (not typo)
  ↓
[4] Check exchange connectivity
  ↓
[5] Sign order with private key
  ↓
[6] Submit to exchange
  ↓
[7] Log execution event
  ↓
Response back to Python: {success, order_id or error}
```

### Idempotency & Recovery

- Every order gets a unique UUID
- Exchange confirmed → stored in event log
- Rust daemon can replay state from event log on restart
- Python can never query or modify Rust state directly

---

## 7. AMNESIA-PROOF MEMORY ARCHITECTURE

### Tier 0 → Tier 1 → Tier 2 → Tier 3 Flow

```
Market tick event (Rust ingestion)
  ↓
EVENT_LOG: {timestamp, symbol, ohlcv, vol, ...}  [Immutable]
  ↓
Redis (Tier 1): session_cache[symbol] = latest_tick
  ↓
Analysis layer retrieves from Redis
  ↓
Agents vote (agent_decisions table)
  ↓
Deliberation layer (Python risk officer)
  ↓
Rust execution daemon validates & signs
  ↓
Trade executed → executed_trades table
  ↓
Nightly: Reflection service runs
  ↓
trade_analysis: LLM reflects on outcome
  ↓
Lessons extracted → pgvector embedding
  ↓
Top-performing lessons promoted to Neo4j
  ↓
Next trading session: Agents query Neo4j + pgvector for lessons
  ↓
Memory system "remembers" edge cases & patterns from 6 months ago
```

### Decay & Promotion

**Lesson Decay (Tier 3):**
- Confidence scores decay with half-life: `confidence(t) = confidence(0) * 0.5^(t / half_life_days)`
- After 90 days with no positive outcomes → soft-delete (archived, not forgotten)

**Lesson Promotion (Tier 2 → Tier 3):**
- Minimum sample size: **N ≥ 20 observations** (prevents false positives)
- Cross-regime validation: lesson must work in ≥2 market regimes
- Confidence threshold: **C ≥ 0.70** (70% accuracy minimum)
- Statistical gate: **Sharpe > 0.5** on out-of-sample trades

---

## 8. TESTING STRATEGY

### Unit Tests (Python + Rust)
- Strategy agent logic (trend, mean-reversion)
- Risk calculations (drawdown, position sizing)
- Order validation (all edge cases)
- Vector/graph queries

### Integration Tests
- Python → gRPC → Rust execution daemon
- Event log → Redis cache → Analysis layer
- Learning pipeline: trade → reflection → lesson → graph

### E2E Tests
- Complete trading loop: market data → analysis → decision → execution → trade logged
- Learning cycle: trade closed → reflection → lesson promoted → lesson applied to new trade
- Safety enforcement: attempt order over limit → Rust rejects

### Stress Tests
- 1000 market ticks per second (throughput)
- 100 concurrent agent votes (parallelism)
- 10,000 vector similarity searches (pgvector performance)
- Backtest on 2 years of OHLCV (historical validation)

---

## 9. DEPLOYMENT MODEL

### Development (Local)
- Docker Compose: PostgreSQL, Neo4j, Redis, NATS
- Python orchestrator: `python main.py`
- Rust daemon: `cargo run --release`
- Go services: `go run ./cmd/...`

### Production (Cloud - e.g., AWS EC2)
- Kubernetes or Docker Swarm orchestration
- Managed PostgreSQL (RDS with pgvector AMI)
- Managed Neo4j (self-hosted or Neo4j Aura)
- Redis cluster
- NATS cluster
- Rust daemon on dedicated instance (critical path)
- Python services on scalable instances
- Go services on separate instances

### Monitoring & Observability
- Prometheus metrics: Rust latency, Python decision time, Neo4j query duration
- Jaeger distributed tracing: gRPC calls, database queries
- ELK stack: centralized logging
- Custom dashboard: live position, agent votes, P&L

---

## 10. SAFETY & COMPLIANCE

### Hardcoded Limits (Rust Layer)
✅ Max position: $100k  
✅ Max leverage: 1.0x  
✅ Max drawdown: 15%  
✅ Order timeout: 500ms  
✅ Private keys: Rust only  

### Audit Trail (Tier 0 Event Log)
✅ Every trade logged immutably  
✅ Every agent vote timestamped  
✅ Every reflection recorded  
✅ Compliance query: `SELECT * FROM event_log WHERE timestamp BETWEEN X AND Y`

### Learning Safeguards
✅ Minimum sample size (N≥20)  
✅ Cross-regime validation  
✅ Confidence thresholds  
✅ Decay weights: stale lessons deprioritized  
✅ Leaderboard: reflection agent calibration tracked

---

## 11. PHASE ROADMAP

| Phase | Focus | Completion Criteria |
|-------|-------|---------------------|
| **1** | Architecture blueprint | ✅ This document |
| **2** | Scaffolding + Docker stack | All services start, health checks pass |
| **3** | Core logic (Python agents, Rust daemon) | Unit tests 100% green |
| **4** | Integration (gRPC, event log, learning) | Integration tests pass |
| **5** | E2E (full trading loop, backtest validation) | Live paper trading loop, Sharpe > 0 |
| **6** | Production hardening (monitoring, deployment) | Ready for real capital |

---

**Next Step:** Proceed to Phase 2 (Scaffolding & Infrastructure)

