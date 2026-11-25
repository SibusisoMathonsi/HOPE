# Scaling Guide

## Overview

This document outlines scaling strategies for the HOPE trading system across multiple dimensions: application, database, cache, and infrastructure.

---

## Horizontal Pod Autoscaling (HPA)

### CPU-based Scaling

```bash
# Create HPA
kubectl autoscale deployment hope \
  --min=2 \
  --max=10 \
  --cpu-percent=70

# Or using manifest
kubectl apply -f - <<EOF
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: hope-hpa-cpu
  namespace: default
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
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 60
      policies:
      - type: Percent
        value: 100
        periodSeconds: 60
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
      - type: Percent
        value: 50
        periodSeconds: 60
EOF
```

### Memory-based Scaling

```bash
# Create HPA for memory
kubectl apply -f - <<EOF
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: hope-hpa-memory
  namespace: default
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
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
EOF
```

### Custom Metrics Scaling

```bash
# Scale based on API request queue depth
kubectl apply -f - <<EOF
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: hope-hpa-queue
  namespace: default
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: hope
  minReplicas: 2
  maxReplicas: 20
  metrics:
  - type: Pods
    pods:
      metric:
        name: request_queue_depth
      target:
        type: AverageValue
        averageValue: "100"
  - type: Pods
    pods:
      metric:
        name: order_processing_latency_seconds
      target:
        type: AverageValue
        averageValue: "2"
EOF
```

### Monitor HPA Status

```bash
# Watch HPA activity
kubectl get hpa -w

# Get detailed HPA status
kubectl describe hpa hope-hpa-cpu

# Check current metrics
kubectl get hpa hope-hpa-cpu --no-headers | awk '{print "Ref/Name:", $1, "Ref/Kind:", $2, "Targets:", $3, "MinPods:", $4, "MaxPods:", $5, "Replicas:", $6}'
```

---

## Vertical Pod Autoscaling (VPA)

### Install VPA

```bash
# Add VPA Helm chart
helm repo add fairwinds-stable https://charts.fairwinds.com/stable
helm install vpa fairwinds-stable/vpa --namespace vpa --create-namespace

# Wait for VPA to be ready
kubectl rollout status deployment/vpa-admission-controller -n vpa
```

### Configure VPA

```bash
# Create VPA for right-sizing pods
kubectl apply -f - <<EOF
apiVersion: autoscaling.k8s.io/v1
kind: VerticalPodAutoscaler
metadata:
  name: hope-vpa
spec:
  targetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: hope
  updatePolicy:
    updateMode: "Auto"
  resourcePolicy:
    containerPolicies:
    - containerName: hope
      minAllowed:
        cpu: 100m
        memory: 256Mi
      maxAllowed:
        cpu: 2000m
        memory: 4Gi
      controlledResources:
      - cpu
      - memory
EOF
```

### Monitor VPA Recommendations

```bash
# Check VPA recommendations
kubectl describe vpa hope-vpa

# Apply recommendations manually if updateMode is "Off"
kubectl apply -f - <<EOF
# Apply recommended resources to deployment
spec:
  template:
    spec:
      containers:
      - name: hope
        resources:
          limits:
            cpu: <recommended-cpu>
            memory: <recommended-memory>
          requests:
            cpu: <recommended-cpu>
            memory: <recommended-memory>
EOF
```

---

## Database Scaling

### Read Replicas (Read-Heavy Workloads)

```bash
# Create read replica
aws rds create-db-instance-read-replica \
  --db-instance-identifier hope-prod-read-1 \
  --source-db-instance-identifier hope-prod \
  --availability-zone us-east-1a \
  --multi-az

# Monitor replica status
aws rds describe-db-instances \
  --db-instance-identifier hope-prod-read-1 \
  --query 'DBInstances[0].DBInstanceStatus'

# Update application to read from replica
# In connection string: use read-replica endpoint for SELECT queries
export REPLICA_ENDPOINT=$(aws rds describe-db-instances \
  --db-instance-identifier hope-prod-read-1 \
  --query 'DBInstances[0].Endpoint.Address' \
  --output text)
```

### Instance Scaling

```bash
# Upgrade to larger instance type (downtime required)
aws rds modify-db-instance \
  --db-instance-identifier hope-prod \
  --db-instance-class db.t3.medium \
  --apply-immediately \
  --multi-az

# Monitor progress
watch "aws rds describe-db-instances \
  --db-instance-identifier hope-prod \
  --query 'DBInstances[0].[DBInstanceStatus, DBInstanceClass]'"
```

### Storage Scaling

