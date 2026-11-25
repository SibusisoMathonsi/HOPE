"""Comprehensive tests for Metrics & Monitoring (Tier 4)"""

import time
from datetime import datetime, timedelta
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest

from monitoring.metrics import (
    PrometheusMetrics,
    MetricType,
    MetricDefinition,
    AlertThreshold,
    DashboardConfig,
)


class TestMetricDefinition:
    """Test MetricDefinition dataclass"""

    def test_create_counter_metric(self):
        """Test creating a counter metric definition"""
        metric = MetricDefinition(
            name="orders_total",
            metric_type=MetricType.COUNTER,
            help_text="Total orders placed",
            labels=["symbol", "side"],
        )
        assert metric.name == "orders_total"
        assert metric.metric_type == MetricType.COUNTER
        assert metric.help_text == "Total orders placed"
        assert metric.labels == ["symbol", "side"]

    def test_create_gauge_metric(self):
        """Test creating a gauge metric definition"""
        metric = MetricDefinition(
            name="current_pnl",
            metric_type=MetricType.GAUGE,
            help_text="Current profit and loss",
            labels=["strategy"],
        )
        assert metric.metric_type == MetricType.GAUGE
        assert len(metric.labels) == 1

    def test_create_histogram_metric(self):
        """Test creating a histogram metric definition"""
        metric = MetricDefinition(
            name="order_latency_seconds",
            metric_type=MetricType.HISTOGRAM,
            help_text="Order execution latency",
            labels=["exchange"],
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0],
        )
        assert metric.metric_type == MetricType.HISTOGRAM
        assert metric.buckets == [0.01, 0.05, 0.1, 0.5, 1.0]

    def test_metric_name_validation(self):
        """Test metric name follows Prometheus naming convention"""
        # Valid names
        valid_names = [
            "orders_total",
            "current_pnl",
            "order_latency_seconds",
            "cpu_usage_percent",
        ]
        for name in valid_names:
            metric = MetricDefinition(
                name=name,
                metric_type=MetricType.COUNTER,
                help_text="Test",
            )
            assert metric.name == name


class TestAlertThreshold:
    """Test AlertThreshold dataclass"""

    def test_create_alert_threshold(self):
        """Test creating an alert threshold"""
        threshold = AlertThreshold(
            name="drawdown_alert",
            metric="max_drawdown",
            operator=">",
            value=0.15,
            severity="CRITICAL",
            duration_seconds=300,
        )
        assert threshold.name == "drawdown_alert"
        assert threshold.metric == "max_drawdown"
        assert threshold.operator == ">"
        assert threshold.value == 0.15
        assert threshold.severity == "CRITICAL"
        assert threshold.duration_seconds == 300

    def test_alert_threshold_operators(self):
        """Test various comparison operators"""
        operators = [">", "<", ">=", "<=", "==", "!="]
        for op in operators:
            threshold = AlertThreshold(
                name="test",
                metric="test_metric",
                operator=op,
                value=10.0,
                severity="WARNING",
            )
            assert threshold.operator == op


