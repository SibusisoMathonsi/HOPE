-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Enable TimescaleDB (hypertables for time-series)
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- Create OHLCV time-series hypertable (for fast historical queries)
CREATE TABLE IF NOT EXISTS ohlcv_data (
  time TIMESTAMPTZ NOT NULL,
  symbol VARCHAR(10) NOT NULL,
  open DECIMAL(20,8),
  high DECIMAL(20,8),
  low DECIMAL(20,8),
  close DECIMAL(20,8),
  volume DECIMAL(20,8),
  exchange VARCHAR(20)
);

SELECT create_hypertable('ohlcv_data', 'time', if_not_exists => TRUE);

-- Index for efficient symbol+time queries
CREATE INDEX IF NOT EXISTS idx_ohlcv_symbol_time ON ohlcv_data(symbol, time DESC);

-- Market regimes (for agents to query current regime)
CREATE TABLE IF NOT EXISTS market_regimes (
  regime_id BIGSERIAL PRIMARY KEY,
  timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  regime_name VARCHAR(50),  -- 'trending_up', 'trending_down', 'mean_revert', 'choppy'
  confidence DECIMAL(3,2),
  volatility DECIMAL(5,2),
  correlation_matrix JSONB,
  applied_to_symbols TEXT[]
);

CREATE INDEX IF NOT EXISTS idx_market_regimes_timestamp ON market_regimes(timestamp DESC);
