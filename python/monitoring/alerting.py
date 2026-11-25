"""Alert management, PagerDuty and Slack integrations"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional

try:
    import requests
except ImportError:
    requests = None  # type: ignore


class AlertSeverity(str, Enum):
    """Alert severity levels"""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"

    @property
    def value_int(self) -> int:
        """Get numeric value for comparison"""
        values = {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 2,
            AlertSeverity.CRITICAL: 3,
        }
        return values[self]


class AlertStatus(str, Enum):
    """Alert status values"""

    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    SUPPRESSED = "suppressed"


@dataclass
class AlertCondition:
    """Definition of an alert condition"""

    name: str
    metric: str
    operator: str
    threshold: float
    severity: AlertSeverity
    duration_seconds: int = 0
    throttle_seconds: int = 60
    enabled: bool = True
    routing_rule: Optional[str] = None

    def __post_init__(self) -> None:
        """Validate condition"""
        if self.operator not in (">", "<", ">=", "<=", "==", "!="):
            raise ValueError(f"Invalid operator: {self.operator}")


@dataclass
class AlertEvent:
    """An alert event triggered by a condition"""

    alert_id: str
    condition_name: str
    metric: str
    value: float
    threshold: float
    severity: AlertSeverity
    message: str
    status: AlertStatus = AlertStatus.ACTIVE
    triggered_at: datetime = field(default_factory=datetime.now)
    acknowledged_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    resolved_at: Optional[datetime] = None

    def acknowledge(self, user_id: str) -> None:
        """Acknowledge the alert

        Args:
            user_id: ID of user acknowledging
        """
        self.status = AlertStatus.ACKNOWLEDGED
        self.acknowledged_at = datetime.now()
        self.acknowledged_by = user_id

    def resolve(self) -> None:
        """Resolve the alert"""
        self.status = AlertStatus.RESOLVED
        self.resolved_at = datetime.now()


class AlertManager:
    """Manages alert conditions and events"""

    def __init__(self) -> None:
        """Initialize alert manager"""
        self.conditions: Dict[str, AlertCondition] = {}
        self.active_alerts: Dict[str, AlertEvent] = {}
        self.alert_history: List[AlertEvent] = []
        self._last_trigger_time: Dict[str, datetime] = {}

    def register_condition(self, condition: AlertCondition) -> None:
        """Register an alert condition

        Args:
            condition: AlertCondition to register
        """
        self.conditions[condition.name] = condition

    def check_condition(
        self,
        condition_name: str,
        value: float,
    ) -> Optional[AlertEvent]:
        """Check if a condition is violated

        Args:
            condition_name: Name of condition to check
            value: Metric value to check

        Returns:
            AlertEvent if condition violated, None otherwise
        """
        if condition_name not in self.conditions:
            return None

        condition = self.conditions[condition_name]

        if not condition.enabled:
            return None

        # Check throttling
        last_trigger = self._last_trigger_time.get(condition_name)
        if last_trigger:
            time_since = (datetime.now() - last_trigger).total_seconds()
            if time_since < condition.throttle_seconds:
                return None

        # Check if value violates threshold
        condition_met = False
        if condition.operator == ">":
            condition_met = value > condition.threshold
        elif condition.operator == "<":
            condition_met = value < condition.threshold
        elif condition.operator == ">=":
            condition_met = value >= condition.threshold
        elif condition.operator == "<=":
            condition_met = value <= condition.threshold
        elif condition.operator == "==":
            condition_met = value == condition.threshold
        elif condition.operator == "!=":
            condition_met = value != condition.threshold

        if not condition_met:
            return None

        # Check for existing active alert (deduplication)
        for alert in self.active_alerts.values():
            if alert.condition_name == condition_name:
                return None

        # Create new alert
        alert_id = str(uuid.uuid4())
        event = AlertEvent(
            alert_id=alert_id,
            condition_name=condition_name,
            metric=condition.metric,
            value=value,
            threshold=condition.threshold,
            severity=condition.severity,
            message=f"Alert: {condition_name} - {condition.metric}={value}",
        )

        self.active_alerts[alert_id] = event
        self._last_trigger_time[condition_name] = datetime.now()

        return event

    def acknowledge_alert(self, alert_id: str, user_id: str) -> None:
        """Acknowledge an alert

        Args:
            alert_id: ID of alert to acknowledge
            user_id: User ID acknowledging
        """
        if alert_id in self.active_alerts:
            self.active_alerts[alert_id].acknowledge(user_id)

    def resolve_alert(self, alert_id: str) -> None:
        """Resolve an alert

        Args:
            alert_id: ID of alert to resolve
        """
        if alert_id in self.active_alerts:
            alert = self.active_alerts[alert_id]
            alert.resolve()
            # Move to history
            self.alert_history.append(alert)
            del self.active_alerts[alert_id]

    def get_alert(self, alert_id: str) -> Optional[AlertEvent]:
        """Get an alert by ID

        Args:
            alert_id: Alert ID

        Returns:
            AlertEvent or None
        """
        return self.active_alerts.get(alert_id)

    def get_active_alerts(self) -> List[AlertEvent]:
        """Get all active alerts

        Returns:
            List of active alerts
        """
        return list(self.active_alerts.values())

    def get_alerts_by_severity(
        self,
        severity: AlertSeverity,
    ) -> List[AlertEvent]:
        """Get alerts filtered by severity

        Args:
            severity: Severity level to filter by

        Returns:
            List of alerts at that severity
        """
        return [
            alert for alert in self.active_alerts.values() if alert.severity == severity
        ]


class PagerDutyClient:
    """PagerDuty integration client"""

    def __init__(self, api_key: str) -> None:
        """Initialize PagerDuty client

        Args:
            api_key: PagerDuty API key
        """
        self.api_key = api_key
        self.base_url = "https://api.pagerduty.com"

    def create_incident(
        self,
        title: str,
        description: str,
        severity: str,
        service_id: str,
        urgency: str = "high",
    ) -> Optional[str]:
        """Create a PagerDuty incident

        Args:
            title: Incident title
            description: Incident description
            severity: Incident severity
            service_id: Service ID
            urgency: Incident urgency

        Returns:
            Incident ID or None
        """
        if not requests:
            return None

        headers = {
            "Authorization": f"Token token={self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "incident": {
                "type": "incident",
                "title": title,
                "description": description,
                "service": {"id": service_id, "type": "service_reference"},
                "urgency": urgency,
            }
        }

        try:
            response = requests.post(
                f"{self.base_url}/incidents",
                json=payload,
                headers=headers,
                timeout=10,
            )
            if response.status_code == 201:
                return response.json().get("incident", {}).get("id")
        except Exception:
            pass

        return None

    def resolve_incident(self, incident_id: str) -> bool:
        """Resolve a PagerDuty incident

        Args:
            incident_id: Incident ID

        Returns:
            True if successful
        """
        if not requests:
            return False

        headers = {
            "Authorization": f"Token token={self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "incident": {
                "type": "incident_reference",
                "status": "resolved",
            }
        }

        try:
            response = requests.put(
                f"{self.base_url}/incidents/{incident_id}",
                json=payload,
                headers=headers,
                timeout=10,
            )
            return response.status_code == 200
        except Exception:
            return False

    def acknowledge_incident(
        self,
        incident_id: str,
        user_email: str,
    ) -> bool:
        """Acknowledge a PagerDuty incident

        Args:
            incident_id: Incident ID
            user_email: User email

        Returns:
            True if successful
        """
        if not requests:
            return False

        headers = {
            "Authorization": f"Token token={self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "incident": {
                "type": "incident_reference",
                "status": "acknowledged",
            }
        }

        try:
            response = requests.put(
                f"{self.base_url}/incidents/{incident_id}",
                json=payload,
                headers=headers,
                timeout=10,
            )
            return response.status_code == 200
        except Exception:
            return False

    def escalate_incident(
        self,
        incident_id: str,
        escalation_policy_id: str,
    ) -> bool:
        """Escalate a PagerDuty incident

        Args:
            incident_id: Incident ID
            escalation_policy_id: Escalation policy ID

        Returns:
            True if successful
        """
        if not requests:
            return False

        headers = {
            "Authorization": f"Token token={self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "incident": {
                "escalation_policy": {
                    "id": escalation_policy_id,
                    "type": "escalation_policy_reference",
                }
            }
        }

        try:
            response = requests.put(
                f"{self.base_url}/incidents/{incident_id}",
                json=payload,
                headers=headers,
                timeout=10,
            )
            return response.status_code == 200
        except Exception:
            return False


class SlackClient:
    """Slack integration client"""

    def __init__(self, webhook_url: str) -> None:
        """Initialize Slack client

        Args:
            webhook_url: Slack webhook URL
        """
        self.webhook_url = webhook_url

    def _get_color_for_severity(self, severity: str) -> str:
        """Get color for severity level

        Args:
            severity: Severity level

        Returns:
            Hex color code
        """
        colors = {
            "info": "#36A64F",
            "warning": "#FF9900",
            "critical": "#FF0000",
        }
        return colors.get(severity, "#808080")

    def send_alert(
        self,
        title: str,
        description: str,
        severity: str,
        channel: str,
        timestamp: Optional[datetime] = None,
    ) -> bool:
        """Send an alert to Slack

        Args:
            title: Alert title
            description: Alert description
            severity: Alert severity
            channel: Slack channel
            timestamp: Optional timestamp

        Returns:
            True if successful
        """
        if not requests:
            return False

        timestamp = timestamp or datetime.now()

        payload = {
            "channel": channel,
            "attachments": [
                {
                    "color": self._get_color_for_severity(severity),
                    "title": title,
                    "text": description,
                    "ts": int(timestamp.timestamp()),
                    "fields": [
                        {
                            "title": "Severity",
                            "value": severity.upper(),
                            "short": True,
                        },
                        {
                            "title": "Timestamp",
                            "value": timestamp.isoformat(),
                            "short": True,
                        },
                    ],
                }
            ],
        }

        try:
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=10,
            )
            return response.status_code == 200
        except Exception:
            return False
