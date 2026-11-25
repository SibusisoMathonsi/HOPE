# Deployment Guide

## Overview

This guide provides step-by-step instructions for deploying the HOPE trading system to production, including infrastructure setup, application deployment, and verification.

---

## Prerequisites

### Software Requirements

- **Terraform** v1.5+ ([install](https://www.terraform.io/downloads))
- **kubectl** 1.28+ ([install](https://kubernetes.io/docs/tasks/tools/))
- **Helm** 3.0+ ([install](https://helm.sh/docs/intro/install/))
- **AWS CLI** v2 ([install](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html))
- **Docker** 20.10+ ([install](https://docs.docker.com/get-docker/))
- **Git** 2.30+ ([install](https://git-scm.com/downloads))

### AWS Account Requirements

- AWS account with billing enabled
- IAM user with the following permissions:
  - ECS, EKS, RDS, ElastiCache, S3, IAM, CloudWatch, Secrets Manager
  - Minimum: `AdministratorAccess` policy (or specific policies for least privilege)
- VPC with available CIDR range (default: 10.0.0.0/16)
- At least 3 Availability Zones in target region

### Configuration Files

Before starting, prepare:
- `terraform/environments/production.tfvars` - AWS configuration
- `helm/values-production.yaml` - Application configuration
- AWS credentials in `~/.aws/credentials`

---

## Phase 1: Infrastructure Setup (Terraform)

### Step 1: Prepare Terraform

```bash
# Clone repository
git clone https://github.com/your-org/hope-trading.git
cd hope-trading

# Initialize Terraform
cd terraform
terraform init

# Create production workspace
terraform workspace new production
terraform workspace select production
```

### Step 2: Configure Variables

Create `terraform/environments/production.tfvars`:

```hcl
region              = "us-east-1"
environment         = "production"
cluster_name        = "hope-prod"
cluster_version     = "1.28"

# VPC Configuration
vpc_cidr_block      = "10.0.0.0/16"
azs                 = ["us-east-1a", "us-east-1b", "us-east-1c"]

# EKS Configuration
node_group_desired  = 3
node_group_min      = 2
node_group_max      = 10
node_instance_type  = "t3.large"

# RDS Configuration
db_instance_class   = "db.t3.small"
db_name             = "hope_production"
db_username         = "admin"
db_password         = "CHANGE_ME_SECURE_PASSWORD"
db_allocated_storage = 100
db_backup_retention_days = 30

# ElastiCache Configuration
cache_node_type     = "cache.t3.micro"
cache_num_nodes     = 2

# S3 Configuration
logs_retention_days = 90
backup_retention_days = 30

# Tags
tags = {
  Environment = "production"
  ManagedBy   = "terraform"
  Project     = "hope"
}
```

### Step 3: Plan Infrastructure

```bash
# Review what will be created
terraform plan -var-file=environments/production.tfvars

# Expected to create:
# - 1 VPC, 6 subnets, 3 security groups
# - 1 EKS cluster, 1 node group
# - 1 RDS PostgreSQL instance
# - 1 ElastiCache Redis cluster
# - 3 S3 buckets
# - IAM roles and policies
# - CloudWatch log groups
# Total: 50+ resources
```

### Step 4: Apply Infrastructure

```bash
# Apply Terraform configuration (takes 20-30 minutes)
terraform apply -var-file=environments/production.tfvars -auto-approve

# Save outputs
terraform output -json > production-outputs.json

# Extract key values
CLUSTER_NAME=$(terraform output -raw cluster_name)
DB_ENDPOINT=$(terraform output -raw db_endpoint)
CACHE_ENDPOINT=$(terraform output -raw cache_endpoint)
```

### Step 5: Verify Infrastructure

```bash
# Configure kubectl
aws eks update-kubeconfig --name $CLUSTER_NAME --region us-east-1

# Verify cluster
kubectl cluster-info
kubectl get nodes  # Should show 3 nodes in Ready state

# Verify database
aws rds describe-db-instances --db-instance-identifier hope-prod \
  --query 'DBInstances[0].DBInstanceStatus'

# Verify cache
aws elasticache describe-replication-groups --replication-group-id hope-cache \
  --query 'ReplicationGroups[0].Status'
```

---

## Phase 2: Application Deployment (Kubernetes)

### Step 1: Prepare Docker Image

```bash
# Build Docker image
docker build -t hope:latest .

# Tag with registry
docker tag hope:latest <AWS_ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/hope:latest

# Push to ECR
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <AWS_ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com
docker push <AWS_ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/hope:latest
```

### Step 2: Create Kubernetes Secrets

```bash
# Create namespace
kubectl create namespace hope
kubectl config set-context --current --namespace=hope

# Create secret for database credentials
kubectl create secret generic hope-db \
  --from-literal=host=$DB_ENDPOINT \
  --from-literal=port=5432 \
  --from-literal=username=admin \
  --from-literal=password=$DB_PASSWORD

# Create secret for Redis
kubectl create secret generic hope-cache \
  --from-literal=host=$CACHE_ENDPOINT \
  --from-literal=port=6379

# Create secret for API credentials (if needed)
kubectl create secret generic hope-credentials \
  --from-literal=api_key=$API_KEY \
  --from-literal=api_secret=$API_SECRET
```

### Step 3: Deploy with Helm

```bash
# Add Helm repository
helm repo add hope-charts ./helm
helm repo update

# Create values file for production
cat > helm/values-production.yaml <<EOF
namespace: hope
replicaCount: 3

image:
  repository: <AWS_ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/hope
  tag: latest
  pullPolicy: IfNotPresent

resources:
  limits:
    cpu: 1000m
    memory: 1Gi
  requests:
    cpu: 500m
    memory: 512Mi

ingress:
  enabled: true
  className: alb
  annotations:
    alb.ingress.kubernetes.io/scheme: internet-facing
    alb.ingress.kubernetes.io/target-type: ip
  hosts:
    - host: api.hope.example.com
      paths:
        - path: /
          pathType: Prefix

env:
  LOG_LEVEL: INFO
  ENVIRONMENT: production
  METRICS_ENABLED: "true"
  TRACING_ENABLED: "true"

database:
  host: $DB_ENDPOINT
  port: 5432
  name: hope_production
  username: admin
  secretName: hope-db

cache:
  host: $CACHE_ENDPOINT
  port: 6379
  secretName: hope-cache

postgresql:
  enable: false  # Using RDS

redis:
  enable: false  # Using ElastiCache
EOF

# Deploy
helm install hope ./helm \
  --namespace hope \
  --values helm/values-production.yaml

# Monitor deployment
kubectl rollout status deployment/hope -w
```

### Step 4: Verify Deployment

```bash
# Check pods
kubectl get pods -l app=hope

# Check services
kubectl get svc

# Get application URL
LOAD_BALANCER=$(kubectl get svc hope -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
echo "API endpoint: http://$LOAD_BALANCER"

# Test health endpoint
curl http://$LOAD_BALANCER/health
```

---

## Phase 3: Database Initialization

### Step 1: Create Database Schema

```bash
# Port-forward to database
kubectl run -it --rm database-setup --image=postgres:15 --restart=Never -- \
  psql -h $DB_ENDPOINT -U admin -d hope_production -c "
    CREATE TABLE IF NOT EXISTS portfolios (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      name VARCHAR(255) NOT NULL,
      initial_capital DECIMAL(20, 8) NOT NULL,
      current_equity DECIMAL(20, 8),
      pnl DECIMAL(20, 8),
      created_at TIMESTAMP DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS orders (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      portfolio_id UUID NOT NULL REFERENCES portfolios(id),
      symbol VARCHAR(20) NOT NULL,
      side VARCHAR(10) NOT NULL,
      quantity DECIMAL(20, 8) NOT NULL,
      price DECIMAL(20, 8) NOT NULL,
      status VARCHAR(20) DEFAULT 'PENDING',
      created_at TIMESTAMP DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS ticks (
      id BIGSERIAL PRIMARY KEY,
      symbol VARCHAR(20) NOT NULL,
      price DECIMAL(20, 8) NOT NULL,
      volume DECIMAL(20, 8),
      timestamp TIMESTAMP NOT NULL,
      created_at TIMESTAMP DEFAULT NOW()
    );

    CREATE INDEX idx_orders_portfolio ON orders(portfolio_id);
    CREATE INDEX idx_orders_created ON orders(created_at);
    CREATE INDEX idx_ticks_symbol_timestamp ON ticks(symbol, timestamp);
  "
```

### Step 2: Verify Schema

```bash
# Connect to database
psql -h $DB_ENDPOINT -U admin -d hope_production -c "\dt"

# Should show:
# - portfolios table
# - orders table
# - ticks table
# - Indexes
```

### Step 3: Initialize Application Data

```bash
# Run database migrations
kubectl exec deployment/hope -- python -c "
  from database.models import db
  db.create_all()
  print('Database schema created')
"

# Create initial portfolio (optional)
kubectl exec deployment/hope -- python -c "
  from database.models import Portfolio, db
  portfolio = Portfolio(name='Main', initial_capital=100000)
  db.session.add(portfolio)
  db.session.commit()
  print(f'Created portfolio: {portfolio.id}')
"
```

---

## Phase 4: Monitoring Setup

### Step 1: Deploy Prometheus

```bash
# Install Prometheus Operator
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --set prometheus.prometheusSpec.retention=30d

# Wait for deployment
kubectl rollout status deployment/prometheus-operator -n monitoring -w
```

### Step 2: Deploy Grafana

```bash
# Get Grafana password
GRAFANA_PASSWORD=$(kubectl get secret -n monitoring prometheus-grafana -o jsonpath="{.data.admin-password}" | base64 -d)

# Access Grafana
kubectl port-forward -n monitoring svc/prometheus-grafana 3000:80
# http://localhost:3000 (admin/$GRAFANA_PASSWORD)

# Import dashboards
# From Grafana UI: Dashboards → New → Import
# Import JSON files from monitoring/grafana/dashboards/
```

### Step 3: Deploy AlertManager

```bash
# Create AlertManager configuration
kubectl create configmap alertmanager-config --from-file=monitoring/alertmanager.yml

# Create AlertManager deployment
kubectl apply -f monitoring/alertmanager.yaml

# Verify
kubectl get pods -l app=alertmanager
```

### Step 4: Setup Log Aggregation

```bash
# Deploy Elasticsearch
helm repo add elastic https://helm.elastic.co
helm install elasticsearch elastic/elasticsearch \
  --namespace logging \
  --create-namespace

# Deploy Kibana
helm install kibana elastic/kibana \
  --namespace logging \
  --set kibana.hosts[0]=http://elasticsearch-master:9200

# Setup Logstash pipeline
kubectl apply -f monitoring/logstash-deployment.yaml

# Access Kibana
kubectl port-forward -n logging svc/kibana 5601:5601
# http://localhost:5601
```

---

## Phase 5: Verification and Testing

### Step 1: Health Checks

```bash
# API health
curl -s http://$LOAD_BALANCER/health | jq .

# Database connectivity
kubectl exec deployment/hope -- psql -h $DB_ENDPOINT -U admin -c "SELECT NOW();"

# Cache connectivity
kubectl exec deployment/hope -- redis-cli -h $CACHE_ENDPOINT PING

# Market data flow
kubectl logs deployment/hope --tail=20 | grep "tick"
```

### Step 2: Smoke Tests

```bash
# Run smoke tests
pytest python/tests/test_integration.py -k "smoke" -v

# Expected output:
# test_api_health_check PASSED
# test_database_connection PASSED
# test_cache_connection PASSED
# test_market_data_ingestion PASSED
```

### Step 3: Performance Baseline

```bash
# Run load test
ab -n 1000 -c 10 http://$LOAD_BALANCER/api/metrics

# Check API latency
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  stats = PrometheusMetrics.get_histogram_stats('api_latency_seconds')
  print(f'API Latency - P50: {stats[\"p50\"]:.3f}s, P95: {stats[\"p95\"]:.3f}s, P99: {stats[\"p99\"]:.3f}s')
"
```

---

## Phase 6: Post-Deployment

### Step 1: DNS and SSL

```bash
# Update DNS to point to Load Balancer
# In your DNS provider:
# api.hope.example.com → $LOAD_BALANCER

# Request SSL certificate (if using AWS Certificate Manager)
aws acm request-certificate --domain-name api.hope.example.com --region us-east-1
```

### Step 2: Backup Verification

```bash
# Verify automated backups
aws rds describe-db-instances --db-instance-identifier hope-prod \
  --query 'DBInstances[0].[DBInstanceStatus, BackupRetentionPeriod]'

# Test restore from backup
aws rds create-db-instance-read-replica \
  --db-instance-identifier hope-prod-backup-test \
  --source-db-instance-identifier hope-prod

# After verification, delete test replica
aws rds delete-db-instance --db-instance-identifier hope-prod-backup-test --skip-final-snapshot
```

### Step 3: Notification Setup

```bash
# Configure Slack notifications
kubectl set env deployment/hope \
  SLACK_WEBHOOK_URL=$SLACK_WEBHOOK \
  SLACK_ALERT_CHANNEL="#alerts"

# Configure email alerts
aws sns create-topic --name hope-alerts
aws sns subscribe --topic-arn arn:aws:sns:us-east-1:ACCOUNT:hope-alerts \
  --protocol email --notification-endpoint ops@example.com
```

---

## Troubleshooting Deployment Issues

### Issue: Pods not starting

```bash
# Check pod status
kubectl describe pod <pod-name>

# Check events
kubectl get events --sort-by='.lastTimestamp'

# Common fixes:
# 1. Image not found: Verify ECR image exists
# 2. InsufficientMemory: Add more nodes or decrease pod requests
# 3. ImagePullBackOff: Check ECR credentials and image tag
```

### Issue: Database connection fails

```bash
# Check RDS status
aws rds describe-db-instances --db-instance-identifier hope-prod \
  --query 'DBInstances[0].DBInstanceStatus'

# Verify security group
aws ec2 describe-security-groups --group-ids <sg-id>

# Test connectivity from pod
kubectl exec -it deployment/hope -- psql -h $DB_ENDPOINT -U admin -c "SELECT NOW();"
```

### Issue: Terraform apply fails

```bash
# Check AWS credentials
aws sts get-caller-identity

# Check quota limits
aws service-quotas list-service-quotas --service-code ec2

# If quota exceeded, request increase or use fewer resources
terraform plan -var-file=environments/production.tfvars -out=tfplan
# Review and adjust variables in tfvars file
```

---

## Rollback Procedure

If deployment fails critically:

```bash
# Rollback Kubernetes deployment
kubectl rollout undo deployment/hope

# If database was affected
# 1. Restore from snapshot
# 2. Update connection string in deployment
# 3. Restart application

# If infrastructure was affected
# 1. Keep Terraform state
# 2. Identify failed resources
# 3. Manually fix or run terraform destroy + apply

# Full rollback (last resort)
# 1. Destroy infrastructure: terraform destroy -auto-approve
# 2. Restore from backup in separate region
# 3. Update DNS to point to new region
```

---

**Last Updated:** 2026-11-25
**Owner:** DevOps Team
**Next Review:** 2026-12-25
