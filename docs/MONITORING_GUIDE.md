# Monitoring and Observability Setup Guide

## Overview

This guide provides comprehensive setup instructions for monitoring, logging, tracing, and alerting in the HOPE trading system.

---

## Monitoring Stack Components

```
Metrics Collection (Prometheus)
         ↓
Metrics Storage (Prometheus DB)
         ↓
Metrics Visualization (Grafana)
         ↓
Alerting (AlertManager)

Log Collection (Fluent-bit)
         ↓
Log Indexing (Elasticsearch)
         ↓
Log Visualization (Kibana)

Distributed Tracing (Jaeger)
         ↓
Trace Analysis & Visualization
         ↓
Performance Optimization
```

---

## 1. Prometheus Setup

### Installation

```bash
# Add Prometheus Helm repository
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

# Install Prometheus Operator and stack
helm install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --values - <<EOF
prometheus:
  prometheusSpec:
    retention: 30d
    retentionSize: "50GB"
    storageSpec:
      volumeClaimTemplate:
        spec:
          resources:
            requests:
              storage: 100Gi
    
    # Add custom scrape config for trading app
    additionalScrapeConfigs:
    - job_name: 'hope-app'
      static_configs:
      - targets: ['hope:8000']
      metrics_path: '/metrics'
      scrape_interval: 15s

alertmanager:
  alertmanagerSpec:
    storage:
      volumeClaimTemplate:
        spec:
          resources:
            requests:
              storage: 10Gi
EOF

# Wait for deployment
kubectl rollout status deployment/prometheus-operator -n monitoring -w
```

### Verification

```bash
# Check if Prometheus is running
kubectl get pods -n monitoring | grep prometheus

# Access Prometheus UI
kubectl port-forward -n monitoring svc/prometheus-operated 9090:9090
# Navigate to http://localhost:9090

# Verify scraping targets
# In Prometheus: Status → Targets
# Should show:
# - kubernetes-apiservers (UP)
# - kubernetes-nodes (UP)
# - hope-app (UP)
# - prometheus (UP)
```

### Add Custom Metrics Scraping

```bash
# Create ServiceMonitor for trading app
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: hope-metrics
  namespace: monitoring
spec:
  selector:
    matchLabels:
      app: hope
  endpoints:
  - port: metrics
    interval: 15s
    path: /metrics
EOF

# Verify ServiceMonitor
kubectl get servicemonitor -n monitoring
```

---

## 2. Grafana Setup

### Installation

```bash
# Already installed with kube-prometheus-stack
# Get Grafana admin password
GRAFANA_PASSWORD=$(kubectl get secret -n monitoring prometheus-grafana \
  -o jsonpath="{.data.admin-password}" | base64 -d)

echo "Grafana Password: $GRAFANA_PASSWORD"

# Access Grafana
kubectl port-forward -n monitoring svc/prometheus-grafana 3000:80
# Navigate to http://localhost:3000
# Login: admin / [password from above]
```

### Create Trading Dashboard

```bash
# Create custom dashboard for trading metrics
kubectl apply -f - <<EOF
apiVersion: v1
kind: ConfigMap
metadata:
  name: hope-dashboard
  namespace: monitoring
data:
  hope-dashboard.json: |
    {
      "dashboard": {
        "title": "HOPE Trading System",
        "panels": [
          {
            "title": "Current PnL",
            "targets": [
              {
                "expr": "hope_pnl_total"
              }
            ],
            "type": "stat"
          },
          {
            "title": "Win Rate",
            "targets": [
              {
                "expr": "hope_win_rate"
              }
            ],
            "type": "gauge"
          },
          {
            "title": "API Latency (P95)",
            "targets": [
              {
                "expr": "histogram_quantile(0.95, api_latency_seconds)"
              }
            ],
            "type": "graph"
          },
          {
            "title": "Active Orders",
            "targets": [
              {
                "expr": "hope_orders_active"
              }
            ],
            "type": "stat"
          },
          {
            "title": "Error Rate",
            "targets": [
              {
                "expr": "rate(api_errors_total[5m])"
              }
            ],
            "type": "graph"
          }
        ]
      }
    }
EOF

# Import dashboard via UI:
# Dashboards → New → Import → Paste JSON above
```