```bash
# Increase allocated storage
aws rds modify-db-instance \
  --db-instance-identifier hope-prod \
  --allocated-storage 200 \
  --apply-immediately

# Monitor progress
watch "aws rds describe-db-instances \
  --db-instance-identifier hope-prod \
  --query 'DBInstances[0].AllocatedStorage'"
```

### Connection Pool Tuning

```bash
# Adjust PostgreSQL max_connections parameter
aws rds modify-db-parameter-group \
  --db-parameter-group-name trading-params \
  --parameters "ParameterName=max_connections,ParameterValue=200,ApplyMethod=immediate"

# Update application pool size
kubectl set env deployment/hope \
  DATABASE_POOL_SIZE=50 \
  DATABASE_POOL_TIMEOUT=30 \
  DATABASE_POOL_RECYCLE=3600
```

### Query Optimization

```bash
# Find slow queries
psql -h $DB_ENDPOINT -U admin -d hope_production -c "
  SELECT query, mean_exec_time, calls, rows 
  FROM pg_stat_statements 
  WHERE mean_exec_time > 100 
  ORDER BY mean_exec_time DESC LIMIT 10;
"

# Add indexes for frequently scanned columns
psql -h $DB_ENDPOINT -U admin -d hope_production -c "
  CREATE INDEX idx_ticks_symbol ON ticks(symbol);
  CREATE INDEX idx_ticks_timestamp ON ticks(timestamp);
  CREATE INDEX idx_orders_status ON orders(status);
  ANALYZE;
"

# Check index usage
psql -h $DB_ENDPOINT -U admin -d hope_production -c "
  SELECT schemaname, tablename, indexname, idx_scan 
  FROM pg_stat_user_indexes 
  ORDER BY idx_scan DESC;
"
```

---

## Cache Scaling

### Redis Cluster Mode

```bash
# Enable cluster mode on ElastiCache
aws elasticache modify-replication-group \
  --replication-group-id hope-cache \
  --engine-version 7.0 \
  --apply-immediately

# Scale up cluster
aws elasticache modify-replication-group \
  --replication-group-id hope-cache \
  --num-cache-clusters 3 \
  --apply-immediately

# Wait for cluster to stabilize
watch "aws elasticache describe-replication-groups \
  --replication-group-id hope-cache \
  --query 'ReplicationGroups[0].[Status, CacheNodes]'"
```

### Increase Node Type

```bash
# Upgrade to larger node type (causes brief downtime)
aws elasticache modify-replication-group \
  --replication-group-id hope-cache \
  --cache-node-type cache.t3.small \
  --apply-immediately

# Verify upgrade
aws elasticache describe-replication-groups \
  --replication-group-id hope-cache \
  --query 'ReplicationGroups[0].CacheNodeType'
```

### Eviction and Expiration Policies

```bash
# Configure eviction policy (LRU, LFU, TTL)
aws elasticache modify-replication-group \
  --replication-group-id hope-cache \
  --engine-version 7.0 \
  --parameter-group-name custom-redis-params \
  --apply-immediately

# Update parameter group
aws elasticache modify-cache-parameter-group \
  --cache-parameter-group-name custom-redis-params \
  --parameter-name-values "ParameterName=maxmemory-policy,ParameterValue=allkeys-lru"
```

---

## Kubernetes Node Scaling

### Auto Scaling Groups (EKS)

```bash
# Configure auto-scaling on EKS node group
aws eks update-nodegroup-config \
  --cluster-name hope-prod \
  --nodegroup-name hope-nodegroup \
  --scaling-config minSize=2,maxSize=10,desiredSize=3

# Monitor node group status
watch "aws eks describe-nodegroup \
  --cluster-name hope-prod \
  --nodegroup-name hope-nodegroup \
  --query 'nodegroup.[status, resources.desiredSize, resources.maxSize]'"

# Verify nodes are ready
kubectl get nodes -o wide
```

### Cluster Autoscaler

```bash
# Deploy Cluster Autoscaler
helm repo add autoscaler https://kubernetes.github.io/autoscaler
helm install autoscaler autoscaler/cluster-autoscaler \
  --namespace kube-system \
  --set autoDiscovery.clusterName=hope-prod \
  --set awsRegion=us-east-1

# Check autoscaler logs
kubectl logs -n kube-system deployment/autoscaler-cluster-autoscaler | tail -50

# Monitor node scaling
watch "kubectl get nodes -o wide"
```

---

## Load Balancing and Traffic Distribution

### Application Load Balancer (ALB)

