# Operational Runbooks

## Table of Contents
1. [Deployment](#deployment)
2. [Day 2 Operations](#day-2-operations)
3. [Scaling](#scaling)
4. [Troubleshooting](#troubleshooting)
5. [Disaster Recovery](#disaster-recovery)
6. [Incident Response](#incident-response)
7. [Monitoring Setup](#monitoring-setup)

---

## Deployment

### Initial Infrastructure Setup

**Objective:** Set up AWS infrastructure for trading platform

**Prerequisites:**
- AWS account with appropriate permissions
- Terraform installed (v1.5+)
- kubectl installed
- Helm 3+ installed

**Steps:**

1. Initialize Terraform
```bash
cd terraform
terraform init
terraform workspace new production
terraform workspace select production
```

2. Review infrastructure plan
```bash
terraform plan -var-file=environments/production.tfvars
```

3. Apply infrastructure
```bash
terraform apply -var-file=environments/production.tfvars -auto-approve
```

4. Configure kubectl
```bash
aws eks update-kubeconfig --name trading-cluster --region us-east-1
kubectl get nodes  # Verify cluster is ready
```

5. Deploy Helm charts
```bash
helm repo add trading-charts ./helm
helm install hope trading-charts/hope -f helm/values-production.yaml
kubectl rollout status deployment/hope
```

**Verification:**
- EKS cluster healthy: `kubectl cluster-info`
- Nodes ready: `kubectl get nodes` (should show all Ready)
- Pods running: `kubectl get pods -n default`
- Database accessible: `psql -h <db-endpoint> -U admin`
- Redis accessible: `redis-cli -h <cache-endpoint>`

**Rollback if needed:**
```bash
terraform destroy -var-file=environments/production.tfvars -auto-approve
```

---

### Application Deployment

**Objective:** Deploy trading application to Kubernetes cluster

**Prerequisites:**
- Docker image built and pushed to registry
- Kubernetes cluster running
- Helm configured

**Steps:**

1. Build and push Docker image
```bash
docker build -t hope:latest .
docker tag hope:latest <registry>/hope:latest
docker push <registry>/hope:latest
```

2. Deploy with Helm
```bash
helm upgrade --install hope ./helm \
  --values helm/values-production.yaml \
  --set image.tag=latest \
  --namespace default
```

3. Monitor rollout
```bash
kubectl rollout status deployment/hope -w
kubectl logs -f deployment/hope
```

4. Verify endpoints
```bash
kubectl get endpoints
kubectl get services
```

**Health checks:**
```bash
kubectl port-forward svc/hope 8000:8000
curl http://localhost:8000/health
```

**Troubleshooting deployment:**
- Check pod status: `kubectl describe pod <pod-name>`
- Check events: `kubectl get events --sort-by='.lastTimestamp'`
- Check logs: `kubectl logs <pod-name> --tail=100`

---

## Day 2 Operations

### Application Startup

**When:** Every day or after crash

**Steps:**

1. Verify cluster status
```bash
kubectl cluster-info
kubectl get nodes
```

2. Start application
```bash
kubectl rollout restart deployment/hope
kubectl rollout status deployment/hope
```

3. Verify services
```bash
# Check API health
curl -s http://<app-ip>:8000/health | jq .

# Check database connection
psql -h <db-endpoint> -U admin -c "SELECT NOW();"

# Check Redis connection
redis-cli -h <cache-endpoint> PING
```

4. Verify market data flow
```bash
# Check if ticks are flowing (from logs)
kubectl logs -f deployment/hope | grep "Received tick"

# Check database tick count
psql -h <db-endpoint> -U admin -c "SELECT COUNT(*) FROM ticks WHERE created_at > NOW() - INTERVAL '5 minutes';"
```

5. Verify trading system
```bash
# Check if orders are being processed
psql -h <db-endpoint> -U admin -c "SELECT COUNT(*) FROM orders WHERE created_at > NOW() - INTERVAL '5 minutes';"

# Check PnL
kubectl exec deployment/hope -- python -c "from api.models import Portfolio; p = Portfolio.query.first(); print(f'PnL: {p.pnl}')"
```

### Database Backup

**When:** Daily (automated) + Before major changes (manual)

**Daily automated backup:**
```bash
# Already configured in Terraform (automated RDS backups)
# Verify last backup:
aws rds describe-db-instances \
  --db-instance-identifier trading-db \
  --query 'DBInstances[0].LatestRestorableTime'
```

**Manual backup:**
```bash
aws rds create-db-snapshot \
  --db-instance-identifier trading-db \
  --db-snapshot-identifier trading-db-$(date +%Y%m%d-%H%M%S)

# Monitor progress:
aws rds describe-db-snapshots --query 'DBSnapshots[0].[DBSnapshotIdentifier, PercentProgress]'
```

**Backup verification:**
```bash
# List recent snapshots:
aws rds describe-db-snapshots --max-records 10 --query 'DBSnapshots[*].[DBSnapshotIdentifier, CreateTime]'
```

### Log Rotation

**When:** Automatic, configured in ELK stack

**Manual log cleanup (if needed):**

```bash
# Delete logs older than 30 days from Elasticsearch
curl -X DELETE "localhost:9200/logs-*-$(date -d '30 days ago' +%Y.%m.%d)"

# Check disk usage:
df -h /var/lib/docker/volumes/*/_data

# If over 80% capacity, increase volume:
aws ec2 modify-volume --volume-id <volume-id> --size <new-size>
```

### Performance Tuning

**Check current performance metrics:**

```bash
# CPU and memory usage
kubectl top nodes
kubectl top pods

# API latency
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  m = PrometheusMetrics('hope')
  stats = m.get_histogram_stats('api_latency_seconds')
  print(f\"P95 latency: {stats['p95']:.3f}s\")
"
```

**Common tuning parameters:**

1. **Increase pod resources:**
```bash
kubectl set resources deployment/hope \
  --limits=cpu=2,memory=2Gi \
  --requests=cpu=1,memory=1Gi
```

2. **Increase replicas for load:**
```bash
kubectl scale deployment/hope --replicas=5
```

3. **Adjust database parameters:**
```bash
aws rds modify-db-parameter-group \
  --db-parameter-group-name trading-params \
  --parameters "ParameterName=max_connections,ParameterValue=200,ApplyMethod=immediate"
```

---

## Scaling

### Horizontal Pod Autoscaling (HPA)

**Configure HPA:**

```bash
kubectl autoscale deployment hope \
  --min=2 \
  --max=10 \
  --cpu-percent=70

# Or via manifest:
kubectl apply -f - <<EOF
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: hope-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: hope
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
EOF
```

**Monitor HPA status:**
```bash
kubectl get hpa hope -w
kubectl describe hpa hope
```

### Database Scaling

**Add read replicas for read-heavy workloads:**

```bash
aws rds create-db-instance-read-replica \
  --db-instance-identifier trading-db-read-1 \
  --source-db-instance-identifier trading-db

# Wait for replica to be ready
aws rds describe-db-instances \
  --db-instance-identifier trading-db-read-1 \
  --query 'DBInstances[0].DBInstanceStatus'
```

**Upgrade database instance class:**

```bash
# During maintenance window (causes brief downtime)
aws rds modify-db-instance \
  --db-instance-identifier trading-db \
  --db-instance-class db.t3.medium \
  --apply-immediately

# Monitor progress:
watch "aws rds describe-db-instances --db-instance-identifier trading-db --query 'DBInstances[0].[DBInstanceStatus, DBInstanceClass]'"
```

### Cache Scaling

**Increase Redis cluster size:**

```bash
# Modify cluster
aws elasticache modify-replication-group \
  --replication-group-id trading-cache \
  --apply-immediately

# Or scale horizontally with cluster mode
aws elasticache modify-replication-group \
  --replication-group-id trading-cache \
  --num-cache-clusters 3 \
  --apply-immediately
```

---

## Troubleshooting

### Pod Crashes

**Symptoms:** Pod repeatedly crashing/restarting

**Diagnosis:**
```bash
# Check pod status
kubectl describe pod <pod-name>

# Check restart count
kubectl get pod <pod-name> --template='{{index .status.containerStatuses 0 "restartCount"}}'

# Check logs
kubectl logs <pod-name> --tail=50
kubectl logs <pod-name> --previous  # From last run before crash
```

**Common causes & fixes:**

| Symptom | Cause | Fix |
|---------|-------|-----|
| OOMKilled | Out of memory | Increase memory limit: `kubectl set resources...` |
| CrashLoopBackOff | App error | Check logs, fix code, redeploy |
| ImagePullBackOff | Image not found | Verify image exists: `docker images \| grep hope` |
| Pending | No resources | Add nodes: `kubectl scale nodegroup...` |

---

### Database Connection Issues

**Symptoms:** Database connection timeouts or refused connections

**Diagnosis:**
```bash
# Test connectivity
kubectl exec deployment/hope -- psql -h <db-endpoint> -U admin -c "SELECT NOW();"

# Check connection pool
kubectl exec deployment/hope -- python -c "
  from database.models import db
  print(f'Active connections: {db.engine.pool.checkedout()}')
"
```

**Solutions:**

1. **If database is down:**
```bash
# Check RDS status
aws rds describe-db-instances --db-instance-identifier trading-db --query 'DBInstances[0].DBInstanceStatus'

# Restart if stopped
aws rds start-db-instance --db-instance-identifier trading-db
```

2. **If connection pool exhausted:**
```bash
# Increase connection pool size in deployment
kubectl set env deployment/hope DATABASE_POOL_SIZE=50

# Or increase RDS max_connections parameter
aws rds modify-db-parameter-group ...
```

3. **If network issue:**
```bash
# Check security group
aws ec2 describe-security-groups --group-ids <sg-id>

# Verify port 5432 is open from EKS pods
kubectl run -it --rm debug --image=alpine sh
# From container:
nc -zv <db-endpoint> 5432
```

---

### High API Latency

**Symptoms:** API requests taking > 2 seconds

**Investigation:**
```bash
# Get latency percentiles
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  stats = PrometheusMetrics.get_histogram_stats('api_latency_seconds')
  print(f\"P50: {stats['p50']:.3f}s, P95: {stats['p95']:.3f}s, P99: {stats['p99']:.3f}s\")
"

# Check resource utilization
kubectl top pod <pod-name>

# Check database query time
psql -h <db-endpoint> -U admin -c "
  SELECT query, mean_exec_time, calls FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 5;
"
```

**Solutions:**

1. **If CPU is high:** Add more replicas or increase CPU limit
2. **If memory is high:** Profile for memory leaks: `kubectl exec deployment/hope -- python -m memory_profiler script.py`
3. **If database is slow:** Add indexes or increase database instance size
4. **If network is slow:** Check network metrics: `kubectl exec <pod> -- nstat | grep TCP`

---

### Market Data Delays

**Symptoms:** Ticks delayed by > 10 seconds, missing ticks

**Diagnosis:**
```bash
# Check tick lag
kubectl exec deployment/hope -- python -c "
  from database.models import Tick
  from datetime import datetime, timedelta
  latest = Tick.query.order_by(Tick.timestamp.desc()).first()
  lag = datetime.utcnow() - latest.timestamp
  print(f'Tick lag: {lag.total_seconds():.1f} seconds')
"

# Check feed status
kubectl logs deployment/hope | grep "Exchange connection"

# Check queue depth
kubectl exec deployment/hope -- redis-cli LLEN tick_queue
```

**Solutions:**

1. **If feed is disconnected:** Restart ingestion service
```bash
kubectl rollout restart deployment/ingestion-service
```

2. **If queue is backed up:**
```bash
# Increase workers
kubectl scale deployment/ingestion-service --replicas=5

# Clear queue if needed (WARNING: loses data)
kubectl exec deployment/hope -- redis-cli DEL tick_queue
```

---

## Disaster Recovery

### Database Restore from Backup

**Scenario:** Database corrupted or accidentally deleted

**Restore from automated backup:**

```bash
# List available backups
aws rds describe-db-snapshots \
  --db-instance-identifier trading-db \
  --query 'DBSnapshots[*].[DBSnapshotIdentifier, CreateTime]'

# Create new DB from snapshot
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier trading-db-restored \
  --db-snapshot-identifier trading-db-20231125-120000 \
  --db-instance-class db.t3.small

# Wait for restoration (usually 5-10 minutes)
# Then update application connection string
kubectl set env deployment/hope DATABASE_HOST=trading-db-restored.xxx.rds.amazonaws.com

# After verification, delete old instance and rename
aws rds delete-db-instance --db-instance-identifier trading-db --skip-final-snapshot
aws rds modify-db-instance --db-instance-identifier trading-db-restored --new-db-instance-identifier trading-db
```

**Expected time: 15-20 minutes (including app reconnection)**

---

### Cluster Recovery from Total Failure

**Scenario:** EKS cluster completely failed

**Recovery steps:**

1. Create new cluster
```bash
terraform apply -var-file=environments/production.tfvars
```

2. Restore database from backup (see above)

3. Deploy application
```bash
helm install hope ./helm -f helm/values-production.yaml
```

4. Restore cached data (if applicable)
```bash
# Warm up cache from database
kubectl exec deployment/hope -- python scripts/warm_cache.py
```

5. Verify system is operational
```bash
# Run smoke tests
pytest python/tests/test_integration.py -k "smoke"

# Check PnL and portfolios are correct
psql -h <db-endpoint> -U admin -c "SELECT * FROM portfolios;"
```

**Expected time: 30-45 minutes**

---

## Incident Response

### Incident Classification

```
SEVERITY 1 (Critical):
- Trading system completely down
- Significant data loss
- Security breach detected
- More than 50% of users affected
ACTION: Immediate escalation

SEVERITY 2 (High):
- Partial trading outage (< 30 minutes)
- Some users unable to trade
- Performance degradation (> 50% slower than baseline)
ACTION: Response within 15 minutes

SEVERITY 3 (Medium):
- API latency increased
- Some features not working
- One user affected
ACTION: Response within 1 hour

SEVERITY 4 (Low):
- Non-critical bug
- Documentation issue
- Minor performance issue
ACTION: Schedule fix in sprint
```

### Escalation Procedure

**Step 1: Acknowledge (< 2 min)**
- Create incident ticket in Jira
- Post in #incidents Slack channel
- Notify team lead

**Step 2: Assess (2-10 min)**
- Determine severity
- Gather initial metrics/logs
- Identify if it's infrastructure or application issue

**Step 3: Mitigate (10-30 min)**
- If traffic issue: Enable circuit breaker / rate limiting
- If database issue: Failover to replica
- If system hung: Restart affected pods
- If corrupted data: Restore from backup

**Step 4: Root Cause Analysis (30 min - 2 hours)**
- Review logs and metrics around time of incident
- Identify what failed and why
- Document timeline

**Step 5: Prevention (Follow-up)**
- Create JIRA issue to prevent recurrence
- Implement monitoring/alerts if missing
- Post-incident review with team

### Communication Template

**Slack notification:**
```
🚨 INCIDENT: Trading System Degradation
Severity: 2 (High)
Status: Investigating
Description: API latency increased from 100ms to 2000ms
Affected: 25% of trading operations
ETA for resolution: 30 minutes
Updated: [timestamp]
```

---

## Monitoring Setup

### Verify Prometheus is Scraping

```bash
# Port-forward to Prometheus
kubectl port-forward svc/prometheus 9090:9090

# Check targets at http://localhost:9090/targets
# Should show:
# - kubernetes-pods (target for all pod metrics)
# - prometheus-service-monitor (Prometheus self-metrics)

# Query a metric:
# - go_goroutines (should return values)
# - hope_pnl_total (custom trading metric)
```

### Verify Grafana Dashboards

```bash
# Access Grafana
kubectl port-forward svc/grafana 3000:3000
# http://localhost:3000 (admin/admin by default)

# Check dashboards are loading:
# - Trading Performance (shows PnL, Sharpe, drawdown)
# - System Health (shows CPU, memory, disk)
# - API Metrics (shows latency, error rate)

# If dashboards missing, re-import from prometheus
```

### Verify Alerting

```bash
# Check AlertManager
kubectl port-forward svc/alertmanager 9093:9093
# http://localhost:9093

# Test alert firing:
kubectl exec deployment/hope -- python -c "
  from monitoring.alerting import AlertManager
  manager = AlertManager()
  manager.register_condition(...)
  event = manager.check_condition(..., 999)  # Trigger test alert
  print('Alert fired successfully')
"

# Check Slack/PagerDuty received notification
```

### Verify Logging Pipeline

```bash
# Check Elasticsearch has logs
curl -X GET "localhost:9200/_stats/indices?pretty" | grep logs

# Check Kibana can access logs
# http://localhost:5601
# Create index pattern: logs-*
# Should see recent log entries

# Verify log structure
curl -X GET "localhost:9200/logs-*/_search?size=1&pretty" | jq '.hits.hits[0]._source'
# Should have: timestamp, level, logger, message, trace_id, etc.
```

---

## Maintenance Windows

**Scheduled maintenance:** Every 2nd Tuesday, 02:00-04:00 UTC

**During maintenance window:**
- Database parameter updates applied
- Minor Kubernetes version updates
- Security patches
- Log rotation

**Notification:**
- Posted in #operations Slack channel 2 weeks in advance
- Email to users 1 week before
- Brief: trading system may be unavailable for up to 2 hours

---

**Last Updated:** 2026-11-25
**Owner:** Infrastructure Team
**Next Review:** 2026-12-25