### Pre-built Dashboards to Import

From Grafana dashboard library:
- **1860** - Node Exporter Full (system metrics)
- **3119** - Kubernetes Cluster Monitoring (cluster health)
- **6417** - Kubernetes Cluster Detail (detailed cluster info)
- **9999** - Application Performance (app metrics)

---

## 3. Alertmanager Setup

### Configuration

```bash
# Create AlertManager configuration
kubectl create configmap alertmanager-config \
  --from-literal=alertmanager.yml="$(cat <<'EOF'
global:
  resolve_timeout: 5m
  slack_api_url: 'https://hooks.slack.com/services/YOUR/WEBHOOK/URL'

route:
  receiver: 'default'
  group_by: ['alertname', 'instance']
  group_wait: 10s
  group_interval: 10s
  repeat_interval: 24h
  routes:
  - match:
      severity: critical
    receiver: critical
    continue: true
  - match:
      severity: warning
    receiver: warning

receivers:
- name: 'default'
  slack_configs:
  - channel: '#alerts'
    title: 'Alert: {{ .GroupLabels.alertname }}'

- name: 'critical'
  slack_configs:
  - channel: '#critical-alerts'
    title: '🚨 CRITICAL: {{ .GroupLabels.alertname }}'
  pagerduty_configs:
  - service_key: 'YOUR_PAGERDUTY_KEY'
    description: '{{ .GroupLabels.alertname }}'

- name: 'warning'
  slack_configs:
  - channel: '#warnings'
    title: '⚠️ Warning: {{ .GroupLabels.alertname }}'
EOF
)" \
  -n monitoring

# Restart AlertManager
kubectl rollout restart deployment/alertmanager-operated -n monitoring
```

### Define Alert Rules

```bash
# Create Prometheus alert rules
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: hope-alerts
  namespace: monitoring
spec:
  groups:
  - name: hope.rules
    interval: 30s
    rules:
    # Trading Alerts
    - alert: DrawdownTooHigh
      expr: hope_max_drawdown > 0.15
      for: 5m
      annotations:
        summary: "Drawdown exceeded 15%"
        description: "Current drawdown: {{ \$value | humanizePercentage }}"

    - alert: WinRateLow
      expr: hope_win_rate < 0.5
      for: 1h
      annotations:
        summary: "Win rate below 50%"
        description: "Current win rate: {{ \$value | humanizePercentage }}"

    - alert: SharpeRatioLow
      expr: hope_sharpe_ratio < 1.0
      for: 1h
      annotations:
        summary: "Sharpe ratio below 1.0"

    # System Alerts
    - alert: HighCPUUsage
      expr: container_cpu_usage_seconds_total > 0.8
      for: 5m
      annotations:
        summary: "CPU usage > 80%"
        description: "Pod {{ \$labels.pod_name }} CPU: {{ \$value | humanizePercentage }}"

    - alert: HighMemoryUsage
      expr: container_memory_working_set_bytes / container_spec_memory_limit_bytes > 0.85
      for: 5m
      annotations:
        summary: "Memory usage > 85%"
        description: "Pod {{ \$labels.pod_name }} Memory: {{ \$value | humanizePercentage }}"

    - alert: DiskSpaceRunningOut
      expr: node_filesystem_avail_bytes / node_filesystem_size_bytes < 0.1
      for: 5m
      annotations:
        summary: "Disk space < 10%"
        description: "Node {{ \$labels.node }} free space: {{ \$value | humanizePercentage }}"

    # API Alerts
    - alert: HighAPILatency
      expr: histogram_quantile(0.95, api_latency_seconds) > 2.0
      for: 5m
      annotations:
        summary: "API latency > 2 seconds (P95)"

    - alert: HighErrorRate
      expr: rate(api_errors_total[5m]) > 0.05
      for: 5m
      annotations:
        summary: "API error rate > 5%"
        description: "Current rate: {{ \$value | humanizePercentage }}"

    # Database Alerts
    - alert: SlowDatabaseQueries
      expr: histogram_quantile(0.95, db_query_duration_seconds) > 1.0
      for: 5m
      annotations:
        summary: "Database queries slow > 1 second (P95)"

    - alert: DatabaseConnectionPoolExhausted
      expr: db_connection_pool_active / db_connection_pool_size > 0.9
      for: 5m
      annotations:
        summary: "Database connection pool > 90% exhausted"
EOF

# Verify rules loaded
kubectl logs -n monitoring deployment/prometheus-operator | grep "rules loaded"
```

