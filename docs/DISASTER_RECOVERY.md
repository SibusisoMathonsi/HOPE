# Disaster Recovery Plan

## Overview

This document outlines RTO (Recovery Time Objective) and RPO (Recovery Point Objective) targets, backup strategies, and recovery procedures for the HOPE trading system.

---

## RTO and RPO Targets

| Component | RTO | RPO | Strategy |
|-----------|-----|-----|----------|
| **Application** | 15 minutes | 1 minute | Automated pod restart, blue-green deployment |
| **Database** | 30 minutes | 5 minutes | Multi-AZ RDS with automated backups |
| **Cache** | 5 minutes | 0 minutes | Redis cluster mode, in-memory persistence |
| **Market Data** | 10 minutes | 30 seconds | Tick replay from S3, Redis queue |
| **Configuration** | 5 minutes | 1 minute | ConfigMaps in etcd, backed up to S3 |
| **Full System** | 1 hour | 5 minutes | Cross-region failover |

---

## Backup Strategy

### Database Backups

**Automated RDS Backups:**
```bash
# Configured via Terraform
aws rds describe-db-instances \
  --db-instance-identifier hope-prod \
  --query 'DBInstances[0].[BackupRetentionPeriod, PreferredBackupWindow, PreferredMaintenanceWindow]'

# Expected output:
# [30, "03:00-04:00", "sun:04:00-sun:05:00"]
# Keeps 30 days of backups, runs at 3 AM UTC
```

**Manual Snapshots (before major changes):**
```bash
# Create snapshot
aws rds create-db-snapshot \
  --db-instance-identifier hope-prod \
  --db-snapshot-identifier hope-prod-backup-$(date +%Y%m%d-%H%M%S)

# Monitor progress
watch "aws rds describe-db-snapshots \
  --db-snapshot-identifier hope-prod-backup-20231125-120000 \
  --query 'DBSnapshots[0].[Status, PercentProgress, ActualUsedAllocatedStorage]'"

# Once complete, copy to another region for disaster recovery
aws rds copy-db-snapshot \
  --source-db-snapshot-identifier arn:aws:rds:us-east-1:ACCOUNT:snapshot:hope-prod-backup-20231125-120000 \
  --target-db-snapshot-identifier hope-prod-backup-20231125-120000-dr \
  --region us-west-2
```

### Application Configuration Backups

```bash
# Backup Kubernetes ConfigMaps and Secrets to S3
kubectl get configmaps -o yaml > configmaps-backup.yaml
kubectl get secrets -o yaml > secrets-backup.yaml

aws s3 cp configmaps-backup.yaml s3://hope-backups/k8s-config/
aws s3 cp secrets-backup.yaml s3://hope-backups/k8s-config/

# Backup Helm values
helm get values hope > helm-values-backup.yaml
aws s3 cp helm-values-backup.yaml s3://hope-backups/helm/
```

### Market Data Backups

```bash
# Tick data is continuously streamed to S3
# Configured via Terraform S3 bucket lifecycle policies

# Verify S3 objects
aws s3 ls s3://hope-ticks/ --recursive | head -20

# Archive old ticks to Glacier for long-term storage
aws s3api put-bucket-lifecycle-configuration \
  --bucket hope-ticks \
  --lifecycle-configuration '{
    "Rules": [
      {
        "Id": "ArchiveOldTicks",
        "Status": "Enabled",
        "Transitions": [
          {
            "Days": 30,
            "StorageClass": "GLACIER"
          }
        ]
      }
    ]
  }'
```

### Backup Verification

```bash
# Monthly backup test: restore to test database
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier hope-prod-test \
  --db-snapshot-identifier hope-prod-backup-20231125-120000

# Wait for restore to complete
watch "aws rds describe-db-instances \
  --db-instance-identifier hope-prod-test \
  --query 'DBInstances[0].DBInstanceStatus'"

# Run smoke tests against test database
pytest python/tests/test_integration.py::test_database_restore -v

# Clean up test instance
aws rds delete-db-instance \
  --db-instance-identifier hope-prod-test \
  --skip-final-snapshot
```

---

## Failure Scenarios and Recovery

