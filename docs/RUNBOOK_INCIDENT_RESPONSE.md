# Incident Response Playbooks

## Overview

This document provides step-by-step incident response procedures for common scenarios in the HOPE trading system.

---

## Incident Classification

### Severity Levels

**SEVERITY 1 (Critical)**
- Trading system completely down (0% operational)
- Significant data loss or corruption
- Security breach detected
- More than 50% of users unable to trade
- PnL calculations incorrect by > 10%
- Market data feed completely offline

**ACTION:** Immediate escalation, page on-call

**SEVERITY 2 (High)**
- Partial trading outage (1-30 minutes)
- 10-50% of users affected
- Performance degradation > 50% from baseline
- API error rate > 10%
- PnL calculations delayed by > 5 minutes

**ACTION:** Response within 15 minutes

**SEVERITY 3 (Medium)**
- API latency increased but service operational
- Single user affected
- Performance degradation 20-50%
- API error rate 2-10%
- Non-critical feature unavailable

**ACTION:** Response within 1 hour

**SEVERITY 4 (Low)**
- Minor bug in non-critical feature
- Performance issue < 20%
- Documentation issue
- Single component slightly degraded

**ACTION:** Schedule in sprint, no immediate response needed

---

## Incident Response Workflow

```
Detection (Monitoring/Alert)
    ↓
Acknowledge (< 2 min)
    ↓
Assess Severity (2-5 min)
    ↓
Notify Stakeholders (< 5 min)
    ↓
Investigate Root Cause (10-30 min)
    ↓
Mitigate/Resolve (5-60 min depending on severity)
    ↓
Verify Resolution (5 min)
    ↓
Communicate Status (ongoing)
    ↓
Close Incident (< 1 hour after resolution)
    ↓
Post-Incident Review (24-48 hours)
```

---

## Critical Incident Playbooks

### PLAYBOOK 1: Trading System Down (Severity 1)

**Symptoms:**
- API not responding (500 errors, timeouts)
- Orders cannot be placed
- Cannot retrieve account balance
- System completely non-operational

**Timeline:**
- T+0: Detection (automated alert or user report)
- T+2: Acknowledge incident, page on-call
- T+5: Determine severity and assign incident lead
- T+15: Identify root cause
- T+30: Implement fix or workaround
- T+45: Verify system operational
- T+60: Close incident

---

**Step 1: Acknowledge (T+0 to T+2)**

```
[ ] 1. Acknowledge alert in PagerDuty
    Command: pagerduty acknowledge <incident-id>

[ ] 2. Page on-call engineer
    - Engineering Lead
    - Database DBA
    - Infrastructure Lead
    
[ ] 3. Create incident ticket in Jira
    Title: "INCIDENT: Trading System Down - <timestamp>"
    Priority: Highest
    Assign to: On-call lead

[ ] 4. Post in #incidents Slack channel
    @channel 🚨 INCIDENT: Trading System Down
    - Start time: [timestamp]
    - Severity: CRITICAL (Sev-1)
    - Symptoms: API not responding, orders blocked
    - Incident lead: @name
    - Status page: [link]

[ ] 5. Notify stakeholders
    - Email ops-on-call@company.com
    - SMS alert if available
```

---

**Step 2: Assess (T+2 to T+5)**

```
[ ] 1. Determine what's down
    
    # Check API status
    curl -s http://<api>:8000/health
    # Expected: 200 OK with version
    # Actual: Connection refused OR 500 Internal Error
    
    # Check if pods are running
    kubectl get pods -l app=hope
    # Count running pods vs expected replicas
    
    # Check if service has endpoints
    kubectl get endpoints hope
    # Should show IP:port list; if empty, pods not running

[ ] 2. Quick diagnostics
    
    # Check if database is accessible
    kubectl exec deployment/hope -- psql -h $DB_ENDPOINT -c "SELECT NOW();"
    
    # Check if cache is accessible
    kubectl exec deployment/hope -- redis-cli -h $CACHE_ENDPOINT PING
    
    # Check cluster health
    kubectl cluster-info
    kubectl get nodes
    
    # Check recent errors
    kubectl logs deployment/hope --tail=100 | grep -i "error"

[ ] 3. Determine root cause category
    
    If pods not running/restarting:
        → Go to SYMPTOM: Pod Crashes (Tier 1)
        
    If pods running but API not responding:
        → Go to SYMPTOM: API Errors (Tier 2)
        
    If database connection failing:
        → Go to SYMPTOM: Database Connection Lost (Tier 3)
        
    If multiple systems failing:
        → Likely Kubernetes/Network issue (Tier 4)
```

