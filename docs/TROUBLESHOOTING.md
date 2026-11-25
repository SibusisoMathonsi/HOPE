# Troubleshooting Guide

## Decision Tree

### Trading System Not Working

```
START: Is trading system running?
├─ No → Go to "Pod Crashes" section
└─ Yes → Are orders being placed?
    ├─ No → Go to "Order Execution Failures"
    └─ Yes → Is PnL updating?
        ├─ No → Go to "PnL Calculation Issues"
        └─ Yes → System OK
```

### API Not Responding

```
START: Can you reach API endpoint?
├─ No, connection refused → Go to "API Connection Issues"
├─ No, timeout → Go to "API Timeout Issues"
└─ Yes → Check response code
    ├─ 500 → Go to "API Errors"
    ├─ 503 → Go to "API Overload"
    └─ Other → Go to "API Unexpected Response"
```

### Database Issues

```
START: Can you connect to database?
├─ No → Go to "Database Connection Issues"
└─ Yes → Check query performance
    ├─ Slow queries → Go to "Slow Database Queries"
    ├─ Queries failing → Go to "Database Query Errors"
    └─ Database running out of space → Go to "Database Storage Issues"
```

---

## Common Issues and Solutions

### Pod Crashes

**Symptoms:**
- Pod repeatedly restarts
- CrashLoopBackOff status
- Restart count increasing

**Diagnosis:**
```bash
# Get pod status
kubectl get pod <pod-name> -o wide

# Check restart count
kubectl describe pod <pod-name> | grep "Restart Count"

# Get logs
kubectl logs <pod-name> --tail=100
kubectl logs <pod-name> --previous  # From last run
```

**Solutions by error:**

| Error | Root Cause | Fix |
|-------|-----------|-----|
| `OOMKilled` | Out of memory | Increase memory: `kubectl set resources deployment/hope --limits=memory=4Gi` |
| `Segmentation fault` | Memory corruption | Restart pod: `kubectl rollout restart deployment/hope` |
| `ImportError: No module...` | Missing dependency | Reinstall: `pip install -r requirements.txt` |
| `Database connection refused` | DB down or unreachable | Check DB status: `aws rds describe-db-instances...` |
| `KeyError in config` | Missing environment variable | Add to deployment: `kubectl set env deployment/hope KEY=value` |

---

### API Connection Issues

**Symptoms:**
- `Connection refused` error
- Cannot reach API endpoint
- Service port not listening

**Diagnosis:**
```bash
# Check if service exists
kubectl get svc hope

# Check if service has endpoints
kubectl get endpoints hope

# Check if service is accessible
kubectl port-forward svc/hope 8000:8000
curl http://localhost:8000/health

# Check pod is running
kubectl get pod -l app=hope

# Check if port is correct
kubectl get svc hope -o yaml | grep -i port
```

**Solutions:**

1. **Service not found:**
```bash
# Redeploy
helm upgrade --install hope ./helm -f helm/values-production.yaml
kubectl rollout status deployment/hope
```

2. **Pods not running:**
```bash
# Check why pods aren't starting
kubectl describe pod <pod-name>
kubectl logs <pod-name>

# If image pull fails:
kubectl set image deployment/hope hope=<correct-image>:tag
```

3. **Port mismatch:**
```bash
# Verify service port matches deployment
kubectl get deployment hope -o yaml | grep -A5 "ports:"
kubectl get service hope -o yaml | grep -A5 "ports:"
```

---

### API Timeout Issues

**Symptoms:**
- Requests timeout after X seconds
- API responds slowly under load
- `Connection timed out` after 30s

**Diagnosis:**
```bash
# Check API latency
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  stats = PrometheusMetrics.get_histogram_stats('api_latency_seconds')
  print(f'P95: {stats[\"p95\"]:.2f}s, P99: {stats[\"p99\"]:.2f}s, Max: {stats[\"max\"]:.2f}s')
"

# Check resource usage during requests
kubectl top pod <pod-name>

# Check if database queries are slow
psql -h <db-endpoint> -U admin -c "
  SELECT query, mean_exec_time, calls FROM pg_stat_statements 
  WHERE mean_exec_time > 100 ORDER BY mean_exec_time DESC LIMIT 10;
"
```

**Solutions:**

1. **Increase request timeout:**
```bash
# In client code or Kubernetes service:
kubectl patch svc hope -p '{"spec":{"sessionAffinityConfig":{"clientIP":{"timeoutSeconds":60}}}}'
```