### Scenario 1: Single Pod Crash

**Detection:** Kubernetes automatically restarts pod

**Recovery (automatic):**
```bash
# Kubernetes will automatically:
# 1. Detect pod crash
# 2. Wait 1 second, then restart
# 3. Backoff exponentially (1s, 2s, 4s, 8s, etc)
# 4. Max backoff: 300 seconds

# Monitor pod restart
kubectl get pod -l app=hope -w
# Output: hope-xxx-yyy has restartCount increasing
```

**Manual intervention if automatic restart fails:**
```bash
# Check pod logs
kubectl logs <pod-name> --previous

# If image is bad, rollback deployment
kubectl rollout history deployment/hope
kubectl rollout undo deployment/hope

# If environment is bad, check and fix ConfigMap
kubectl get configmap
kubectl describe configmap hope-config
kubectl edit configmap hope-config  # Fix issue
kubectl rollout restart deployment/hope  # Restart with new config
```

---

### Scenario 2: Node Failure

**Detection:** Kubelet on node stops reporting

**Recovery (automatic):**
```bash
# Kubernetes will automatically:
# 1. Mark node as NotReady (after 40 seconds)
# 2. Evict pods from node after 5 minutes
# 3. Auto Scaler adds new node if needed

# Monitor node status
kubectl get nodes -w
# Output: node status changes from Ready to NotReady to Terminating

# Monitor pod migration
kubectl get pods -o wide
# Output: pods migrate from failed node to healthy nodes
```

**Manual recovery if automatic fails:**
```bash
# If node doesn't recover, force terminate it
kubectl delete node <node-name>

# EKS Auto Scaler will automatically add replacement
watch "kubectl get nodes"
```

---

### Scenario 3: Database Connection Loss

**Detection:** Application logs show connection errors

**Recovery steps:**

```bash
# Step 1: Check database status
aws rds describe-db-instances --db-instance-identifier hope-prod \
  --query 'DBInstances[0].DBInstanceStatus'

# If status is "available" and connection still fails:
# Step 2: Verify security group
aws ec2 describe-security-groups --group-ids <db-sg-id>
# Should allow inbound port 5432 from EKS nodes

# Step 3: Restart database (causes brief downtime)
aws rds reboot-db-instance --db-instance-identifier hope-prod

# Step 4: Monitor reboot progress
watch "aws rds describe-db-instances \
  --db-instance-identifier hope-prod \
  --query 'DBInstances[0].DBInstanceStatus'"

# Step 5: Verify application reconnects
kubectl logs deployment/hope | grep -i "connection"
```

---

### Scenario 4: Database Corruption

**Detection:** Queries fail with integrity errors, cannot write

**Recovery steps:**

```bash
# Step 1: Stop application to prevent further writes
kubectl scale deployment/hope --replicas=0

# Step 2: Create a snapshot of current state (for forensics)
aws rds create-db-snapshot \
  --db-instance-identifier hope-prod \
  --db-snapshot-identifier hope-prod-corrupted-$(date +%s)

# Step 3: Restore from last known good backup
# Option A: Restore in-place (destructive)
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier hope-prod-restore \
  --db-snapshot-identifier hope-prod-backup-20231125-120000

# Step 4: Wait for restore
watch "aws rds describe-db-instances \
  --db-instance-identifier hope-prod-restore \
  --query 'DBInstances[0].DBInstanceStatus'"

# Step 5: Run integrity checks
psql -h <restored-db-endpoint> -U admin -d hope_production -c "
  SELECT table_name FROM information_schema.tables 
  WHERE table_schema = 'public';
  
  -- Check data integrity
  SELECT COUNT(*) FROM portfolios;
  SELECT COUNT(*) FROM orders;
  SELECT COUNT(*) FROM ticks;
"

# Step 6: If good, update connection and restart app
export RESTORED_DB=hope-prod-restore
kubectl set env deployment/hope DATABASE_HOST=$RESTORED_DB
kubectl scale deployment/hope --replicas=3

# Step 7: Once verified, delete original corrupted DB
aws rds delete-db-instance \
  --db-instance-identifier hope-prod \
  --skip-final-snapshot

# Step 8: Rename restored DB to original name
aws rds modify-db-instance \
  --db-instance-identifier hope-prod-restore \
  --new-db-instance-identifier hope-prod \
  --apply-immediately
```

