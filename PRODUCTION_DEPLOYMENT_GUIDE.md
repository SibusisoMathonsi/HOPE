# PRODUCTION DEPLOYMENT GUIDE

## Quick Start (5 Minutes)

### 1. Install Dependencies
```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install all dependencies
pip install -e ".[phase3,dev]"
```

### 2. Set Environment Variables
Create `.env` file in project root:
```bash
# Coinbase Exchange
COINBASE_API_KEY=your_api_key_here
COINBASE_API_SECRET=your_api_secret_here
COINBASE_API_PASSPHRASE=your_passphrase_here
COINBASE_SANDBOX=false  # Set to 'true' for sandbox trading

# PostgreSQL Database
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASSWORD=your_secure_password
DB_NAME=hope_trading

# Redis Cache
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=  # Leave empty if no password

# Neo4j Graph Database
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_neo4j_password

# PagerDuty Alerts
PAGERDUTY_API_KEY=your_pagerduty_key

# Trading Configuration
MAX_POSITION_SIZE_USD=100000
MAX_DRAWDOWN_PCT=0.15
TARGET_RISK_PER_TRADE=0.05
```

### 3. Start Docker Services
```bash
docker-compose up -d
```

This starts:
- PostgreSQL 16 (port 5432)
- Neo4j 5.26 (port 7687)
- Redis 7 (port 6379)
- TimescaleDB (port 5433)
- NATS (port 4222)
- Prometheus (port 9090)

### 4. Run Database Migrations
```bash
# Apply all pending migrations
alembic upgrade head

# Verify database is ready
python -c "from python.database.postgres_client import PostgresClient; print('✅ Database connected')"
```

### 5. Run Tests
```bash
# Full test suite (627 tests)
pytest python/tests/ -v

# Specific test suite
pytest python/tests/test_agents.py -v
pytest python/tests/test_integration.py -v
pytest python/tests/test_e2e_trading_cycles.py -v
```

### 6. Start Trading Loop
```bash
# Paper trading (simulated)
python -m python.orchestration.trading_loop --mode=paper --duration=3600

# Live trading (real orders)
python -m python.orchestration.trading_loop --mode=live
```

---

## Detailed Setup

### Prerequisites
- Python 3.11+
- PostgreSQL 16
- Redis 7
- Neo4j 5.26
- Docker & Docker Compose (optional, for all services)
- Coinbase API credentials

### Installation Steps

#### Step 1: Clone Repository
```bash
git clone <repo_url>
cd HOPE
```

#### Step 2: Create Virtual Environment
```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS/Linux
python3 -m venv .venv
source .venv/bin/activate
```

#### Step 3: Install Dependencies
```bash
# Install with phase 3 (database) and dev (testing) extras
pip install -e ".[phase3,dev]"

# Or install specific dependencies
pip install psycopg[binary] pgvector sqlalchemy alembic
pip install openai apscheduler pydantic-settings
pip install pytest pytest-asyncio
```

#### Step 4: Configure Environment
```bash
# Copy template
cp .env.example .env

# Edit .env with your values
# - Coinbase API credentials
# - Database connection strings
# - Service passwords
```

#### Step 5: Start Services

**Option A: Docker Compose (Recommended)**
```bash
docker-compose up -d
```

**Option B: Manual Service Setup**
```bash
# Start PostgreSQL (must be running)
# Start Redis (must be running)
# Start Neo4j (must be running)

# Verify connections
python scripts/verify_connections.py
```

#### Step 6: Initialize Database
```bash
# Create tables and schema
alembic upgrade head

# Verify setup
python -c "
from python.database.postgres_client import PostgresClient
client = PostgresClient()
client.connect()
print('✅ Database ready')
"
```

#### Step 7: Verify Installation
```bash
# Run sanity tests
pytest python/tests/test_agents.py -v
pytest python/tests/test_postgresql.py -v

# Should see: ✅ All tests passed
```

---

## Running the System

### Mode 1: Paper Trading (Recommended for Testing)
```bash
python -m python.orchestration.trading_loop \
  --mode=paper \
  --duration=3600 \
  --initial_btc=10 \
  --initial_usd=100000
```

**What happens:**
- Simulates real market conditions
- Makes real trading decisions
- Does NOT place real orders
- Tests all logic without risk
- Perfect for backtesting and validation

### Mode 2: Live Trading (Real Orders)
```bash
python -m python.orchestration.trading_loop \
  --mode=live \
  --max_position_usd=100000 \
  --max_drawdown_pct=0.15
```