```bash
# Create ALB (via Terraform or AWS CLI)
aws elbv2 create-load-balancer \
  --name hope-alb \
  --subnets subnet-xxx subnet-yyy subnet-zzz \
  --security-groups sg-xxx \
  --scheme internet-facing \
  --type application

# Create target group
aws elbv2 create-target-group \
  --name hope-tg \
  --protocol HTTP \
  --port 8000 \
  --vpc-id vpc-xxx

# Register targets
aws elbv2 register-targets \
  --target-group-arn <target-group-arn> \
  --targets Id=i-xxx Id=i-yyy Id=i-zzz
```

### Request Routing

```bash
# Configure path-based routing
# /api -> hope service
# /metrics -> prometheus service
# /logs -> kibana service

kubectl apply -f - <<EOF
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: hope-ingress
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: /
spec:
  ingressClassName: nginx
  rules:
  - host: api.hope.example.com
    http:
      paths:
      - path: /api
        pathType: Prefix
        backend:
          service:
            name: hope
            port:
              number: 8000
      - path: /metrics
        pathType: Prefix
        backend:
          service:
            name: prometheus
            port:
              number: 9090
EOF
```

---

## Performance Monitoring During Scaling

### Key Metrics to Watch

```bash
# API latency during scale-up
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  stats = PrometheusMetrics.get_histogram_stats('api_latency_seconds')
  print(f'Latency - P50: {stats[\"p50\"]:.3f}s, P95: {stats[\"p95\"]:.3f}s, Max: {stats[\"max\"]:.3f}s')
"

# Error rate
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  errors = PrometheusMetrics.get_metric_value('api_errors_total', {})
  total = PrometheusMetrics.get_metric_value('api_requests_total', {})
  print(f'Error rate: {errors/total*100:.2f}%')
"

# Database connection pool
kubectl exec deployment/hope -- python -c "
  from database.models import db
  pool = db.engine.pool
  print(f'Connections: {pool.checkedout()}/{pool.size()}')
  print(f'Queue depth: {pool.queue.qsize()}')
"

# Memory usage
kubectl top pod -l app=hope
kubectl top nodes
```

### Scaling Limits

| Component | Soft Limit | Hard Limit | Action |
|-----------|-----------|-----------|--------|
| Pods per node | 100 | 110 | Scale nodes |
| Cluster nodes | 100 | 1000 | Contact AWS |
| Database connections | 150 | 200 | Scale database |
| Cache memory | 80% | 100% | Increase node size |
| Disk usage | 80% | 95% | Add storage or cleanup |

---

## Cost Optimization During Scaling

### Right-sizing Instances

```bash
# Use AWS Compute Optimizer
aws compute-optimizer describe-recommendation-preferences

# Get recommendations
aws compute-optimizer get-ec2-instance-recommendations \
  --region us-east-1

# Apply recommendations for cost savings
# (review before applying to avoid performance issues)
```

### Reserved Instances

```bash
# For predictable workloads, purchase Reserved Instances
# 1-year RI: ~40% discount
# 3-year RI: ~60% discount

aws ec2 describe-reserved-instances \
  --filters "Name=state,Values=active"

# Calculate savings
# Current cost: $5000/month × 12 = $60,000/year
# 1-year RI: $60,000 × 0.6 = $36,000 (40% savings)
```

### Spot Instances

```bash
# For fault-tolerant components, use Spot Instances
# Up to 90% discount vs on-demand

# Configure EKS to use Spot
kubectl apply -f - <<EOF
apiVersion: v1
kind: Node
metadata:
  labels:
    karpenter.sh/capacity-type: spot
    karpenter.sh/instance-type: t3.large
spec:
  taints:
  - effect: NoSchedule
    key: karpenter.sh/capacity-type
    value: spot
EOF
```

---

## Scaling Strategies by Use Case

### High-Frequency Trading

**Challenges:** Ultra-low latency, high throughput, bursty traffic

**Scaling approach:**
- Pre-scale before market open (3-5 replicas)
- Use SSD-based cache (ElastiCache with higher tier)
- Optimize database queries (denormalization, materialized views)
- Use native compiled order processing (C/Rust modules)

### Low-Frequency Trading

**Challenges:** Burst scaling, cost optimization

**Scaling approach:**
- Use Spot Instances for base capacity
- Aggressive scale-down after hours
- Batch operations during peak times
- Use scheduled scaling

### Multi-Asset Trading

**Challenges:** Diverse workloads, different scaling patterns

**Scaling approach:**
- Separate deployments per asset class
- Independent HPA per deployment
- Shared database with read replicas per asset
- Priority-based pod scheduling

---

**Last Updated:** 2026-11-25
**Owner:** Infrastructure Team
