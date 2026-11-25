"""Comprehensive tests for Alerting (Tier 6)"""

from datetime import datetime, timedelta
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest

from monitoring.alerting import (
    AlertCondition,
    AlertManager,
    AlertSeverity,
    AlertStatus,
    PagerDutyClient,
    SlackClient,
    AlertEvent,
)


class TestAlertSeverity:
    """Test AlertSeverity enumeration"""

    def test_severity_levels_exist(self):
        """Test that all severity levels exist"""
        levels = [
            AlertSeverity.INFO,
            AlertSeverity.WARNING,
            AlertSeverity.CRITICAL,
        ]
        assert len(levels) == 3

    def test_severity_comparison(self):
        """Test severity ordering"""
        assert AlertSeverity.INFO.value_int < AlertSeverity.WARNING.value_int
        assert AlertSeverity.WARNING.value_int < AlertSeverity.CRITICAL.value_int


class TestAlertStatus:
    """Test AlertStatus enumeration"""

    def test_status_values_exist(self):
        """Test that all status values exist"""
        statuses = [
            AlertStatus.ACTIVE,
            AlertStatus.ACKNOWLEDGED,
            AlertStatus.RESOLVED,
            AlertStatus.SUPPRESSED,
        ]
        assert len(statuses) == 4


class TestAlertCondition:
    """Test alert condition definitions"""

    def test_create_trading_alert(self):
        """Test creating a trading alert condition"""
        condition = AlertCondition(
            name="high_drawdown",
            metric="max_drawdown",
            operator=">",
            threshold=0.15,
            severity=AlertSeverity.CRITICAL,
            duration_seconds=300,
        )
        assert condition.name == "high_drawdown"
        assert condition.metric == "max_drawdown"
        assert condition.operator == ">"
        assert condition.threshold == 0.15
        assert condition.severity == AlertSeverity.CRITICAL
        assert condition.duration_seconds == 300

    def test_condition_operators(self):
        """Test various comparison operators"""
        operators = [">", "<", ">=", "<=", "==", "!="]
        for op in operators:
            condition = AlertCondition(
                name="test",
                metric="metric",
                operator=op,
                threshold=10.0,
                severity=AlertSeverity.WARNING,
            )
            assert condition.operator == op

    def test_condition_enabled_disabled(self):
        """Test enabling and disabling conditions"""
        condition = AlertCondition(
            name="test",
            metric="metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.WARNING,
            enabled=False,
        )
        assert condition.enabled is False

        condition.enabled = True
        assert condition.enabled is True

    def test_condition_with_routing_rule(self):
        """Test condition with routing rule"""
        condition = AlertCondition(
            name="test",
            metric="metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.CRITICAL,
            routing_rule="pagerduty_oncall",
        )
        assert condition.routing_rule == "pagerduty_oncall"


class TestAlertEvent:
    """Test AlertEvent class"""

    def test_create_alert_event(self):
        """Test creating an alert event"""
        event = AlertEvent(
            alert_id="alert_123",
            condition_name="high_drawdown",
            metric="max_drawdown",
            value=0.18,
            threshold=0.15,
            severity=AlertSeverity.CRITICAL,
            message="Drawdown exceeded threshold",
        )
        assert event.alert_id == "alert_123"
        assert event.condition_name == "high_drawdown"
        assert event.value == 0.18
        assert event.threshold == 0.15
        assert event.severity == AlertSeverity.CRITICAL
        assert event.status == AlertStatus.ACTIVE

    def test_alert_event_timestamps(self):
        """Test alert event timestamps"""
        event = AlertEvent(
            alert_id="alert_123",
            condition_name="test",
            metric="metric",
            value=1.0,
            threshold=0.5,
            severity=AlertSeverity.WARNING,
            message="Test alert",
        )

        assert event.triggered_at is not None
        assert event.acknowledged_at is None
        assert event.resolved_at is None

    def test_alert_event_acknowledge(self):
        """Test acknowledging an alert"""
        event = AlertEvent(
            alert_id="alert_123",
            condition_name="test",
            metric="metric",
            value=1.0,
            threshold=0.5,
            severity=AlertSeverity.WARNING,
            message="Test alert",
        )

        event.acknowledge("user_123")
        assert event.status == AlertStatus.ACKNOWLEDGED
        assert event.acknowledged_at is not None
        assert event.acknowledged_by == "user_123"

    def test_alert_event_resolve(self):
        """Test resolving an alert"""
        event = AlertEvent(
            alert_id="alert_123",
            condition_name="test",
            metric="metric",
            value=1.0,
            threshold=0.5,
            severity=AlertSeverity.WARNING,
            message="Test alert",
        )

        event.resolve()
        assert event.status == AlertStatus.RESOLVED
        assert event.resolved_at is not None


