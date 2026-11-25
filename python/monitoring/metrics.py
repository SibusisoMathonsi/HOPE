"""Prometheus Metrics system for trading platform observability"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional
import statistics


class MetricType(str, Enum):
    """Enum of metric types supported by Prometheus"""

    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"


@dataclass
class MetricDefinition:
    """Definition of a Prometheus metric"""

    name: str
    metric_type: MetricType
    help_text: str
    labels: List[str] = field(default_factory=list)
    buckets: List[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Validate metric definition"""
        if not self.name:
            raise ValueError("Metric name cannot be empty")
        # Prometheus metric names must match [a-zA-Z_:][a-zA-Z0-9_:]*
        if not self.name[0].isalpha() and self.name[0] not in ("_", ":"):
            raise ValueError(f"Invalid metric name: {self.name}")


@dataclass
class AlertThreshold:
    """Definition of an alert threshold"""

    name: str
    metric: str
    operator: str
    value: float
    severity: str
    duration_seconds: int = 0

    def __post_init__(self) -> None:
        """Validate alert threshold"""
        if self.operator not in (">", "<", ">=", "<=", "==", "!="):
            raise ValueError(f"Invalid operator: {self.operator}")
        if self.severity not in ("INFO", "WARNING", "CRITICAL"):
            raise ValueError(f"Invalid severity: {self.severity}")


@dataclass
class DashboardConfig:
    """Configuration for a Grafana dashboard"""

    name: str
    description: str
    dashboard_type: str
    refresh_interval_seconds: int = 15
    panels: List[Dict[str, Any]] = field(default_factory=list)

    def add_panel(
        self,
        title: str,
        metric: str,
        panel_type: str,
        **kwargs: Any,
    ) -> None:
        """Add a panel to the dashboard"""
        panel = {
            "title": title,
            "metric": metric,
            "type": panel_type,
            **kwargs,
        }
        self.panels.append(panel)