class TestPrometheusMetrics:
    """Test PrometheusMetrics class"""

    @pytest.fixture
    def metrics(self) -> PrometheusMetrics:
        """Create a fresh metrics instance"""
        return PrometheusMetrics(service_name="test_service")

    def test_initialization(self, metrics):
        """Test metrics initialization"""
        assert metrics.service_name == "test_service"
        assert isinstance(metrics._metrics, dict)
        assert isinstance(metrics._alerts, list)
        assert isinstance(metrics._metric_history, dict)

    def test_register_metric(self, metrics):
        """Test registering a metric definition"""
        metric_def = MetricDefinition(
            name="test_counter",
            metric_type=MetricType.COUNTER,
            help_text="Test counter",
            labels=["label1"],
        )
        metrics.register_metric(metric_def)
        assert "test_counter" in metrics._metrics

    def test_register_alert(self, metrics):
        """Test registering an alert threshold"""
        threshold = AlertThreshold(
            name="test_alert",
            metric="test_metric",
            operator=">",
            value=10.0,
            severity="WARNING",
        )
        metrics.register_alert(threshold)
        assert len(metrics._alerts) == 1
        assert metrics._alerts[0].name == "test_alert"

    def test_increment_counter(self, metrics):
        """Test incrementing a counter metric"""
        metrics.register_metric(
            MetricDefinition(
                name="requests_total",
                metric_type=MetricType.COUNTER,
                help_text="Total requests",
            )
        )
        metrics.increment_counter("requests_total", 1)
        metrics.increment_counter("requests_total", 2)
        value = metrics.get_metric_value("requests_total")
        assert value == 3

    def test_increment_counter_with_labels(self, metrics):
        """Test incrementing a counter with labels"""
        metrics.register_metric(
            MetricDefinition(
                name="orders_total",
                metric_type=MetricType.COUNTER,
                help_text="Total orders",
                labels=["symbol", "side"],
            )
        )
        metrics.increment_counter(
            "orders_total", 1, {"symbol": "BTCUSD", "side": "buy"}
        )
        metrics.increment_counter(
            "orders_total", 1, {"symbol": "ETHUSD", "side": "sell"}
        )
        value_btc = metrics.get_metric_value(
            "orders_total", {"symbol": "BTCUSD", "side": "buy"}
        )
        value_eth = metrics.get_metric_value(
            "orders_total", {"symbol": "ETHUSD", "side": "sell"}
        )
        assert value_btc == 1
        assert value_eth == 1

    def test_set_gauge(self, metrics):
        """Test setting a gauge metric"""
        metrics.register_metric(
            MetricDefinition(
                name="current_pnl",
                metric_type=MetricType.GAUGE,
                help_text="Current PnL",
            )
        )
        metrics.set_gauge("current_pnl", 1000.50)
        value = metrics.get_metric_value("current_pnl")
        assert value == 1000.50

    def test_set_gauge_overwrites(self, metrics):
        """Test that setting a gauge overwrites previous value"""
        metrics.register_metric(
            MetricDefinition(
                name="current_pnl",
                metric_type=MetricType.GAUGE,
                help_text="Current PnL",
            )
        )
        metrics.set_gauge("current_pnl", 100.0)
        metrics.set_gauge("current_pnl", 200.0)
        value = metrics.get_metric_value("current_pnl")
        assert value == 200.0

    def test_observe_histogram(self, metrics):
        """Test observing a histogram metric"""
        metrics.register_metric(
            MetricDefinition(
                name="order_latency_seconds",
                metric_type=MetricType.HISTOGRAM,
                help_text="Order latency",
            )
        )
        metrics.observe_histogram("order_latency_seconds", 0.05)
        metrics.observe_histogram("order_latency_seconds", 0.10)
        metrics.observe_histogram("order_latency_seconds", 0.08)
        
        stats = metrics.get_histogram_stats("order_latency_seconds")
        assert stats["count"] == 3
        assert stats["sum"] == pytest.approx(0.23, abs=0.001)
        assert stats["mean"] == pytest.approx(0.0767, abs=0.001)

    def test_histogram_percentiles(self, metrics):
        """Test histogram percentile calculations"""
        metrics.register_metric(
            MetricDefinition(
                name="latency",
                metric_type=MetricType.HISTOGRAM,
                help_text="Latency",
            )
        )
        # Add 100 observations
        for i in range(1, 101):
            metrics.observe_histogram("latency", i / 1000.0)
        
        stats = metrics.get_histogram_stats("latency")
        assert stats["count"] == 100
        assert "p50" in stats
        assert "p95" in stats
        assert "p99" in stats
        assert stats["p50"] <= stats["p95"] <= stats["p99"]

    def test_metric_persistence(self, metrics):
        """Test that metrics maintain values across calls"""
        metrics.register_metric(
            MetricDefinition(
                name="persistent_counter",
                metric_type=MetricType.COUNTER,
                help_text="Persistent counter",
            )
        )
        metrics.increment_counter("persistent_counter", 5)
        time.sleep(0.01)
        value1 = metrics.get_metric_value("persistent_counter")
        metrics.increment_counter("persistent_counter", 3)
        time.sleep(0.01)
        value2 = metrics.get_metric_value("persistent_counter")
        
        assert value1 == 5
        assert value2 == 8

    def test_unregister_metric(self, metrics):
        """Test unregistering a metric"""
        metrics.register_metric(
            MetricDefinition(
                name="temp_metric",
                metric_type=MetricType.COUNTER,
                help_text="Temporary",
            )
        )
        assert "temp_metric" in metrics._metrics
        metrics.unregister_metric("temp_metric")
        assert "temp_metric" not in metrics._metrics

    def test_get_nonexistent_metric(self, metrics):
        """Test getting a metric that doesn't exist"""
        value = metrics.get_metric_value("nonexistent")
        assert value is None

    def test_prometheus_format_output(self, metrics):
        """Test Prometheus text format output"""
        metrics.register_metric(
            MetricDefinition(
                name="test_counter",
                metric_type=MetricType.COUNTER,
                help_text="Test counter metric",
            )
        )
        metrics.increment_counter("test_counter", 5)
        
        prometheus_text = metrics.export_prometheus_format()
        assert "# HELP test_counter" in prometheus_text
        assert "# TYPE test_counter counter" in prometheus_text
        assert "test_counter{service" in prometheus_text
        assert " 5" in prometheus_text

    def test_prometheus_format_with_labels(self, metrics):
        """Test Prometheus format with labeled metrics"""
        metrics.register_metric(
            MetricDefinition(
                name="labeled_metric",
                metric_type=MetricType.GAUGE,
                help_text="Labeled metric",
                labels=["region", "type"],
            )
        )
        metrics.set_gauge(
            "labeled_metric",
            100.0,
            {"region": "us-east-1", "type": "cpu"},
        )
        metrics.set_gauge(
            "labeled_metric",
            85.0,
            {"region": "us-west-2", "type": "memory"},
        )
        
        prometheus_text = metrics.export_prometheus_format()
        assert 'region="us-east-1"' in prometheus_text
        assert 'region="us-west-2"' in prometheus_text
        assert 'type="cpu"' in prometheus_text
        assert 'type="memory"' in prometheus_text

    def test_check_alerts_no_violations(self, metrics):
        """Test alert checking when no thresholds are violated"""
        metrics.register_metric(
            MetricDefinition(
                name="test_metric",
                metric_type=MetricType.GAUGE,
                help_text="Test metric",
            )
        )
        metrics.register_alert(
            AlertThreshold(
                name="test_alert",
                metric="test_metric",
                operator=">",
                value=100.0,
                severity="CRITICAL",
            )
        )
        metrics.set_gauge("test_metric", 50.0)
        
        triggered_alerts = metrics.check_alerts()
        assert len(triggered_alerts) == 0

    def test_check_alerts_with_violations(self, metrics):
        """Test alert checking when thresholds are violated"""
        metrics.register_metric(
            MetricDefinition(
                name="test_metric",
                metric_type=MetricType.GAUGE,
                help_text="Test metric",
            )
        )
        metrics.register_alert(
            AlertThreshold(
                name="test_alert",
                metric="test_metric",
                operator=">",
                value=100.0,
                severity="CRITICAL",
            )
        )
        metrics.set_gauge("test_metric", 150.0)
        
        triggered_alerts = metrics.check_alerts()
        assert len(triggered_alerts) == 1
        assert triggered_alerts[0]["alert_name"] == "test_alert"
        assert triggered_alerts[0]["severity"] == "CRITICAL"

    def test_alert_operators_greater_than(self, metrics):
        """Test > operator in alerts"""
        metrics.register_metric(
            MetricDefinition(
                name="metric",
                metric_type=MetricType.GAUGE,
                help_text="Metric",
            )
        )
        metrics.register_alert(
            AlertThreshold(
                name="alert",
                metric="metric",
                operator=">",
                value=10.0,
                severity="WARNING",
            )
        )
        
        metrics.set_gauge("metric", 5.0)
        assert len(metrics.check_alerts()) == 0
        
        metrics.set_gauge("metric", 15.0)
        assert len(metrics.check_alerts()) == 1

    def test_alert_operators_less_than(self, metrics):
        """Test < operator in alerts"""
        metrics.register_metric(
            MetricDefinition(
                name="metric",
                metric_type=MetricType.GAUGE,
                help_text="Metric",
            )
        )
        metrics.register_alert(
            AlertThreshold(
                name="alert",
                metric="metric",
                operator="<",
                value=10.0,
                severity="WARNING",
            )
        )
        
        metrics.set_gauge("metric", 15.0)
        assert len(metrics.check_alerts()) == 0
        
        metrics.set_gauge("metric", 5.0)
        assert len(metrics.check_alerts()) == 1

    def test_alert_operators_equality(self, metrics):
        """Test == operator in alerts"""
        metrics.register_metric(
            MetricDefinition(
                name="metric",
                metric_type=MetricType.GAUGE,
                help_text="Metric",
            )
        )
        metrics.register_alert(
            AlertThreshold(
                name="alert",
                metric="metric",
                operator="==",
                value=10.0,
                severity="WARNING",
            )
        )
        
        metrics.set_gauge("metric", 5.0)
        assert len(metrics.check_alerts()) == 0
        
        metrics.set_gauge("metric", 10.0)
        assert len(metrics.check_alerts()) == 1

    def test_clear_metrics(self, metrics):
        """Test clearing all metrics"""
        metrics.register_metric(
            MetricDefinition(
                name="metric1",
                metric_type=MetricType.COUNTER,
                help_text="Metric 1",
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="metric2",
                metric_type=MetricType.GAUGE,
                help_text="Metric 2",
            )
        )
        metrics.increment_counter("metric1", 10)
        metrics.set_gauge("metric2", 20)
        
        metrics.clear_metrics()
        assert metrics.get_metric_value("metric1") is None
        assert metrics.get_metric_value("metric2") is None

    def test_get_all_metrics_summary(self, metrics):
        """Test getting summary of all metrics"""
        metrics.register_metric(
            MetricDefinition(
                name="counter1",
                metric_type=MetricType.COUNTER,
                help_text="Counter",
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="gauge1",
                metric_type=MetricType.GAUGE,
                help_text="Gauge",
            )
        )
        metrics.increment_counter("counter1", 5)
        metrics.set_gauge("gauge1", 42.0)
        
        summary = metrics.get_all_metrics_summary()
        assert len(summary) >= 2
        assert any(m["name"] == "counter1" for m in summary)
        assert any(m["name"] == "gauge1" for m in summary)

    def test_metric_cardinality_control(self, metrics):
        """Test that metric cardinality is controlled"""
        metrics.register_metric(
            MetricDefinition(
                name="high_cardinality_metric",
                metric_type=MetricType.GAUGE,
                help_text="High cardinality",
                labels=["user_id"],
            )
        )
        # Add many unique label combinations
        for i in range(100):
            metrics.set_gauge(
                "high_cardinality_metric",
                float(i),
                {"user_id": f"user_{i}"},
            )
        
        # Cardinality should not exceed reasonable limits
        cardinality = metrics.get_metric_cardinality("high_cardinality_metric")
        assert cardinality == 100

    def test_metric_retention_policy(self, metrics):
        """Test metric retention time windows"""
        metrics.register_metric(
            MetricDefinition(
                name="retention_metric",
                metric_type=MetricType.GAUGE,
                help_text="Retention metric",
            )
        )
        metrics.set_gauge("retention_metric", 10.0)
        metrics._metric_history["retention_metric"] = [
            {
                "value": 10.0,
                "timestamp": datetime.now() - timedelta(hours=25),
            }
        ]
        
        # Cleanup old metrics (older than 24 hours)
        metrics.cleanup_old_metrics(retention_hours=24)
        
        # Metric from 25 hours ago should be removed
        history = metrics._metric_history.get("retention_metric", [])
        assert all(item["timestamp"] > datetime.now() - timedelta(hours=24) for item in history)