---

**Step 3: Mitigate (T+15 to T+30)**

Depending on root cause:

**Tier 1: Pod Crashes**
```bash
# Check pod status and logs
kubectl describe pod <pod-name>
kubectl logs <pod-name> --previous

# If OOMKilled:
kubectl set resources deployment/hope --limits=memory=4Gi

# If CrashLoopBackOff with app error:
# Option A: Rollback deployment
kubectl rollout history deployment/hope
kubectl rollout undo deployment/hope

# Option B: Check if configuration is wrong
kubectl get configmap hope-config
kubectl describe configmap hope-config

# If that's the issue:
kubectl edit configmap hope-config  # Fix
kubectl rollout restart deployment/hope

# If image is bad:
# Check tag in deployment
kubectl get deployment hope -o yaml | grep image:
# Redeploy with working image
helm upgrade hope ./helm -f values.yaml --set image.tag=<known-good-tag>
```

**Tier 2: API Errors**
```bash
# Check if request queue is backed up
kubectl exec deployment/hope -- python -c "
  import redis
  r = redis.Redis()
  queue_size = r.llen('request_queue')
  print(f'Queue depth: {queue_size}')
"

# If queue depth > 1000:
# 1. Scale up pods
kubectl scale deployment/hope --replicas=10

# 2. Check if any operations are stuck
kubectl exec deployment/hope -- python -c "
  from database.models import db
  pool = db.engine.pool
  print(f'Checked out: {pool.checkedout()}/{pool.size()}')
"

# If connections exhausted:
# Increase pool size or restart app to clear leaked connections
kubectl rollout restart deployment/hope

# Check error rate
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  errors = PrometheusMetrics.get_metric_value('api_errors_total', {})
  total = PrometheusMetrics.get_metric_value('api_requests_total', {})
  print(f'Error rate: {errors/total*100:.1f}%')
"

# If error rate > 10%, check application logs
kubectl logs deployment/hope --tail=200 | grep -A5 "ERROR\|EXCEPTION"
```

**Tier 3: Database Connection Lost**
```bash
# Check RDS status
aws rds describe-db-instances --db-instance-identifier hope-prod \
  --query 'DBInstances[0].DBInstanceStatus'

# If status is not "available":
# Option A: Wait for automatic recovery
watch "aws rds describe-db-instances --db-instance-identifier hope-prod \
  --query 'DBInstances[0].DBInstanceStatus'"

# Option B: Restart database (causes brief downtime)
aws rds reboot-db-instance --db-instance-identifier hope-prod

# Verify application reconnects
kubectl logs deployment/hope | grep -i "connection"

# If still not connecting, check security group
aws ec2 describe-security-groups --group-ids <sg-id>
# Should allow inbound port 5432 from EKS nodes
```

**Tier 4: Kubernetes/Network Issue**
```bash
# Check cluster status
kubectl cluster-info
# Should show master (running) and all services responding

# If not responding, try reconnecting
aws eks update-kubeconfig --name hope-prod --region us-east-1
kubectl cluster-info  # Retry

# Check node status
kubectl get nodes
# All should show Ready

# If nodes NotReady:
# Option A: Wait for recovery (30-60 seconds)
# Option B: Restart node
aws ec2 reboot-instances --instance-ids <instance-id>

# If cluster completely unavailable:
# → Activate disaster recovery procedures (see DR doc)
```

---

**Step 4: Verify Resolution (T+45)**

```bash
[ ] 1. Verify API is responding
    curl -s http://<load-balancer>/health | jq .
    # Should return 200 OK with healthy status

[ ] 2. Verify pods are healthy
    kubectl get pods -l app=hope
    # All pods should show "Running" with 1/1 ready

[ ] 3. Verify database connection
    kubectl exec deployment/hope -- psql -h $DB_ENDPOINT -c "SELECT COUNT(*) FROM portfolios;"
    # Should return a number

[ ] 4. Verify trading operations
    # Place test order
    curl -X POST http://<api>/api/orders \
      -H "Content-Type: application/json" \
      -d '{"symbol":"BTCUSD","side":"BUY","quantity":0.01,"price":50000}'
    # Should return 200 OK with order ID

[ ] 5. Verify market data
    # Check latest tick
    kubectl exec deployment/hope -- psql -h $DB_ENDPOINT -c "
      SELECT symbol, price, timestamp FROM ticks 
      WHERE timestamp > NOW() - INTERVAL '1 minute'
      LIMIT 1;"
    # Should return recent data

[ ] 6. Check error metrics
    # Error rate should drop to baseline < 1%
    kubectl exec deployment/hope -- python -c "
      from monitoring.metrics import PrometheusMetrics
      errors = PrometheusMetrics.get_metric_value('api_errors_total', {})
      total = PrometheusMetrics.get_metric_value('api_requests_total', {})
      print(f'Error rate: {errors/total*100:.2f}%')
    "
```