class PrometheusMetrics:
    """Main metrics collection and export system"""

    def __init__(self, service_name: str) -> None:
        """Initialize metrics system

        Args:
            service_name: Name of the service for metric labels
        """
        self.service_name = service_name
        self._metrics: Dict[str, Dict[str, Any]] = {}
        self._alerts: List[AlertThreshold] = []
        self._metric_history: Dict[str, List[Dict[str, Any]]] = {}
        self._metric_values: Dict[str, Dict[str, Any]] = {}

    def register_metric(self, metric_def: MetricDefinition) -> None:
        """Register a metric definition

        Args:
            metric_def: MetricDefinition to register
        """
        self._metrics[metric_def.name] = {
            "definition": metric_def,
            "values": {},
        }
        self._metric_history[metric_def.name] = []
        self._metric_values[metric_def.name] = {}

    def register_alert(self, threshold: AlertThreshold) -> None:
        """Register an alert threshold

        Args:
            threshold: AlertThreshold to register
        """
        self._alerts.append(threshold)

    def _get_metric_key(
        self,
        metric_name: str,
        labels: Optional[Dict[str, str]] = None,
    ) -> str:
        """Generate a unique key for a metric with labels

        Args:
            metric_name: Name of the metric
            labels: Optional label dictionary

        Returns:
            Unique key for the metric
        """
        if not labels:
            return f"{metric_name}:__default__"
        label_str = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        return f"{metric_name}:{label_str}"

    def increment_counter(
        self,
        metric_name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None,
    ) -> None:
        """Increment a counter metric

        Args:
            metric_name: Name of the counter
            value: Amount to increment
            labels: Optional labels dictionary
        """
        if metric_name not in self._metrics:
            raise ValueError(f"Metric {metric_name} not registered")

        metric_def = self._metrics[metric_name]["definition"]
        if metric_def.metric_type != MetricType.COUNTER:
            raise ValueError(f"{metric_name} is not a counter metric")

        key = self._get_metric_key(metric_name, labels)
        current = self._metric_values[metric_name].get(key, 0)
        self._metric_values[metric_name][key] = current + value

        # Record history
        self._metric_history[metric_name].append(
            {
                "value": self._metric_values[metric_name][key],
                "timestamp": datetime.now(),
                "labels": labels or {},
            }
        )

    def set_gauge(
        self,
        metric_name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None,
    ) -> None:
        """Set a gauge metric value

        Args:
            metric_name: Name of the gauge
            value: Value to set
            labels: Optional labels dictionary
        """
        if metric_name not in self._metrics:
            raise ValueError(f"Metric {metric_name} not registered")

        metric_def = self._metrics[metric_name]["definition"]
        if metric_def.metric_type != MetricType.GAUGE:
            raise ValueError(f"{metric_name} is not a gauge metric")

        key = self._get_metric_key(metric_name, labels)
        self._metric_values[metric_name][key] = value

        # Record history
        self._metric_history[metric_name].append(
            {
                "value": value,
                "timestamp": datetime.now(),
                "labels": labels or {},
            }
        )

    def observe_histogram(
        self,
        metric_name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None,
    ) -> None:
        """Record an observation for a histogram metric

        Args:
            metric_name: Name of the histogram
            value: Observation value
            labels: Optional labels dictionary
        """
        if metric_name not in self._metrics:
            raise ValueError(f"Metric {metric_name} not registered")

        metric_def = self._metrics[metric_name]["definition"]
        if metric_def.metric_type != MetricType.HISTOGRAM:
            raise ValueError(f"{metric_name} is not a histogram metric")

        key = self._get_metric_key(metric_name, labels)

        if key not in self._metric_values[metric_name]:
            self._metric_values[metric_name][key] = {
                "observations": [],
                "count": 0,
                "sum": 0.0,
            }

        self._metric_values[metric_name][key]["observations"].append(value)
        self._metric_values[metric_name][key]["count"] += 1
        self._metric_values[metric_name][key]["sum"] += value

        # Record history
        self._metric_history[metric_name].append(
            {
                "value": value,
                "timestamp": datetime.now(),
                "labels": labels or {},
            }
        )

    def get_histogram_stats(
        self,
        metric_name: str,
        labels: Optional[Dict[str, str]] = None,
    ) -> Dict[str, float]:
        """Get statistics for a histogram metric

        Args:
            metric_name: Name of the histogram
            labels: Optional labels dictionary

        Returns:
            Dictionary with count, sum, mean, and percentiles
        """
        if metric_name not in self._metric_values:
            return {}

        key = self._get_metric_key(metric_name, labels)
        metric_data = self._metric_values[metric_name].get(key)

        if metric_data is None:
            return {}

        if not isinstance(metric_data, dict) or "observations" not in metric_data:
            return {}

        observations = metric_data["observations"]
        if not observations:
            return {}

        sorted_obs = sorted(observations)
        mean = statistics.mean(observations)

        def percentile(data: List[float], p: float) -> float:
            """Calculate percentile"""
            idx = int(len(data) * p / 100)
            if idx >= len(data):
                idx = len(data) - 1
            return data[idx]

        return {
            "count": metric_data["count"],
            "sum": metric_data["sum"],
            "mean": mean,
            "p50": percentile(sorted_obs, 50),
            "p95": percentile(sorted_obs, 95),
            "p99": percentile(sorted_obs, 99),
        }

    def get_metric_value(
        self,
        metric_name: str,
        labels: Optional[Dict[str, str]] = None,
    ) -> Any:
        """Get the current value of a metric

        Args:
            metric_name: Name of the metric
            labels: Optional labels dictionary

        Returns:
            Current metric value or None if not found
        """
        if metric_name not in self._metric_values:
            return None

        key = self._get_metric_key(metric_name, labels)
        return self._metric_values[metric_name].get(key)

    def unregister_metric(self, metric_name: str) -> None:
        """Remove a metric from the system

        Args:
            metric_name: Name of the metric to remove
        """
        self._metrics.pop(metric_name, None)
        self._metric_values.pop(metric_name, None)
        self._metric_history.pop(metric_name, None)

    def clear_metrics(self) -> None:
        """Clear all metric values"""
        for metric_name in self._metric_values:
            self._metric_values[metric_name].clear()

    def export_prometheus_format(self) -> str:
        """Export metrics in Prometheus text format

        Returns:
            Prometheus format text
        """
        lines = []

        for metric_name, metric_info in self._metrics.items():
            metric_def = metric_info["definition"]

            # Add HELP and TYPE comments
            lines.append(f"# HELP {metric_name} {metric_def.help_text}")
            lines.append(f"# TYPE {metric_name} {metric_def.metric_type.value}")

            # Add metric values
            metric_values = self._metric_values.get(metric_name, {})
            for key, value in metric_values.items():
                # Parse key to reconstruct labels
                parts = key.split(":", 1)
                labels_str = parts[1] if len(parts) > 1 else ""

                # Build labels string with quoted values
                labels_parts = []
                if labels_str and labels_str != "__default__":
                    for label_pair in labels_str.split(","):
                        if "=" in label_pair:
                            label_name, label_value = label_pair.split("=", 1)
                            labels_parts.append(f'{label_name}="{label_value}"')

                # Add service label
                labels_parts.append(f'service="{self.service_name}"')
                labels_line = ",".join(labels_parts)
                metric_line = f"{metric_name}{{{labels_line}}}"

                # Format value based on metric type
                if isinstance(value, dict) and "count" in value:
                    # Histogram
                    metric_line += f" {value['count']}"
                else:
                    metric_line += f" {value}"

                lines.append(metric_line)

        return "\n".join(lines)

    def check_alerts(self) -> List[Dict[str, Any]]:
        """Check if any alert thresholds are violated

        Returns:
            List of triggered alerts
        """
        triggered = []

        for alert in self._alerts:
            metric_value = self.get_metric_value(alert.metric)
            if metric_value is None:
                continue

            # Handle histogram metrics
            if isinstance(metric_value, dict) and "count" in metric_value:
                metric_value = metric_value["count"]

            # Check threshold condition
            condition_met = False
            if alert.operator == ">":
                condition_met = metric_value > alert.value
            elif alert.operator == "<":
                condition_met = metric_value < alert.value
            elif alert.operator == ">=":
                condition_met = metric_value >= alert.value
            elif alert.operator == "<=":
                condition_met = metric_value <= alert.value
            elif alert.operator == "==":
                condition_met = metric_value == alert.value
            elif alert.operator == "!=":
                condition_met = metric_value != alert.value

            if condition_met:
                triggered.append(
                    {
                        "alert_name": alert.name,
                        "metric": alert.metric,
                        "value": metric_value,
                        "threshold": alert.value,
                        "operator": alert.operator,
                        "severity": alert.severity,
                        "timestamp": datetime.now().isoformat(),
                    }
                )

        return triggered

    def get_all_metrics_summary(self) -> List[Dict[str, Any]]:
        """Get a summary of all registered metrics

        Returns:
            List of metric summaries
        """
        summary = []

        for metric_name, metric_info in self._metrics.items():
            metric_def = metric_info["definition"]
            values = self._metric_values.get(metric_name, {})

            summary.append(
                {
                    "name": metric_name,
                    "type": metric_def.metric_type.value,
                    "help": metric_def.help_text,
                    "labels": metric_def.labels,
                    "value_count": len(values),
                }
            )

        return summary

    def get_metric_cardinality(self, metric_name: str) -> int:
        """Get the cardinality (number of unique label combinations) of a metric

        Args:
            metric_name: Name of the metric

        Returns:
            Number of unique label combinations
        """
        if metric_name not in self._metric_values:
            return 0

        # Count unique label combinations (excluding default)
        values = self._metric_values[metric_name]
        cardinality = sum(1 for key in values if not key.endswith(":__default__"))

        # Add 1 if there's a default value
        if any(key.endswith(":__default__") for key in values):
            cardinality += 1

        return cardinality if cardinality > 0 else len(values)

    def cleanup_old_metrics(self, retention_hours: int = 24) -> None:
        """Remove metrics older than retention period

        Args:
            retention_hours: Hours of data to retain
        """
        cutoff_time = datetime.now() - timedelta(hours=retention_hours)

        for metric_name in self._metric_history:
            self._metric_history[metric_name] = [
                entry
                for entry in self._metric_history[metric_name]
                if entry["timestamp"] > cutoff_time
            ]