2. **Add more replicas:**
```bash
kubectl scale deployment/hope --replicas=5
```

3. **Optimize slow queries:**
```bash
# Add index to slow table
psql -h <db-endpoint> -U admin -c "CREATE INDEX idx_orders_symbol ON orders(symbol);"

# Or increase database instance size
aws rds modify-db-instance --db-instance-identifier trading-db --db-instance-class db.t3.medium
```

4. **Clear cache if stale:**
```bash
kubectl exec deployment/hope -- redis-cli FLUSHDB
```

---

### API Errors (500)

**Symptoms:**
- HTTP 500 Internal Server Error
- Unhandled exceptions in logs
- Stack traces in response

**Diagnosis:**
```bash
# Get detailed error from logs
kubectl logs deployment/hope --tail=50 | grep -i "error\|exception\|traceback"

# Check if specific endpoint is broken
curl -v http://<api>:8000/endpoint

# Get performance metrics around error time
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  errors = PrometheusMetrics.get_metric_value('api_errors_total')
  print(f'Total API errors: {errors}')
"
```

**Solutions by error type:**

| Error | Fix |
|-------|-----|
| `NullPointerException` | Check if required fields are missing in input |
| `Database integrity constraint` | Check if data violates schema (duplicate key, foreign key) |
| `JSON decode error` | Verify request body is valid JSON |
| `Permission denied` | Check if user has required role/permission |
| `File not found` | Verify file path and permissions |

---

### API Overload (503 Service Unavailable)

**Symptoms:**
- Too many requests being rejected
- Error rate spiking
- Request queue building up

**Diagnosis:**
```bash
# Check queue depth
kubectl exec deployment/hope -- python -c "
  import redis
  r = redis.Redis()
  queue_size = r.llen('request_queue')
  print(f'Queue depth: {queue_size}')
"

# Check error rate
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  errors = PrometheusMetrics.get_metric_value('api_errors_total')
  total = PrometheusMetrics.get_metric_value('api_requests_total')
  print(f'Error rate: {errors/total*100:.1f}%')
"

# Check resource availability
kubectl top nodes
kubectl top pod <pod-name>
```

**Solutions:**

1. **Scale up pods:**
```bash
kubectl scale deployment/hope --replicas=10
```

2. **Enable circuit breaker:**
```bash
kubectl set env deployment/hope CIRCUIT_BREAKER_ENABLED=true
kubectl set env deployment/hope CIRCUIT_BREAKER_THRESHOLD=100
```

3. **Rate limit clients:**
```bash
kubectl set env deployment/hope RATE_LIMIT_ENABLED=true
kubectl set env deployment/hope RATE_LIMIT_PER_MINUTE=1000
```

4. **Add load balancer:**
```bash
# Kubernetes automatically does this, but verify:
kubectl get ingress
```

---

### Database Connection Issues

**Symptoms:**
- `connection refused` or `no route to host`
- Pool exhausted
- Connection timeout

**Diagnosis:**
```bash
# Test connectivity
kubectl exec deployment/hope -- psql -h <db-endpoint> -U admin -c "SELECT NOW();"

# Check connection pool stats
kubectl exec deployment/hope -- python -c "
  from database.models import db
  pool = db.engine.pool
  print(f'Checked out: {pool.checkedout()}')
  print(f'Pool size: {pool.size()}')
"

# Check database status
aws rds describe-db-instances --db-instance-identifier trading-db \
  --query 'DBInstances[0].DBInstanceStatus'
```

**Solutions:**

1. **If database is stopped/unavailable:**
```bash
aws rds start-db-instance --db-instance-identifier trading-db
```

2. **If connection pool exhausted:**
```bash
# Increase pool size
kubectl set env deployment/hope DATABASE_POOL_SIZE=50

# Or limit active connections
kubectl set env deployment/hope DATABASE_POOL_TIMEOUT=30
```

3. **If network unreachable:**
```bash
# Check security group
aws ec2 describe-security-groups --group-ids <sg-id>

# Should allow inbound on port 5432 from EKS nodes
# If missing, add rule:
aws ec2 authorize-security-group-ingress \
  --group-id <sg-id> \
  --protocol tcp \
  --port 5432 \
  --source-group <eks-node-sg>
```

4. **If host unreachable:**
```bash
# Verify RDS endpoint
aws rds describe-db-instances --db-instance-identifier trading-db \
  --query 'DBInstances[0].Endpoint'

# Try DNS lookup
nslookup <db-endpoint>
```

---

### Slow Database Queries