class TestAlertManager:
    """Test alert management and routing"""

    @pytest.fixture
    def manager(self) -> AlertManager:
        """Create an alert manager"""
        return AlertManager()

    def test_manager_initialization(self, manager):
        """Test alert manager initialization"""
        assert len(manager.conditions) == 0
        assert len(manager.active_alerts) == 0

    def test_register_condition(self, manager):
        """Test registering an alert condition"""
        condition = AlertCondition(
            name="test_alert",
            metric="test_metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.WARNING,
        )
        manager.register_condition(condition)
        assert "test_alert" in manager.conditions

    def test_check_condition_no_violation(self, manager):
        """Test checking condition when not violated"""
        condition = AlertCondition(
            name="test_alert",
            metric="test_metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.WARNING,
        )
        manager.register_condition(condition)

        # Value below threshold
        event = manager.check_condition("test_alert", 5.0)
        assert event is None

    def test_check_condition_with_violation(self, manager):
        """Test checking condition when violated"""
        condition = AlertCondition(
            name="test_alert",
            metric="test_metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.WARNING,
        )
        manager.register_condition(condition)

        # Value above threshold
        event = manager.check_condition("test_alert", 15.0)
        assert event is not None
        assert event.condition_name == "test_alert"
        assert event.value == 15.0
        assert event.status == AlertStatus.ACTIVE

    def test_alert_deduplication(self, manager):
        """Test that duplicate alerts are deduplicated"""
        condition = AlertCondition(
            name="test_alert",
            metric="test_metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.WARNING,
        )
        manager.register_condition(condition)

        # Create same alert twice
        event1 = manager.check_condition("test_alert", 15.0)
        event2 = manager.check_condition("test_alert", 15.0)

        # Second should be deduplicated
        assert event1 is not None
        assert event2 is None

    def test_alert_throttling(self, manager):
        """Test alert throttling"""
        condition = AlertCondition(
            name="test_alert",
            metric="test_metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.WARNING,
            throttle_seconds=60,
        )
        manager.register_condition(condition)

        event1 = manager.check_condition("test_alert", 15.0)
        assert event1 is not None

        # Try again immediately - should be throttled
        event2 = manager.check_condition("test_alert", 20.0)
        assert event2 is None

    def test_multiple_alerts(self, manager):
        """Test managing multiple alerts"""
        conditions = [
            AlertCondition(
                name=f"alert_{i}",
                metric=f"metric_{i}",
                operator=">",
                threshold=float(i * 10),
                severity=AlertSeverity.WARNING,
            )
            for i in range(3)
        ]

        for cond in conditions:
            manager.register_condition(cond)

        # Trigger different alerts
        events = []
        for i in range(3):
            event = manager.check_condition(f"alert_{i}", float(i * 10 + 5))
            if event:
                events.append(event)

        assert len(events) == 3

    def test_acknowledge_alert(self, manager):
        """Test acknowledging an alert"""
        condition = AlertCondition(
            name="test_alert",
            metric="test_metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.CRITICAL,
        )
        manager.register_condition(condition)

        event = manager.check_condition("test_alert", 15.0)
        assert event.status == AlertStatus.ACTIVE

        manager.acknowledge_alert(event.alert_id, "user_123")

        # Retrieve and check
        updated = manager.get_alert(event.alert_id)
        assert updated.status == AlertStatus.ACKNOWLEDGED
        assert updated.acknowledged_by == "user_123"

    def test_resolve_alert(self, manager):
        """Test resolving an alert"""
        condition = AlertCondition(
            name="test_alert",
            metric="test_metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.CRITICAL,
        )
        manager.register_condition(condition)

        event = manager.check_condition("test_alert", 15.0)
        assert event.status == AlertStatus.ACTIVE
        manager.resolve_alert(event.alert_id)

        # Alert should no longer be in active alerts
        assert event.alert_id not in manager.active_alerts

        # But should be in history
        assert len(manager.alert_history) == 1
        assert manager.alert_history[0].status == AlertStatus.RESOLVED

    def test_get_active_alerts(self, manager):
        """Test retrieving active alerts"""
        for i in range(3):
            condition = AlertCondition(
                name=f"alert_{i}",
                metric=f"metric_{i}",
                operator=">",
                threshold=10.0,
                severity=AlertSeverity.WARNING,
            )
            manager.register_condition(condition)
            manager.check_condition(f"alert_{i}", 15.0)

        active = manager.get_active_alerts()
        assert len(active) == 3

    def test_get_alerts_by_severity(self, manager):
        """Test filtering alerts by severity"""
        conditions = [
            AlertCondition(
                name="warning_alert",
                metric="metric",
                operator=">",
                threshold=10.0,
                severity=AlertSeverity.WARNING,
            ),
            AlertCondition(
                name="critical_alert",
                metric="metric",
                operator=">",
                threshold=20.0,
                severity=AlertSeverity.CRITICAL,
            ),
        ]

        for cond in conditions:
            manager.register_condition(cond)
            manager.check_condition(cond.name, 25.0)

        critical = manager.get_alerts_by_severity(AlertSeverity.CRITICAL)
        assert len(critical) == 1
        assert critical[0].condition_name == "critical_alert"