---

**Step 5: Communicate Status (T+0 to T+60)**

```
T+2 (Initial): 🚨 INCIDENT STARTED
Trading system is down. All orders blocked.
Investigating root cause.
ETA for resolution: 30 minutes

T+15 (Update): 🔍 ROOT CAUSE IDENTIFIED
Database connection pool exhausted. Likely memory leak in app.
Mitigation: Restarting application pods to clear connections.

T+30 (Update): ✅ MITIGATION IN PROGRESS
Restarted application. Monitoring for stability.
Estimated resolution: 15 minutes

T+45 (Update): ✅ RESOLVED
System is now operational. All pods healthy, trading resumed.
Running post-incident diagnostics.

T+60 (Closure): 🎯 INCIDENT CLOSED
Root cause: Connection pool leak in order processing function.
Duration: 1 hour
Impact: 500 missed trades
Next: Post-incident review scheduled for tomorrow 10am
```

---

**Step 6: Post-Incident Review (T+24 hours)**

```
Incident Summary Report

Timeline:
- T+0:00 - Alert: API error rate spike detected
- T+0:02 - Incident acknowledged, on-call paged
- T+0:15 - Root cause identified: memory leak in connection pool
- T+0:30 - Pods restarted, connections cleared
- T+0:45 - System operational, error rate back to normal
- T+1:00 - Incident closed

Root Cause:
The order processing function was not properly closing database connections
in exception handlers. Under high order volume (500+ orders/min), the pool
exhausted after ~10 minutes, causing all subsequent orders to fail.

Impact:
- Duration: 45 minutes
- Orders blocked: ~375 orders
- Revenue impact: ~$1,200 (estimated)
- User impact: 25% of trading operations

Lessons Learned:
1. Connection pool monitoring alert missing (should alert at 80% usage)
2. Exception handling needs review for resource cleanup
3. Load testing should include sustained high-volume scenarios
4. Deployment procedure should validate connection pool behavior

Action Items:
- [P1] Add connection pool usage alerting
  Assigned: @infrateam | Due: 2026-12-02 | Status: Backlog
  
- [P1] Code review: connection handling in order module
  Assigned: @appteam | Due: 2026-11-29 | Status: In Progress
  
- [P2] Add load test for sustained 1000 orders/min
  Assigned: @qateam | Due: 2026-12-09 | Status: Backlog
  
- [P3] Document connection pool tuning parameters
  Assigned: @infrateam | Due: 2026-12-16 | Status: Backlog
```

---

### PLAYBOOK 2: High API Latency (Severity 2)

**Symptoms:**
- API responses taking > 2 seconds
- P95 latency > 2000ms
- Request timeout errors
- Order processing delayed

**Expected duration:** 15-30 minutes

---

**Diagnosis (5 minutes):**

```bash
# Get current latency metrics
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  stats = PrometheusMetrics.get_histogram_stats('api_latency_seconds')
  print(f'P50: {stats[\"p50\"]:.3f}s')
  print(f'P95: {stats[\"p95\"]:.3f}s')
  print(f'P99: {stats[\"p99\"]:.3f}s')
  print(f'Max: {stats[\"max\"]:.3f}s')
"

# Check resource utilization
kubectl top pods -l app=hope
kubectl top nodes

# Check database query time
psql -h $DB_ENDPOINT -U admin -c "
  SELECT query, mean_exec_time, calls 
  FROM pg_stat_statements 
  WHERE mean_exec_time > 100 
  ORDER BY mean_exec_time DESC LIMIT 5;
"
```

---

**Mitigation (10-15 minutes):**