class TestDashboardConfig:
    """Test DashboardConfig class"""

    def test_create_dashboard_config(self):
        """Test creating a dashboard configuration"""
        config = DashboardConfig(
            name="trading_dashboard",
            description="Trading performance metrics",
            dashboard_type="trading",
            refresh_interval_seconds=15,
        )
        assert config.name == "trading_dashboard"
        assert config.dashboard_type == "trading"
        assert config.refresh_interval_seconds == 15

    def test_add_panel_to_dashboard(self):
        """Test adding panels to dashboard"""
        config = DashboardConfig(
            name="dashboard",
            description="Dashboard",
            dashboard_type="trading",
        )
        config.add_panel(
            title="PnL",
            metric="current_pnl",
            panel_type="graph",
        )
        config.add_panel(
            title="Equity Curve",
            metric="cumulative_pnl",
            panel_type="timeseries",
        )
        
        assert len(config.panels) == 2

    def test_dashboard_types(self):
        """Test various dashboard types"""
        dashboard_types = ["trading", "system", "risk", "performance"]
        for dashboard_type in dashboard_types:
            config = DashboardConfig(
                name=f"{dashboard_type}_dashboard",
                description=f"{dashboard_type} dashboard",
                dashboard_type=dashboard_type,
            )
            assert config.dashboard_type == dashboard_type