**RTO:** 30-45 minutes | **RPO:** 24 hours (from last daily backup)

---

### Scenario 5: EKS Cluster Failure

**Detection:** kubectl commands fail, no cluster response

**Recovery steps:**

```bash
# Step 1: Assess damage
aws eks describe-cluster --name hope-prod \
  --query 'cluster.[name, status, platformVersion]'

# Step 2: If recoverable, restart cluster
aws eks update-cluster-config --name hope-prod --resourcesVpcConfig {}

# Step 3: If unrecoverable, build new cluster
# Using Terraform (create new workspace)
terraform workspace new production-dr
terraform apply -var-file=environments/production.tfvars

# Step 4: Restore database (use backup in new region if full DR)
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier hope-prod \
  --db-snapshot-identifier <snapshot-from-dr-region>

# Step 5: Deploy application to new cluster
kubectl config use-context <new-cluster>
helm install hope ./helm -f helm/values-production.yaml

# Step 6: Warm up cache
kubectl exec deployment/hope -- python scripts/warm_cache.py

# Step 7: Verify application is operational
curl http://<new-load-balancer>/health

# Step 8: Update DNS to point to new cluster
# In DNS provider: update api.hope.example.com → new-load-balancer
```

**RTO:** 1-2 hours | **RPO:** 5 minutes

---

### Scenario 6: Region Failure (Full Disaster)

**Detection:** Multiple service failures across region

**Recovery steps (Multi-region failover):**

```bash
# Step 1: Activate standby region
# Assumes secondary region has:
# - Hot standby EKS cluster
# - Database replica or backup
# - Latest code deployed

# Step 2: Check standby region status
aws eks describe-cluster --name hope-prod-dr --region us-west-2 \
  --query 'cluster.status'

# Step 3: Promote read replica to primary (if applicable)
aws rds promote-read-replica --db-instance-identifier hope-prod-dr-primary

# Step 4: Verify standby cluster
kubectl config use-context hope-prod-dr
kubectl get pods
kubectl get svc

# Step 5: Run sanity tests
pytest python/tests/test_integration.py::test_smoke -v

# Step 6: Update DNS globally (or update application)
# If using Route 53:
aws route53 change-resource-record-sets \
  --hosted-zone-id Z123456 \
  --change-batch '{
    "Changes": [{
      "Action": "UPSERT",
      "ResourceRecordSet": {
        "Name": "api.hope.example.com",
        "Type": "A",
        "AliasTarget": {
          "HostedZoneId": "<dr-region-zone-id>",
          "DNSName": "<dr-load-balancer>",
          "EvaluateTargetHealth": false
        }
      }
    }]
  }'

# Step 7: Monitor failover
# - Check application responding
# - Verify trading operations continue
# - Monitor for data consistency issues
```

**RTO:** 15-30 minutes (if warm standby) | **RPO:** 5 minutes

---

## Post-Recovery Procedures

### Step 1: Verify Data Integrity

```bash
# Check database consistency
psql -h <recovered-db> -U admin -d hope_production -c "
  -- Verify portfolio counts
  SELECT COUNT(*) as total_portfolios FROM portfolios;
  
  -- Check for orphaned records
  SELECT COUNT(*) FROM orders WHERE portfolio_id NOT IN (SELECT id FROM portfolios);
  
  -- Verify tick data
  SELECT COUNT(*) as total_ticks FROM ticks;
  SELECT MAX(timestamp) as latest_tick FROM ticks;
  
  -- Check PnL calculations
  SELECT SUM(pnl) as total_pnl FROM trades;
"
```

### Step 2: Audit Application Logs

```bash
# Check for errors during recovery window
kubectl logs deployment/hope --since=1h | grep -i "error\|exception" | head -20

# Check database connection logs
kubectl logs deployment/hope | grep -i "database\|connection" | head -20

# Verify trading operations resumed
kubectl logs deployment/hope | grep -i "order\|trade" | tail -20
```

