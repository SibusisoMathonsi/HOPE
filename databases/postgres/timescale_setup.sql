-- TimescaleDB extension already enabled in pgvector_setup.sql
-- Additional time-series optimizations

-- Tick data (high-frequency)
CREATE TABLE IF NOT EXISTS tick_data (
  time TIMESTAMPTZ NOT NULL,
  symbol VARCHAR(10) NOT NULL,
  bid DECIMAL(20,8),
  ask DECIMAL(20,8),
  bid_size DECIMAL(20,8),
  ask_size DECIMAL(20,8),
  exchange VARCHAR(20)
);

SELECT create_hypertable('tick_data', 'time', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_tick_symbol_time ON tick_data(symbol, time DESC);

-- Order book snapshots (for analysis)
CREATE TABLE IF NOT EXISTS orderbook_snapshots (
  time TIMESTAMPTZ NOT NULL,
  symbol VARCHAR(10) NOT NULL,
  bid_levels JSONB,  -- Top 10 bid levels: [{price, size}, ...]
  ask_levels JSONB,  -- Top 10 ask levels
  exchange VARCHAR(20)
);

SELECT create_hypertable('orderbook_snapshots', 'time', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_orderbook_symbol_time ON orderbook_snapshots(symbol, time DESC);

-- Market depth (for risk calculations)
CREATE TABLE IF NOT EXISTS market_depth (
  time TIMESTAMPTZ NOT NULL,
  symbol VARCHAR(10) NOT NULL,
  imbalance_ratio DECIMAL(5,2),  -- bid_volume / ask_volume
  spread_bps DECIMAL(10,4),      -- Spread in basis points
  liquidity_score DECIMAL(3,2),  -- 0-1 score
  exchange VARCHAR(20)
);

SELECT create_hypertable('market_depth', 'time', if_not_exists => TRUE);

-- Compression for older data (auto-compress >7 days)
SELECT add_compression_policy('ohlcv_data', INTERVAL '7 days', if_not_exists => true);
SELECT add_compression_policy('tick_data', INTERVAL '7 days', if_not_exists => true);
SELECT add_compression_policy('orderbook_snapshots', INTERVAL '7 days', if_not_exists => true);
SELECT add_compression_policy('market_depth', INTERVAL '7 days', if_not_exists => true);
