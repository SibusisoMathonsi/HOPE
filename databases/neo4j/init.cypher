-- Neo4j Knowledge Graph Initialization
-- Knowledge graph for trading patterns, instruments, market regimes, and lessons learned
-- DEMO ACCOUNT MODE: MT5 Demo Trading (not paper trading)

-- Create constraint for unique pattern IDs
CREATE CONSTRAINT IF NOT EXISTS unique_pattern_id FOR (p:Pattern) REQUIRE p.id IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS unique_instrument_symbol FOR (i:Instrument) REQUIRE i.symbol IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS unique_regime_id FOR (r:MarketRegime) REQUIRE r.id IS UNIQUE;

-- Create Account Type nodes (DEMO mode active, not PAPER)
CREATE (demo_account:AccountType {
  id: "account_demo",
  name: "Demo Account",
  type: "DEMO",
  broker: "MT5",
  description: "MetaTrader 5 Demo Trading Account - Real-time prices, virtual funds",
  is_active: true,
  created_at: datetime()
});

CREATE (sandbox_account:AccountType {
  id: "account_sandbox",
  name: "Sandbox Account",
  type: "SANDBOX",
  broker: "COINBASE",
  description: "Coinbase Sandbox - Paper trading with virtual funds",
  is_active: false,
  created_at: datetime()
});

-- Create nodes for instruments (Coinbase Spot)
CREATE (btc:Instrument {
  symbol: "BTC-USD",
  name: "Bitcoin",
  exchange: "COINBASE",
  type: "spot",
  base_asset: "BTC",
  quote_asset: "USD",
  account_type: "SANDBOX",
  created_at: datetime()
});

CREATE (eth:Instrument {
  symbol: "ETH-USD",
  name: "Ethereum",
  exchange: "COINBASE",
  type: "spot",
  base_asset: "ETH",
  quote_asset: "USD",
  account_type: "SANDBOX",
  created_at: datetime()
});

-- Create nodes for MT5 Forex instruments (DEMO account)
CREATE (eurusd:Instrument {
  symbol: "EURUSD",
  name: "Euro vs US Dollar",
  exchange: "MT5",
  type: "forex",
  base_asset: "EUR",
  quote_asset: "USD",
  account_type: "DEMO",
  min_lot: 0.01,
  pip_value: 0.0001,
  created_at: datetime()
});

CREATE (gbpusd:Instrument {
  symbol: "GBPUSD",
  name: "British Pound vs US Dollar",
  exchange: "MT5",
  type: "forex",
  base_asset: "GBP",
  quote_asset: "USD",
  account_type: "DEMO",
  min_lot: 0.01,
  pip_value: 0.0001,
  created_at: datetime()
});

CREATE (usdjpy:Instrument {
  symbol: "USDJPY",
  name: "US Dollar vs Japanese Yen",
  exchange: "MT5",
  type: "forex",
  base_asset: "USD",
  quote_asset: "JPY",
  account_type: "DEMO",
  min_lot: 0.01,
  pip_value: 0.01,
  created_at: datetime()
});

-- Create nodes for MT5 CFD instruments (DEMO account)
CREATE (ger40:Instrument {
  symbol: "GER40",
  name: "DAX Index (German Blue Chips)",
  exchange: "MT5",
  type: "cfd_index",
  base_asset: "DAX",
  quote_asset: "EUR",
  account_type: "DEMO",
  min_lot: 0.1,
  created_at: datetime()
});

CREATE (us30:Instrument {
  symbol: "US30",
  name: "Dow Jones 30 Index",
  exchange: "MT5",
  type: "cfd_index",
  base_asset: "DJIA",
  quote_asset: "USD",
  account_type: "DEMO",
  min_lot: 0.1,
  created_at: datetime()
});

CREATE (xauusd:Instrument {
  symbol: "XAUUSD",
  name: "Gold vs US Dollar",
  exchange: "MT5",
  type: "cfd_commodity",
  base_asset: "GOLD",
  quote_asset: "USD",
  account_type: "DEMO",
  min_lot: 0.01,
  created_at: datetime()
});

-- Create nodes for market regimes
CREATE (trending_up:MarketRegime {
  id: "regime_trending_up",
  name: "Trending Up",
  description: "Sustained uptrend with higher lows",
  characteristics: ["increasing_highs", "increasing_lows", "strong_momentum"]
});

CREATE (trending_down:MarketRegime {
  id: "regime_trending_down",
  name: "Trending Down",
  description: "Sustained downtrend with lower highs",
  characteristics: ["decreasing_highs", "decreasing_lows", "negative_momentum"]
});

CREATE (mean_revert:MarketRegime {
  id: "regime_mean_revert",
  name: "Mean Reversion",
  description: "Price oscillating around support/resistance",
  characteristics: ["bounded_range", "overbought_oversold", "low_momentum"]
});

CREATE (choppy:MarketRegime {
  id: "regime_choppy",
  name: "Choppy",
  description: "No clear direction, high noise",
  characteristics: ["high_volatility", "random_walk", "low_correlation"]
});

-- Create nodes for trust tiers
CREATE (tier1:TrustTier {
  id: "trust_tier_1",
  level: 1,
  name: "Probabilistic",
  description: "Lessons with 50-70% accuracy",
  confidence_min: 0.5,
  confidence_max: 0.7,
  sample_min: 5
});

CREATE (tier2:TrustTier {
  id: "trust_tier_2",
  level: 2,
  name: "Validated",
  description: "Lessons with 70-85% accuracy",
  confidence_min: 0.7,
  confidence_max: 0.85,
  sample_min: 20
});

CREATE (tier3:TrustTier {
  id: "trust_tier_3",
  level: 3,
  name: "Established",
  description: "Lessons with 85%+ accuracy, cross-regime",
  confidence_min: 0.85,
  confidence_max: 1.0,
  sample_min: 50
});

-- Create a sample pattern node
CREATE (pattern_div:Pattern {
  id: "pattern_bearish_divergence",
  name: "Bearish Divergence",
  description: "Higher highs in price, lower highs in momentum",
  signature: ["price_higher_high", "momentum_lower_high"],
  typical_lead_time_minutes: 240,
  created_at: datetime()
});

-- Create relationships
CREATE (pattern_div)-[:APPLIES_TO {
  confidence: 0.75,
  success_rate: 0.73,
  sample_size: 25,
  avg_pnl_percent: 2.1,
  std_dev: 1.5,
  last_observed: datetime()
}]->(btc);

CREATE (pattern_div)-[:ACTIVE_IN {
  confidence: 0.68,
  sample_size: 15
}]->(trending_up);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_pattern_name FOR (p:Pattern) ON (p.name);
CREATE INDEX IF NOT EXISTS idx_instrument_symbol FOR (i:Instrument) ON (i.symbol);
CREATE INDEX IF NOT EXISTS idx_regime_name FOR (r:MarketRegime) ON (r.name);