class TestTradingMetrics:
    """Test trading-specific metrics"""

    @pytest.fixture
    def trading_metrics(self) -> PrometheusMetrics:
        """Create metrics with trading-specific definitions"""
        metrics = PrometheusMetrics(service_name="trading_system")
        
        # Register trading metrics
        metrics.register_metric(
            MetricDefinition(
                name="pnl_total",
                metric_type=MetricType.GAUGE,
                help_text="Total profit and loss",
                labels=["strategy"],
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="roi_percent",
                metric_type=MetricType.GAUGE,
                help_text="Return on investment percentage",
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="sharpe_ratio",
                metric_type=MetricType.GAUGE,
                help_text="Sharpe ratio",
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="win_rate_percent",
                metric_type=MetricType.GAUGE,
                help_text="Win rate percentage",
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="max_drawdown_percent",
                metric_type=MetricType.GAUGE,
                help_text="Maximum drawdown percentage",
            )
        )
        
        return metrics

    def test_pnl_tracking(self, trading_metrics):
        """Test PnL tracking"""
        trading_metrics.set_gauge("pnl_total", 1000.50, {"strategy": "momentum"})
        pnl = trading_metrics.get_metric_value(
            "pnl_total", {"strategy": "momentum"}
        )
        assert pnl == 1000.50

    def test_roi_calculation(self, trading_metrics):
        """Test ROI metric"""
        trading_metrics.set_gauge("roi_percent", 15.5)
        roi = trading_metrics.get_metric_value("roi_percent")
        assert roi == 15.5

    def test_sharpe_ratio_tracking(self, trading_metrics):
        """Test Sharpe ratio metric"""
        trading_metrics.set_gauge("sharpe_ratio", 1.85)
        sharpe = trading_metrics.get_metric_value("sharpe_ratio")
        assert sharpe == 1.85

    def test_win_rate_tracking(self, trading_metrics):
        """Test win rate metric"""
        trading_metrics.set_gauge("win_rate_percent", 65.0)
        win_rate = trading_metrics.get_metric_value("win_rate_percent")
        assert win_rate == 65.0

    def test_drawdown_tracking(self, trading_metrics):
        """Test drawdown metric"""
        trading_metrics.set_gauge("max_drawdown_percent", 12.5)
        drawdown = trading_metrics.get_metric_value("max_drawdown_percent")
        assert drawdown == 12.5


