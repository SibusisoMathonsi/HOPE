-- PostgreSQL Tier 0: Event Log (Append-only, immutable)
CREATE TABLE IF NOT EXISTS event_log (
  id BIGSERIAL PRIMARY KEY,
  event_type VARCHAR(50) NOT NULL,
  timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  source VARCHAR(50),
  payload JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_event_log_timestamp ON event_log(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_event_log_event_type ON event_log(event_type);
CREATE INDEX IF NOT EXISTS idx_event_log_source ON event_log(source);

-- Tier 2: Executed Trades
CREATE TABLE IF NOT EXISTS executed_trades (
  trade_id BIGSERIAL PRIMARY KEY,
  entry_timestamp TIMESTAMPTZ NOT NULL,
  exit_timestamp TIMESTAMPTZ,
  symbol VARCHAR(10) NOT NULL,
  side VARCHAR(10),
  entry_price DECIMAL(20,8) NOT NULL,
  exit_price DECIMAL(20,8),
  position_size DECIMAL(20,8),
  pnl DECIMAL(20,8),
  pnl_percent DECIMAL(5,2),
  status VARCHAR(20),
  initiating_agent VARCHAR(100),
  entry_event_id BIGINT REFERENCES event_log(id),
  exit_event_id BIGINT REFERENCES event_log(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trades_symbol ON executed_trades(symbol);
CREATE INDEX IF NOT EXISTS idx_trades_entry_timestamp ON executed_trades(entry_timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_trades_status ON executed_trades(status);

-- Tier 2: Agent Decisions
CREATE TABLE IF NOT EXISTS agent_decisions (
  decision_id BIGSERIAL PRIMARY KEY,
  timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  agent_name VARCHAR(100),
  agent_type VARCHAR(50),
  market_state JSONB,
  decision JSONB,
  reasoning TEXT,
  event_log_id BIGINT REFERENCES event_log(id)
);

CREATE INDEX IF NOT EXISTS idx_agent_decisions_timestamp ON agent_decisions(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_agent_decisions_agent ON agent_decisions(agent_name);

-- Tier 2: Trade Analysis (Post-Trade Reflection)
CREATE TABLE IF NOT EXISTS trade_analysis (
  analysis_id BIGSERIAL PRIMARY KEY,
  trade_id BIGINT REFERENCES executed_trades(trade_id),
  analysis_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  reflection_agent_output TEXT,
  lessons_extracted JSONB,
  confidence_score DECIMAL(3,2),
  market_context JSONB,
  predicted_vs_actual JSONB
);

CREATE INDEX IF NOT EXISTS idx_trade_analysis_trade_id ON trade_analysis(trade_id);
CREATE INDEX IF NOT EXISTS idx_trade_analysis_timestamp ON trade_analysis(analysis_timestamp DESC);

-- Tier 3: Lessons (Vector Embeddings)
CREATE TABLE IF NOT EXISTS lessons (
  lesson_id BIGSERIAL PRIMARY KEY,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  title VARCHAR(255),
  description TEXT,
  embedding vector(1536),
  confidence_score DECIMAL(3,2),
  decay_weight DECIMAL(3,2),
  half_life_days INT DEFAULT 30,
  times_applied INT DEFAULT 0,
  times_correct INT DEFAULT 0,
  market_context JSONB,
  applicable_symbols TEXT[],
  cross_regime BOOLEAN,
  source_trade_id BIGINT REFERENCES executed_trades(trade_id),
  reflected_by_agent VARCHAR(100),
  promoted_to_graph BOOLEAN DEFAULT FALSE,
  graph_edge_id VARCHAR(255)
);

CREATE INDEX IF NOT EXISTS idx_lessons_created ON lessons(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_lessons_confidence ON lessons(confidence_score DESC);

-- Risk Limits (Hard-coded Rust enforcement, logged in Python)
CREATE TABLE IF NOT EXISTS risk_limits (
  limit_id SERIAL PRIMARY KEY,
  limit_type VARCHAR(50),
  limit_value DECIMAL(20,8),
  description TEXT,
  enforced_by VARCHAR(50),  -- 'rust_daemon' or 'python'
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO risk_limits (limit_type, limit_value, description, enforced_by) VALUES
  ('max_position_usdt', 100000.00, 'Maximum position size', 'rust_daemon'),
  ('max_drawdown_percent', 15.00, 'Maximum underwater percentage', 'rust_daemon'),
  ('max_leverage', 1.0, 'No margin trading', 'rust_daemon')
ON CONFLICT DO NOTHING;

-- Session State (for quick recovery)
CREATE TABLE IF NOT EXISTS session_state (
  session_id SERIAL PRIMARY KEY,
  session_key VARCHAR(255) UNIQUE NOT NULL,
  session_value JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_session_state_key ON session_state(session_key);