### Test Alerts

```bash
# Check alert status in Prometheus
kubectl port-forward -n monitoring svc/prometheus-operated 9090:9090
# Navigate to http://localhost:9090/alerts

# Manually trigger test alert (for P95 latency)
kubectl exec deployment/hope -- python -c "
  from monitoring.metrics import PrometheusMetrics
  m = PrometheusMetrics('hope')
  # Simulate slow requests
  for i in range(100):
    m.observe_histogram('api_latency_seconds', 2.5, {'endpoint': '/test'})
"

# Wait 5 minutes (alert for 5m), should fire
# Check AlertManager: http://localhost:9093
# Should see alert in Slack
```

---

## 4. Elasticsearch & Kibana Setup

### Installation

```bash
# Add Elastic Helm repository
helm repo add elastic https://helm.elastic.co
helm repo update

# Install Elasticsearch
helm install elasticsearch elastic/elasticsearch \
  --namespace logging \
  --create-namespace \
  --values - <<EOF
replicas: 2
minimumMasterNodes: 1

resources:
  limits:
    cpu: 500m
    memory: 2Gi
  requests:
    cpu: 250m
    memory: 1Gi

esConfig:
  elasticsearch.yml:
    xpack.security.enabled: false

volumeClaimTemplate:
  spec:
    resources:
      requests:
        storage: 50Gi
EOF

# Install Kibana
helm install kibana elastic/kibana \
  --namespace logging \
  --values - <<EOF
elasticsearchHosts: "http://elasticsearch-master:9200"

service:
  type: LoadBalancer
  port: 5601
EOF

# Wait for deployment
kubectl rollout status deployment/kibana-kibana -n logging -w
```

### Verification

```bash
# Check Elasticsearch health
kubectl port-forward -n logging svc/elasticsearch-master 9200:9200
curl -s http://localhost:9200/_cluster/health | jq .

# Access Kibana
kubectl port-forward -n logging svc/kibana-kibana 5601:5601
# Navigate to http://localhost:5601
```

### Configure Log Collection

```bash
# Install Fluent Bit for log forwarding
helm repo add fluent https://fluent.github.io/helm-charts
helm install fluent-bit fluent/fluent-bit \
  --namespace logging \
  --values - <<EOF
config:
  service: |
    [SERVICE]
        Flush         5
        Daemon        off
        Log_Level     info
        Parsers_File  parsers.conf

  inputs: |
    [INPUT]
        Name              tail
        Path              /var/log/containers/*_hope_*.log
        Parser            docker
        Tag               hope.*
        Refresh_Interval  5
        Mem_Buf_Limit     50MB

  outputs: |
    [OUTPUT]
        Name   es
        Match  *
        Host   elasticsearch-master
        Port   9200
        HTTP_User elastic
        HTTP_Passwd changeme
        Logstash_Format On
        Logstash_Prefix logs
        Type   _doc
EOF

# Verify logs flowing to Elasticsearch
# In Kibana:
# - Stack Management → Index Patterns
# - Create index pattern: logs-*
# - Discover → Should see recent logs
```

### Create Kibana Dashboards

```bash
# Access Kibana UI and create dashboard
# Dashboard → Create new dashboard

# Add visualizations:
1. Error Count (last 24h)
   - Query: level:ERROR
   - Type: Metric

2. Log Volume Over Time
   - Type: Area chart
   - X-axis: timestamp
   - Y-axis: count

3. Error Rate by Component
   - Query: level:ERROR
   - Type: Pie chart
   - Split by: logger
```

---

## 5. Jaeger Distributed Tracing

### Installation