### Step 3: Resynchronize State (if needed)

```bash
# If market data is stale, force refresh
kubectl exec deployment/hope -- python -c "
  from exchange.connector import ExchangeConnector
  conn = ExchangeConnector()
  conn.force_refresh_all_symbols()
  print('Market data refreshed')
"

# If cache is inconsistent, rebuild it
kubectl exec deployment/hope -- redis-cli FLUSHDB
kubectl exec deployment/hope -- python scripts/warm_cache.py
```

### Step 4: Root Cause Analysis

```bash
# Document timeline
# - When did failure occur?
# - What was the first error?
# - What systems were affected?
# - How long until detection?
# - How long until recovery?

# Analyze metrics around failure time
# - CPU/memory spikes?
# - Disk exhaustion?
# - Network issues?
# - Database slow queries?

# File incident report
# - What failed and why?
# - What was the response?
# - What was missed?
# - How to prevent recurrence?
```

### Step 5: Post-Incident Review

```
Suggested attendees:
- Infrastructure team
- Database team
- Application team
- Security team
- Product management

Agenda:
1. Timeline of events (10 minutes)
2. Root cause analysis (20 minutes)
3. Lessons learned (15 minutes)
4. Action items (10 minutes)
5. Prevention measures (10 minutes)

Action items template:
- [PRIORITY] [OWNER] [DUE DATE] - Description
- [P1] [@infrateam] [2026-12-02] - Add monitoring for disk usage
- [P2] [@dbasteam] [2026-12-15] - Add read replicas for redundancy
- [P3] [@appteam] [2027-01-15] - Implement circuit breaker pattern
```

---

## Disaster Recovery Testing

### Quarterly DR Drill

```bash
# Every 3 months, execute full failover test
# DO NOT run in production without approval

# Step 1: Notify stakeholders
# - Ops team
# - Application team
# - Business stakeholders

# Step 2: Create test environment
terraform workspace new dr-test
terraform apply -var-file=environments/production.tfvars

# Step 3: Restore test data
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier hope-test \
  --db-snapshot-identifier hope-prod-backup-latest

# Step 4: Deploy application
kubectl config use-context hope-test
helm install hope ./helm -f helm/values-test.yaml

# Step 5: Run failover procedures
# - Start trading bot
# - Verify orders can be placed
# - Verify market data flowing
# - Verify metrics collection

# Step 6: Run validation tests
pytest python/tests/test_integration.py -v

# Step 7: Document results
# - What worked?
# - What failed?
# - Improvements needed?
# - Estimated RTO?

# Step 8: Clean up
terraform destroy -auto-approve
```

### Annual Disaster Recovery Review

```
Review checklist:
□ Are all backup procedures still valid?
□ Have RPO/RTO targets changed?
□ Are standby resources up to date?
□ Have we tested cross-region failover?
□ Is documentation current?
□ Are team members trained?
□ Have we identified any gaps?
□ Update procedures based on lessons learned
□ Update cost estimates
□ Approve new RTO/RPO targets if needed
```

---

## Monitoring and Alerting for Disasters

```bash
# Key metrics to monitor for early warning
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: disaster-recovery-alerts
spec:
  groups:
  - name: disaster-recovery
    interval: 30s
    rules:
    - alert: DatabaseDown
      expr: pg_up == 0
      for: 2m
      annotations:
        summary: "Database is down"
    
    - alert: CacheDown
      expr: redis_up == 0
      for: 2m
      annotations:
        summary: "Redis cache is down"
    
    - alert: NodeDown
      expr: node_up == 0
      for: 2m
      annotations:
        summary: "Kubernetes node is down"
    
    - alert: DiskFull
      expr: disk_free_percent < 10
      for: 5m
      annotations:
        summary: "Disk usage critical"
    
    - alert: BackupMissing
      expr: (time() - last_backup_time) > 86400
      annotations:
        summary: "No backup in 24+ hours"
EOF
```

---

**Last Updated:** 2026-11-25
**Owner:** Infrastructure & Disaster Recovery Team
**Next Review:** 2027-11-25