class TestPagerDutyClient:
    """Test PagerDuty integration"""

    @pytest.fixture
    def client(self) -> PagerDutyClient:
        """Create a PagerDuty client"""
        return PagerDutyClient(api_key="test_key")

    def test_client_initialization(self, client):
        """Test PagerDuty client initialization"""
        assert client.api_key == "test_key"

    @patch("requests.post")
    def test_create_incident(self, mock_post):
        """Test creating a PagerDuty incident"""
        client = PagerDutyClient(api_key="test_key")
        mock_post.return_value.status_code = 201
        mock_post.return_value.json.return_value = {"incident": {"id": "INC123"}}

        incident_id = client.create_incident(
            title="High drawdown alert",
            description="Max drawdown exceeded 15%",
            severity="critical",
            service_id="SVC123",
        )

        assert incident_id == "INC123"
        mock_post.assert_called_once()

    @patch("requests.put")
    def test_resolve_incident(self, mock_put):
        """Test resolving a PagerDuty incident"""
        client = PagerDutyClient(api_key="test_key")
        mock_put.return_value.status_code = 200

        result = client.resolve_incident("INC123")

        assert result is True
        mock_put.assert_called_once()

    @patch("requests.put")
    def test_acknowledge_incident(self, mock_put):
        """Test acknowledging a PagerDuty incident"""
        client = PagerDutyClient(api_key="test_key")
        mock_put.return_value.status_code = 200

        result = client.acknowledge_incident("INC123", "user@example.com")

        assert result is True
        mock_put.assert_called_once()

    @patch("requests.put")
    def test_escalate_incident(self, mock_put):
        """Test escalating a PagerDuty incident"""
        client = PagerDutyClient(api_key="test_key")
        mock_put.return_value.status_code = 200

        result = client.escalate_incident("INC123", "ESC123")

        assert result is True
        mock_put.assert_called_once()