```bash
# Install Jaeger with Elasticsearch backend
helm repo add jaegertracing https://jaegertracing.github.io/helm-charts
helm install jaeger jaegertracing/jaeger \
  --namespace observability \
  --create-namespace \
  --values - <<EOF
jaeger:
  image:
    tag: latest

storage:
  type: elasticsearch
  elasticsearch:
    host: elasticsearch-master.logging
    port: 9200

ingester:
  enabled: true

agent:
  enabled: true
  ports:
    zipkinThrift:
      containerPort: 5775
      protocol: UDP
EOF

# Access Jaeger UI
kubectl port-forward -n observability svc/jaeger 16686:16686
# Navigate to http://localhost:16686
```

### Configure Application Tracing

```python
# In application code (Python example)
from opentelemetry import trace
from opentelemetry.exporter.jaeger.thrift import JaegerExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

jaeger_exporter = JaegerExporter(
    agent_host_name="jaeger-agent",
    agent_port=6831,
)

trace.set_tracer_provider(TracerProvider())
trace.get_tracer_provider().add_span_processor(
    BatchSpanProcessor(jaeger_exporter)
)

tracer = trace.get_tracer(__name__)

# Use tracer in code
with tracer.start_as_current_span("process_order"):
    with tracer.start_as_current_span("validate_order"):
        # Validation logic
        pass
    
    with tracer.start_as_current_span("execute_order"):
        # Execution logic
        pass
```

### View Traces

```bash
# In Jaeger UI (http://localhost:16686)
# Select service: hope
# View recent traces
# Click on trace to see span details

# Expected spans:
# - api_request (top-level)
#   - validate_input
#   - process_order
#     - check_balance
#     - validate_risk
#     - execute_trade
#   - save_database
#   - send_notification
```

---

## 6. Verification Checklist

### Metrics Collection

```bash
[ ] Prometheus scraping targets
    kubectl port-forward -n monitoring svc/prometheus-operated 9090:9090
    # Status → Targets
    # All targets showing "UP"

[ ] Custom metrics available
    # In Prometheus query bar
    # Query: hope_pnl_total
    # Should return values

[ ] Grafana dashboards displaying
    kubectl port-forward -n monitoring svc/prometheus-grafana 3000:80
    # Trading Dashboard showing current PnL, Win Rate, etc.
```

### Logging

```bash
[ ] Logs flowing to Elasticsearch
    curl http://localhost:9200/logs-*/_search?size=1
    # Should return recent log entries

[ ] Kibana displaying logs
    kubectl port-forward -n logging svc/kibana-kibana 5601:5601
    # Discover → logs-* showing recent logs

[ ] Log format is JSON structured
    # Click on log entry
    # Should show fields: timestamp, level, logger, message, trace_id
```

### Tracing

```bash
[ ] Application spans appearing in Jaeger
    kubectl port-forward -n observability svc/jaeger 16686:16686
    # Service: hope
    # Should show recent traces

[ ] Span details correct
    # Click on trace
    # Should show operation name, duration, error status
    # Child spans showing sub-operations
```

### Alerting

```bash
[ ] Alerts configured and loaded
    kubectl logs -n monitoring deployment/prometheus-operator | grep rules

[ ] AlertManager can send to Slack
    # Test webhook configuration
    # Manual alert should appear in Slack

[ ] Alert rules firing correctly
    # Test by temporarily setting thresholds very low
    # Alert should fire immediately
    # Should see in AlertManager UI
    # Should receive Slack notification
```

---

## 7. Performance Tuning

### Prometheus Storage

```bash
# Adjust retention to balance disk usage
kubectl patch prometheus prometheus-operated -n monitoring \
  -p '{"spec":{"retention":"30d","retentionSize":"50GB"}}'

# Optimize scrape intervals (lower = more storage)
# Global: 15s, Local: 30s, External: 2m

# Check storage usage
kubectl exec -n monitoring prometheus-operated-0 -- \
  du -sh /prometheus
```

### Elasticsearch Optimization

```bash
# Adjust shard count for log indices
curl -X PUT http://localhost:9200/logs-*/_settings \
  -H "Content-Type: application/json" \
  -d '{
    "index": {
      "number_of_shards": 1,
      "number_of_replicas": 1
    }
  }'

# Configure index lifecycle management
# Kibana → Stack Management → Index Lifecycle Policies
```

---

**Last Updated:** 2026-11-25
**Owner:** Observability Team