class TestSystemMetrics:
    """Test system-specific metrics"""

    @pytest.fixture
    def system_metrics(self) -> PrometheusMetrics:
        """Create metrics with system-specific definitions"""
        metrics = PrometheusMetrics(service_name="system_monitor")
        
        # Register system metrics
        metrics.register_metric(
            MetricDefinition(
                name="cpu_usage_percent",
                metric_type=MetricType.GAUGE,
                help_text="CPU usage percentage",
                labels=["host"],
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="memory_usage_percent",
                metric_type=MetricType.GAUGE,
                help_text="Memory usage percentage",
                labels=["host"],
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="disk_usage_percent",
                metric_type=MetricType.GAUGE,
                help_text="Disk usage percentage",
                labels=["host", "mount_point"],
            )
        )
        
        return metrics

    def test_cpu_metrics(self, system_metrics):
        """Test CPU metrics"""
        system_metrics.set_gauge("cpu_usage_percent", 45.5, {"host": "server1"})
        cpu = system_metrics.get_metric_value(
            "cpu_usage_percent", {"host": "server1"}
        )
        assert cpu == 45.5

    def test_memory_metrics(self, system_metrics):
        """Test memory metrics"""
        system_metrics.set_gauge(
            "memory_usage_percent", 72.0, {"host": "server1"}
        )
        memory = system_metrics.get_metric_value(
            "memory_usage_percent", {"host": "server1"}
        )
        assert memory == 72.0

    def test_disk_metrics(self, system_metrics):
        """Test disk metrics"""
        system_metrics.set_gauge(
            "disk_usage_percent",
            85.0,
            {"host": "server1", "mount_point": "/"},
        )
        disk = system_metrics.get_metric_value(
            "disk_usage_percent",
            {"host": "server1", "mount_point": "/"},
        )
        assert disk == 85.0