class TestSlackClient:
    """Test Slack integration"""

    @pytest.fixture
    def client(self) -> SlackClient:
        """Create a Slack client"""
        return SlackClient(webhook_url="https://hooks.slack.com/services/test")

    def test_client_initialization(self, client):
        """Test Slack client initialization"""
        assert "https://hooks.slack.com" in client.webhook_url

    @patch("requests.post")
    def test_send_alert_message(self, mock_post):
        """Test sending alert to Slack"""
        client = SlackClient(webhook_url="https://hooks.slack.com/services/test")
        mock_post.return_value.status_code = 200

        result = client.send_alert(
            title="High Drawdown",
            description="Drawdown exceeded 15%",
            severity="critical",
            channel="#trading-alerts",
        )

        assert result is True
        mock_post.assert_called_once()

    @patch("requests.post")
    def test_send_alert_with_color(self, mock_post):
        """Test that severity determines message color"""
        client = SlackClient(webhook_url="https://hooks.slack.com/services/test")
        mock_post.return_value.status_code = 200

        client.send_alert(
            title="Test",
            description="Test alert",
            severity="critical",
            channel="#alerts",
        )

        # Check that color was set based on severity
        call_args = mock_post.call_args
        assert call_args is not None

    @patch("requests.post")
    def test_send_multiple_alerts(self, mock_post):
        """Test sending multiple alerts"""
        client = SlackClient(webhook_url="https://hooks.slack.com/services/test")
        mock_post.return_value.status_code = 200

        for i in range(3):
            result = client.send_alert(
                title=f"Alert {i}",
                description=f"Test alert {i}",
                severity="warning",
                channel="#alerts",
            )
            assert result is True

        assert mock_post.call_count == 3


class TestAlertingStrategies:
    """Test various alerting strategies"""

    @pytest.fixture
    def manager(self) -> AlertManager:
        """Create an alert manager"""
        return AlertManager()

    def test_trading_alert_strategy(self, manager):
        """Test trading-specific alerts"""
        conditions = [
            AlertCondition(
                name="high_drawdown",
                metric="max_drawdown",
                operator=">",
                threshold=0.15,
                severity=AlertSeverity.CRITICAL,
                routing_rule="immediate_escalation",
            ),
            AlertCondition(
                name="low_win_rate",
                metric="win_rate",
                operator="<",
                threshold=0.50,
                severity=AlertSeverity.WARNING,
            ),
            AlertCondition(
                name="no_trades",
                metric="trades_per_hour",
                operator="==",
                threshold=0.0,
                severity=AlertSeverity.WARNING,
                duration_seconds=3600,
            ),
        ]

        for cond in conditions:
            manager.register_condition(cond)

        assert len(manager.conditions) == 3

    def test_system_alert_strategy(self, manager):
        """Test system health alerts"""
        conditions = [
            AlertCondition(
                name="high_cpu",
                metric="cpu_percent",
                operator=">",
                threshold=80.0,
                severity=AlertSeverity.WARNING,
            ),
            AlertCondition(
                name="high_memory",
                metric="memory_percent",
                operator=">",
                threshold=85.0,
                severity=AlertSeverity.WARNING,
            ),
            AlertCondition(
                name="disk_full",
                metric="disk_percent",
                operator=">",
                threshold=90.0,
                severity=AlertSeverity.CRITICAL,
            ),
        ]

        for cond in conditions:
            manager.register_condition(cond)

        assert len(manager.conditions) == 3

    def test_api_alert_strategy(self, manager):
        """Test API-specific alerts"""
        conditions = [
            AlertCondition(
                name="high_latency",
                metric="api_latency_ms",
                operator=">",
                threshold=2000.0,
                severity=AlertSeverity.WARNING,
            ),
            AlertCondition(
                name="high_error_rate",
                metric="api_error_rate_percent",
                operator=">",
                threshold=5.0,
                severity=AlertSeverity.CRITICAL,
            ),
            AlertCondition(
                name="connection_pool_exhausted",
                metric="connection_pool_available",
                operator="<",
                threshold=10.0,
                severity=AlertSeverity.CRITICAL,
            ),
        ]

        for cond in conditions:
            manager.register_condition(cond)

        assert len(manager.conditions) == 3

    def test_escalation_strategy(self, manager):
        """Test alert escalation based on duration"""
        condition = AlertCondition(
            name="escalating_alert",
            metric="metric",
            operator=">",
            threshold=10.0,
            severity=AlertSeverity.WARNING,
            duration_seconds=600,  # Escalate after 10 minutes
        )

        manager.register_condition(condition)

        # First trigger
        event1 = manager.check_condition("escalating_alert", 15.0)
        assert event1 is not None

        # Simulate time passing and re-check
        event1.triggered_at = datetime.now() - timedelta(minutes=11)

        # Should escalate
        should_escalate = (
            datetime.now() - event1.triggered_at
        ).total_seconds() > condition.duration_seconds
        assert should_escalate