```bash
# Option 1: Scale up pods
kubectl scale deployment/hope --replicas=5

# Option 2: Add database index (if query slow)
psql -h $DB_ENDPOINT -U admin -c "
  CREATE INDEX idx_orders_created_fast ON orders(created_at) 
  WHERE status NOT IN ('CANCELLED', 'REJECTED');
"

# Option 3: Clear cache if stale
kubectl exec deployment/hope -- redis-cli FLUSHDB

# Option 4: Increase timeout values
kubectl set env deployment/hope \
  DATABASE_CONNECT_TIMEOUT=10 \
  DATABASE_QUERY_TIMEOUT=30

# Monitor improvement
watch "kubectl exec deployment/hope -- python -c \"
  from monitoring.metrics import PrometheusMetrics
  stats = PrometheusMetrics.get_histogram_stats('api_latency_seconds')
  print(f'P95: {stats[\\\"p95\\\"]:.3f}s')
\""
```

---

### PLAYBOOK 3: Database Replication Lag (Severity 2)

**Symptoms:**
- Read replicas showing stale data
- Replication lag > 5 seconds
- Orders showing old status

**Expected duration:** 10-20 minutes

---

**Diagnosis (3 minutes):**

```bash
# Check replication lag
aws rds describe-replication-groups --replication-group-id hope-cache \
  --query 'ReplicationGroups[0].MemberClusters[*].[ReplicationLagInMilliseconds]'

# Or for RDS read replicas
psql -h <read-replica> -U admin -c "
  SELECT slot_name, restart_lsn, confirmed_flush_lsn 
  FROM pg_replication_slots;
"
```

---

**Mitigation (5-10 minutes):**

```bash
# Option 1: Wait for automatic catch-up (usually < 30 seconds)

# Option 2: Restart replica if lag persists
aws rds reboot-db-instance \
  --db-instance-identifier hope-prod-read-1

# Option 3: Temporarily route all traffic to primary
kubectl set env deployment/hope \
  DATABASE_READ_REPLICA_ENABLED=false

# Option 4: Check for long-running transactions blocking replication
psql -h $DB_ENDPOINT -U admin -c "
  SELECT pid, duration, query 
  FROM pg_stat_statements 
  WHERE duration > 300000;
"
# If found, cancel long transaction:
# SELECT pg_terminate_backend(pid) FROM ...
```

---

## Incident Communication Templates

### Initial Notification (5 minutes)

```
SUBJECT: 🚨 INCIDENT: [System Name] - Severity [1-4]

[SYSTEM] is experiencing [brief description of issue].

Severity: [1-4] ([description])
Start Time: [timestamp UTC]
Estimated Impact: [users/trades affected]
Estimated Resolution: [time estimate]

Current Status: Investigating
Incident Lead: [name]
Next Update: In 15 minutes or when status changes

Tracking: [PagerDuty URL] [Jira URL]
```

### Status Update (every 15 minutes)

```
SUBJECT: 🔄 UPDATE: [System Name] - [Current Time]

Current Status: [Investigating/Mitigating/Monitoring/Resolved]

Timeline:
- T+5m - Root cause identified: [description]
- T+10m - Mitigation started: [action]
- T+15m - Current: [status]

Next Steps:
[Bullet list of planned actions]

ETA: [Updated estimate]
```

### Resolution Notification (when fixed)

```
SUBJECT: ✅ RESOLVED: [System Name]

[System] is now operational and all trading operations have resumed.

Impact Summary:
- Duration: [X minutes]
- Affected Users: [Y]
- Missed Trades: [Z]

Root Cause: [Brief description]

Detailed post-incident review to follow in 24 hours.

Thank you for your patience.
```

---

## Post-Incident Review Checklist

```
[ ] Timeline documented with actual timestamps
[ ] Root cause identified and documented
[ ] Business impact quantified (users, trades, revenue)
[ ] Technical impact documented (downtime duration, error rate)
[ ] 3-5 action items created to prevent recurrence
[ ] Action items prioritized (P1, P2, P3)
[ ] Owners assigned to each action item
[ ] Due dates set (within 2 weeks for P1, 1 month for P2)
[ ] Review meeting scheduled with key stakeholders
[ ] Lessons learned documented
[ ] Team members trained on new procedures (if applicable)
[ ] Public post-mortem created (if appropriate)
[ ] Monitoring/alerting improved to catch earlier next time
```

---

**Last Updated:** 2026-11-25
**Owner:** Operations & Incident Response Team