class TestAPIMetrics:
    """Test API-specific metrics"""

    @pytest.fixture
    def api_metrics(self) -> PrometheusMetrics:
        """Create metrics with API-specific definitions"""
        metrics = PrometheusMetrics(service_name="api_server")
        
        # Register API metrics
        metrics.register_metric(
            MetricDefinition(
                name="request_latency_seconds",
                metric_type=MetricType.HISTOGRAM,
                help_text="Request latency",
                labels=["endpoint", "method"],
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="requests_total",
                metric_type=MetricType.COUNTER,
                help_text="Total requests",
                labels=["endpoint", "status_code"],
            )
        )
        metrics.register_metric(
            MetricDefinition(
                name="request_errors_total",
                metric_type=MetricType.COUNTER,
                help_text="Total request errors",
                labels=["endpoint", "error_type"],
            )
        )
        
        return metrics

    def test_latency_tracking(self, api_metrics):
        """Test API latency tracking"""
        api_metrics.observe_histogram(
            "request_latency_seconds",
            0.045,
            {"endpoint": "/api/orders", "method": "POST"},
        )
        api_metrics.observe_histogram(
            "request_latency_seconds",
            0.052,
            {"endpoint": "/api/orders", "method": "POST"},
        )
        
        # Verify observations were recorded
        stats = api_metrics.get_histogram_stats(
            "request_latency_seconds",
            {"endpoint": "/api/orders", "method": "POST"},
        )
        assert stats["count"] == 2

    def test_request_counting(self, api_metrics):
        """Test request counting"""
        api_metrics.increment_counter(
            "requests_total",
            1,
            {"endpoint": "/api/orders", "status_code": "200"},
        )
        api_metrics.increment_counter(
            "requests_total",
            1,
            {"endpoint": "/api/orders", "status_code": "200"},
        )
        api_metrics.increment_counter(
            "requests_total",
            1,
            {"endpoint": "/api/orders", "status_code": "400"},
        )
        
        success_count = api_metrics.get_metric_value(
            "requests_total",
            {"endpoint": "/api/orders", "status_code": "200"},
        )
        error_count = api_metrics.get_metric_value(
            "requests_total",
            {"endpoint": "/api/orders", "status_code": "400"},
        )
        
        assert success_count == 2
        assert error_count == 1

    def test_error_tracking(self, api_metrics):
        """Test error tracking"""
        api_metrics.increment_counter(
            "request_errors_total",
            1,
            {"endpoint": "/api/orders", "error_type": "timeout"},
        )
        api_metrics.increment_counter(
            "request_errors_total",
            1,
            {"endpoint": "/api/orders", "error_type": "timeout"},
        )
        api_metrics.increment_counter(
            "request_errors_total",
            1,
            {"endpoint": "/api/orders", "error_type": "auth_failure"},
        )
        
        timeout_errors = api_metrics.get_metric_value(
            "request_errors_total",
            {"endpoint": "/api/orders", "error_type": "timeout"},
        )
        auth_errors = api_metrics.get_metric_value(
            "request_errors_total",
            {"endpoint": "/api/orders", "error_type": "auth_failure"},
        )
        
        assert timeout_errors == 2
        assert auth_errors == 1