**Symptoms:**
- API latency > 2 seconds
- Database CPU high
- Query logs showing slow queries

**Diagnosis:**
```bash
# Find slow queries
psql -h <db-endpoint> -U admin -c "
  SELECT query, mean_exec_time, calls, rows 
  FROM pg_stat_statements 
  WHERE mean_exec_time > 100 
  ORDER BY mean_exec_time DESC LIMIT 10;
"

# Analyze query plan
psql -h <db-endpoint> -U admin -c "EXPLAIN ANALYZE SELECT ...;"

# Check missing indexes
psql -h <db-endpoint> -U admin -c "
  SELECT schemaname, tablename 
  FROM pg_tables 
  WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
  ORDER BY tablename;
"
```

**Solutions:**

1. **Add index to frequently scanned column:**
```bash
psql -h <db-endpoint> -U admin -c "
  CREATE INDEX idx_orders_created ON orders(created_at);
"
```

2. **Update table statistics:**
```bash
psql -h <db-endpoint> -U admin -c "ANALYZE;"
```

3. **Increase database resources:**
```bash
aws rds modify-db-instance \
  --db-instance-identifier trading-db \
  --db-instance-class db.t3.medium \
  --apply-immediately
```

4. **Review and optimize query:**
```bash
# Example: If query uses SELECT *, change to specific columns
# BEFORE:  SELECT * FROM orders WHERE symbol='BTCUSD'
# AFTER:   SELECT id, symbol, price, quantity FROM orders WHERE symbol='BTCUSD'
```

---

### Order Execution Failures

**Symptoms:**
- Orders not being placed
- Orders stuck in PENDING state
- Order rejection rate high

**Diagnosis:**
```bash
# Check pending orders
psql -h <db-endpoint> -U admin -c "
  SELECT id, symbol, status, reason FROM orders 
  WHERE status = 'PENDING' AND created_at > NOW() - INTERVAL '1 hour'
  LIMIT 10;
"

# Check rejection reasons
psql -h <db-endpoint> -U admin -c "
  SELECT status, COUNT(*) FROM orders 
  WHERE created_at > NOW() - INTERVAL '1 hour'
  GROUP BY status;
"

# Check if exchange is connected
kubectl logs deployment/hope | grep "Exchange connection"
```

**Solutions:**

1. **If exchange disconnected:**
```bash
# Restart ingestion service
kubectl rollout restart deployment/ingestion-service

# Or manually reconnect
kubectl exec deployment/hope -- python -c "
  from exchange.connector import ExchangeConnector
  conn = ExchangeConnector()
  conn.connect()
  print('Connected:', conn.is_connected())
"
```

2. **If orders exceeding risk limits:**
```bash
# Check position size
psql -h <db-endpoint> -U admin -c "
  SELECT symbol, SUM(quantity) as total_position FROM orders 
  WHERE status != 'CANCELLED'
  GROUP BY symbol;
"

# Increase position limits if needed
kubectl set env deployment/hope MAX_POSITION_SIZE=10
```

3. **If order validation failing:**
```bash
# Check if prices are realistic (not NaN, too high/low)
psql -h <db-endpoint> -U admin -c "
  SELECT id, price, quantity FROM orders 
  WHERE status = 'REJECTED' 
  ORDER BY created_at DESC LIMIT 5;
"
```

---

### PnL Calculation Issues

**Symptoms:**
- PnL not updating
- PnL is 0 or negative when should be positive
- PnL jumping unexpectedly

**Diagnosis:**
```bash
# Check if trades are recorded
psql -h <db-endpoint> -U admin -c "
  SELECT COUNT(*), SUM(pnl) FROM trades 
  WHERE created_at > NOW() - INTERVAL '1 hour';
"

# Check portfolio equity
psql -h <db-endpoint> -U admin -c "
  SELECT id, initial_capital, current_equity, pnl 
  FROM portfolios;
"

# Check if prices are updating
psql -h <db-endpoint> -U admin -c "
  SELECT symbol, MAX(price), MAX(timestamp) FROM ticks 
  WHERE timestamp > NOW() - INTERVAL '1 minute'
  GROUP BY symbol;
"
```

**Solutions:**

1. **If no trades recorded:**
```bash
# Check if orders are actually filling
psql -h <db-endpoint> -U admin -c "
  SELECT status, COUNT(*) FROM orders 
  WHERE created_at > NOW() - INTERVAL '1 hour'
  GROUP BY status;
"
# If mostly PENDING, see "Order Execution Failures" section
```