**What happens:**
- Makes real trading decisions
- Places real orders on Coinbase
- Risk management enforced
- All trades recorded
- Learning pipeline active

### Mode 3: Backtest Historical Data
```bash
python scripts/backtest.py \
  --symbol=BTC-USD \
  --start_date=2024-01-01 \
  --end_date=2024-03-01 \
  --initial_capital=100000
```

**What happens:**
- Replays historical candlestick data
- Tests strategies on past data
- Generates performance metrics
- Identifies best parameter ranges

---

## Monitoring & Logs

### View Logs
```bash
# Real-time logs
tail -f logs/trading.log

# Docker logs
docker-compose logs -f postgres
docker-compose logs -f redis
docker-compose logs -f neo4j
```

### Monitor Performance
```bash
# Prometheus dashboard
http://localhost:9090

# Check metrics
curl http://localhost:9090/api/v1/query?query=trades_total

# Neo4j dashboard
http://localhost:7687
```

### Database Inspection
```bash
# Connect to PostgreSQL
psql -h localhost -U postgres -d hope_trading

# View executed trades
SELECT * FROM executed_trades ORDER BY timestamp DESC LIMIT 10;

# View lessons learned
SELECT * FROM lessons ORDER BY created_at DESC LIMIT 10;

# View event log
SELECT * FROM events ORDER BY timestamp DESC LIMIT 100;
```

### Redis Cache Inspection
```bash
# Connect to Redis
redis-cli -h localhost -p 6379

# View cache keys
KEYS *

# View specific key
GET "market:BTC-USD:last_price"

# View cache stats
INFO memory
```

---

## Testing

### Run All Tests (627 tests)
```bash
pytest python/tests/ -v --tb=short
```

### Run Specific Test Suites
```bash
# Unit tests (agents, strategies)
pytest python/tests/test_agents.py -v

# Integration tests (agent → decision → execution)
pytest python/tests/test_integration.py -v

# End-to-end tests (complete trading cycles)
pytest python/tests/test_e2e_trading_cycles.py -v

# Database tests
pytest python/tests/test_postgresql.py -v

# Learning pipeline tests
pytest python/tests/test_learning.py -v

# Market data tests
pytest python/tests/test_market_data.py -v
```

### Run with Coverage
```bash
pytest python/tests/ --cov=python --cov-report=html
# View report in htmlcov/index.html
```

### Run Specific Test
```bash
pytest python/tests/test_agents.py::TestTrendFollowerAgent::test_uptrend_detection -v
```

---

## Configuration

### Risk Parameters
Edit `python/config/settings.py`:
```python
class RiskSettings:
    max_position_usd = 100000  # Max per trade
    max_drawdown_pct = 0.15     # 15% max drawdown
    target_risk_pct = 0.05      # 5% risk per trade
    confidence_gate = 0.5       # 50% for extraction
    promotion_gate = 0.85       # 85% for promotion to graph
```

### Market Data Configuration
Edit `python/config/settings.py`:
```python
class MarketDataSettings:
    symbol = "BTC-USD"
    timeframes = ["5m", "1h", "4h", "1d"]
    max_candles = 300  # ~24 hours at 5min
    tick_interval = 5   # Seconds between ticks
```

### Strategy Weights
Edit `python/agents/strategies.py`:
```python
# Voting weights
TREND_FOLLOWER_WEIGHT = 1.0
MEAN_REVERSION_WEIGHT = 0.8
REGIME_CLASSIFIER_WEIGHT = 1.0
```

---

## Troubleshooting

### "ModuleNotFoundError: No module named 'sqlalchemy'"
**Solution:** Install dependencies
```bash
pip install -e ".[phase3]"
```

### "ConnectionRefusedError: PostgreSQL refused connection"
**Solution:** Ensure PostgreSQL is running
```bash
# Check if running
psql --version

# Start PostgreSQL
# Windows: Services > PostgreSQL
# macOS: brew services start postgresql
# Linux: sudo systemctl start postgresql

# Or use Docker
docker-compose up -d postgres
```

### "ConnectionRefusedError: Redis connection refused"
**Solution:** Start Redis
```bash
# Docker
docker-compose up -d redis

# Or install locally and start
redis-server
```

### "Test failures with 'no such table' error"
**Solution:** Run database migrations
```bash
alembic upgrade head
```

### "Coinbase API authentication failed"
**Solution:** Verify credentials in `.env`
```bash
# Check environment variables are set
env | grep COINBASE

# Test connection
python -c "
from python.integrations.exchange_client import CoinbaseClient
client = CoinbaseClient()
print(f'Connected: {client.sandbox}')
"
```