2. **If PnL calculation wrong:**
```bash
# Verify calculation logic
# PnL = (exit_price - entry_price) * quantity
# Check a specific trade:
psql -h <db-endpoint> -U admin -c "
  SELECT id, entry_price, exit_price, quantity, 
         (exit_price - entry_price) * quantity as calculated_pnl,
         pnl as recorded_pnl
  FROM trades ORDER BY created_at DESC LIMIT 1;
"
```

3. **If prices stale:**
```bash
# Check market data freshness
kubectl exec deployment/hope -- python -c "
  from database.models import Tick
  from datetime import datetime, timedelta
  latest = Tick.query.order_by(Tick.timestamp.desc()).first()
  age = datetime.utcnow() - latest.timestamp
  print(f'Latest tick is {age.total_seconds():.0f} seconds old')
  if age > timedelta(seconds=30):
    print('WARNING: Market data is stale!')
"
```

---

### High CPU Usage

**Symptoms:**
- CPU utilization > 80%
- Slow API responses
- Pod getting throttled

**Diagnosis:**
```bash
# Check CPU usage
kubectl top pod <pod-name>

# Find CPU-heavy code
kubectl exec deployment/hope -- python -m cProfile -s cumulative app.py 2>&1 | head -50

# Or use flame graph
kubectl exec deployment/hope -- python -m py_spy record -o /tmp/profile.svg -- python app.py
```

**Solutions:**

1. **Identify CPU bottleneck:**
```bash
# Profile for 60 seconds
kubectl exec deployment/hope -- python -m py_spy dump --pid 1 | head -50
```

2. **Increase CPU allocation:**
```bash
kubectl set resources deployment/hope --limits=cpu=2 --requests=cpu=1
```

3. **Add more replicas:**
```bash
kubectl scale deployment/hope --replicas=5
```

4. **Optimize CPU-heavy operations:**
- Use vectorized operations (NumPy, Pandas)
- Avoid nested loops
- Cache computed values
- Use compiled libraries (Cython) for tight loops

---

### High Memory Usage

**Symptoms:**
- Memory usage > 80% of limit
- Gradual memory growth (memory leak)
- OOMKilled errors

**Diagnosis:**
```bash
# Check memory usage
kubectl top pod <pod-name>

# Find memory leaks
kubectl exec deployment/hope -- python -m memory_profiler myscript.py

# Or use objgraph
kubectl exec deployment/hope -- python -c "
  import objgraph
  objgraph.show_most_common_types(limit=10)
"
```

**Solutions:**

1. **If gradual growth (memory leak):**
```bash
# Profile growth over time
kubectl exec deployment/hope -- python -c "
  import gc
  gc.collect()
  import objgraph
  objgraph.show_most_common_types()
  # Compare with output from 10 minutes later
"
```

2. **If spike at startup (normal):**
```bash
# Wait for stabilization
kubectl logs deployment/hope | grep "Ready"
```

3. **Increase memory limit:**
```bash
kubectl set resources deployment/hope --limits=memory=4Gi --requests=memory=2Gi
```

---

### Missing Market Data

**Symptoms:**
- No ticks received for > 30 seconds
- Tick count not increasing
- Stale prices in database

**Diagnosis:**
```bash
# Check tick queue
kubectl exec deployment/hope -- redis-cli LLEN tick_queue

# Check if ingestion service is running
kubectl get pod -l app=ingestion-service

# Check ingestion logs
kubectl logs deployment/ingestion-service | tail -50

# Check exchange connection
kubectl logs deployment/ingestion-service | grep -i "connection\|exchange"
```

**Solutions:**

1. **If ingestion service crashed:**
```bash
kubectl rollout restart deployment/ingestion-service
kubectl rollout status deployment/ingestion-service
```

2. **If exchange disconnected:**
```bash
# Restart ingestion
kubectl rollout restart deployment/ingestion-service

# Or reconnect manually
kubectl exec deployment/ingestion-service -- python -c "
  from exchange.connector import ExchangeConnector
  conn = ExchangeConnector()
  conn.connect()
"
```

3. **If queue backed up:**
```bash
# Check queue size
kubectl exec deployment/hope -- redis-cli LLEN tick_queue

# Increase workers
kubectl scale deployment/ingestion-service --replicas=5

# Or clear queue if needed (WARNING: loses ticks)
kubectl exec deployment/hope -- redis-cli DEL tick_queue
```

---

**Last Updated:** 2026-11-25
**Owner:** Infrastructure Team