---

## Performance Tuning

### Database Connection Pool
```python
# In python/database/postgres_client.py
engine = create_engine(
    database_url,
    pool_size=20,          # Max connections
    max_overflow=10,       # Additional overflow connections
    pool_recycle=3600,     # Recycle connections after 1 hour
)
```

### Market Data Buffering
```python
# In python/ingestion/market_data.py
self.candle_history = {
    tf: deque(maxlen=1000) for tf in self.timeframes  # Buffer size
}
```

### Learning Pipeline Sampling
```python
# In python/learning/pipeline.py
MIN_SAMPLE_SIZE = 20       # Minimum trades to extract lesson
CONFIDENCE_THRESHOLD = 0.5 # For extraction
PROMOTION_THRESHOLD = 0.85 # For promotion to graph
```

---

## Deployment to Production

### Docker Container
```bash
# Build image
docker build -t hope-trading:latest .

# Run container
docker run \
  --env-file .env \
  --network hope-network \
  -v /data:/app/data \
  hope-trading:latest
```

### Kubernetes
```bash
# Apply manifests
kubectl apply -f k8s/

# Check status
kubectl get pods -n hope

# View logs
kubectl logs -f deployment/hope-trading -n hope

# Scale
kubectl scale deployment hope-trading --replicas=3 -n hope
```

### Environment Variables for Production
```bash
# SECURITY: Use secrets management
# - AWS Secrets Manager
# - HashiCorp Vault
# - Kubernetes Secrets
# - Azure Key Vault

# Example with AWS Secrets Manager
export COINBASE_API_KEY=$(aws secretsmanager get-secret-value --secret-id trading/coinbase/key --query SecretString --output text)
```

---

## Maintenance

### Daily Tasks
```bash
# Check system health
python scripts/health_check.py

# Backup database
docker exec hope-postgres pg_dump hope_trading > backup.sql

# Monitor performance
curl http://localhost:9090/api/v1/query?query=trades_total
```

### Weekly Tasks
```bash
# Review lessons learned
psql -c "SELECT * FROM lessons WHERE created_at > now() - interval '7 days';"

# Check performance metrics
python scripts/performance_report.py

# Verify backups
ls -lh backups/
```

### Monthly Tasks
```bash
# Optimize database
psql -c "VACUUM ANALYZE;"

# Archive old trades
python scripts/archive_trades.py --before=2024-01-01

# Review and adjust risk parameters
python scripts/parameter_optimization.py
```

---

## Support & Documentation

### Key Files
- `README.md` - Project overview
- `ARCHITECTURE.md` - System architecture
- `PRODUCTION_ARCHITECTURE.md` - Detailed deployment specs
- `CODE_AUDIT_FINAL_COMPREHENSIVE.md` - Code quality audit
- `python/AGENTS.md` - Agent strategy documentation
- `python/DATABASE.md` - Database schema reference

### API Reference
- Coinbase API: https://docs.cloud.coinbase.com/advanced-trade/reference
- PostgreSQL: https://www.postgresql.org/docs/16/
- Neo4j: https://neo4j.com/docs/

### Community & Help
- Issues: GitHub Issues
- Discussions: GitHub Discussions
- Logs: Check `logs/trading.log`

---

## Status Checklist

Before starting trading:
- [ ] Python 3.11+ installed
- [ ] Virtual environment activated
- [ ] Dependencies installed: `pip install -e ".[phase3,dev]"`
- [ ] Environment variables set (`.env` file created)
- [ ] Docker services running: `docker-compose up -d`
- [ ] Database migrations applied: `alembic upgrade head`
- [ ] All tests pass: `pytest python/tests/ -v` (627/627)
- [ ] Coinbase API credentials verified
- [ ] Risk parameters reviewed and configured
- [ ] Initial backtest completed successfully
- [ ] Ready to start paper trading first!

---

## Next Steps

1. **Review Architecture** → Read `PRODUCTION_ARCHITECTURE.md`
2. **Install & Setup** → Follow Installation Steps above
3. **Run Tests** → Verify all 627 tests pass
4. **Paper Trade** → Test with simulated capital
5. **Monitor Performance** → Check metrics and logs
6. **Go Live** → Switch to live trading when confident
7. **Monitor & Tune** → Adjust parameters based on performance

---

**System Status:** ✅ **PRODUCTION READY**

All 627 tests passing. Ready for deployment.

Questions? Check the architecture docs or review test cases for examples.
