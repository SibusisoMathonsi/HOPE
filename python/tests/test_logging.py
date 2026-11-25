"""Comprehensive tests for Logging & Tracing (Tier 5)"""

import json
import time
from datetime import datetime, timedelta
from io import StringIO
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest

from monitoring.logging_config import (
    StructuredLogger,
    LogLevel,
    LogFormatter,
    LogAggregator,
)
from monitoring.tracing import (
    Tracer,
    Span,
    TraceContext,
    SamplingStrategy,
)


class TestLogLevel:
    """Test LogLevel enumeration"""

    def test_log_levels_exist(self):
        """Test that all standard log levels exist"""
        levels = [
            LogLevel.DEBUG,
            LogLevel.INFO,
            LogLevel.WARNING,
            LogLevel.ERROR,
            LogLevel.CRITICAL,
        ]
        assert len(levels) == 5

    def test_log_level_comparison(self):
        """Test log level ordering"""
        assert LogLevel.DEBUG.value_int < LogLevel.INFO.value_int
        assert LogLevel.INFO.value_int < LogLevel.WARNING.value_int
        assert LogLevel.WARNING.value_int < LogLevel.ERROR.value_int
        assert LogLevel.ERROR.value_int < LogLevel.CRITICAL.value_int


class TestLogFormatter:
    """Test JSON log formatting"""

    def test_format_basic_log(self):
        """Test formatting a basic log entry"""
        formatter = LogFormatter()
        log_entry = formatter.format(
            level=LogLevel.INFO,
            message="Test message",
            logger_name="test_logger",
            extra={"user_id": "user123"},
        )

        # Parse as JSON
        data = json.loads(log_entry)
        assert data["level"] == "INFO"
        assert data["message"] == "Test message"
        assert data["logger"] == "test_logger"
        assert data["user_id"] == "user123"
        assert "timestamp" in data

    def test_format_includes_timestamp(self):
        """Test that formatted logs include ISO format timestamp"""
        formatter = LogFormatter()
        log_entry = formatter.format(
            level=LogLevel.INFO,
            message="Test",
            logger_name="test",
        )

        data = json.loads(log_entry)
        assert "timestamp" in data
        # Verify it's ISO format
        datetime.fromisoformat(data["timestamp"])

    def test_format_with_context(self):
        """Test formatting with contextual information"""
        formatter = LogFormatter()
        log_entry = formatter.format(
            level=LogLevel.WARNING,
            message="Request failed",
            logger_name="api",
            extra={
                "request_id": "req_123",
                "user_id": "user_456",
                "operation": "place_order",
                "status_code": 500,
            },
        )

        data = json.loads(log_entry)
        assert data["request_id"] == "req_123"
        assert data["user_id"] == "user_456"
        assert data["operation"] == "place_order"
        assert data["status_code"] == 500

    def test_format_with_exception(self):
        """Test formatting logs with exception information"""
        formatter = LogFormatter()
        try:
            raise ValueError("Test error")
        except ValueError as e:
            log_entry = formatter.format(
                level=LogLevel.ERROR,
                message="Exception occurred",
                logger_name="error_handler",
                exception=e,
            )

        data = json.loads(log_entry)
        assert data["level"] == "ERROR"
        assert "exception" in data
        assert "ValueError" in data["exception"]

    def test_format_handles_non_json_serializable(self):
        """Test that formatter handles non-JSON serializable objects"""
        formatter = LogFormatter()

        class CustomObject:
            def __str__(self):
                return "CustomObject"

        log_entry = formatter.format(
            level=LogLevel.INFO,
            message="With custom object",
            logger_name="test",
            extra={"obj": CustomObject()},
        )

        data = json.loads(log_entry)
        assert data["obj"] == "CustomObject"


class TestStructuredLogger:
    """Test StructuredLogger implementation"""

    @pytest.fixture
    def logger(self) -> StructuredLogger:
        """Create a logger with output buffer"""
        output = StringIO()
        return StructuredLogger(
            name="test_logger",
            output_stream=output,
        )

    def test_logger_initialization(self, logger):
        """Test logger initialization"""
        assert logger.name == "test_logger"
        assert logger.level == LogLevel.INFO

    def test_logger_set_level(self, logger):
        """Test setting log level"""
        logger.set_level(LogLevel.DEBUG)
        assert logger.level == LogLevel.DEBUG

    def test_debug_logging(self, logger):
        """Test debug level logging"""
        logger.set_level(LogLevel.DEBUG)
        logger.debug("Debug message", extra={"key": "value"})

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert data["level"] == "DEBUG"
        assert data["message"] == "Debug message"
        assert data["key"] == "value"

    def test_info_logging(self, logger):
        """Test info level logging"""
        logger.info("Info message")

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert data["level"] == "INFO"
        assert data["message"] == "Info message"

    def test_warning_logging(self, logger):
        """Test warning level logging"""
        logger.warning("Warning message", extra={"severity": "high"})

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert data["level"] == "WARNING"
        assert data["severity"] == "high"

    def test_error_logging(self, logger):
        """Test error level logging"""
        logger.error("Error message")

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert data["level"] == "ERROR"
        assert data["message"] == "Error message"

    def test_critical_logging(self, logger):
        """Test critical level logging"""
        logger.critical("Critical message", extra={"alert": True})

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert data["level"] == "CRITICAL"
        assert data["alert"] is True

    def test_level_filtering(self, logger):
        """Test that logs below threshold are filtered"""
        logger.set_level(LogLevel.WARNING)

        logger.debug("Debug")
        logger.info("Info")
        logger.warning("Warning")

        output = logger.output_stream.getvalue()
        lines = [l for l in output.strip().split("\n") if l]

        # Only WARNING level should be in output
        assert len(lines) == 1
        data = json.loads(lines[0])
        assert data["level"] == "WARNING"

    def test_logger_with_request_id(self, logger):
        """Test logging with request tracking"""
        logger.set_context(request_id="req_12345")
        logger.info("Processing request", extra={"action": "trade"})

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert data["request_id"] == "req_12345"
        assert data["action"] == "trade"

    def test_logger_clear_context(self, logger):
        """Test clearing logger context"""
        logger.set_context(request_id="req_123")
        logger.clear_context()
        logger.info("After clear")

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert "request_id" not in data

    def test_exception_logging(self, logger):
        """Test logging with exception information"""
        try:
            raise RuntimeError("Test error")
        except RuntimeError as e:
            logger.error("Operation failed", exception=e)

        output = logger.output_stream.getvalue()
        data = json.loads(output.strip())
        assert data["level"] == "ERROR"
        assert "exception" in data
        assert "RuntimeError" in data["exception"]


class TestLogAggregator:
    """Test log aggregation and storage"""

    @pytest.fixture
    def aggregator(self) -> LogAggregator:
        """Create a log aggregator"""
        return LogAggregator(retention_days=7)

    def test_aggregator_initialization(self, aggregator):
        """Test aggregator initialization"""
        assert aggregator.retention_days == 7
        assert len(aggregator.logs) == 0

    def test_add_log(self, aggregator):
        """Test adding a log entry"""
        log_data = {
            "level": "INFO",
            "message": "Test",
            "timestamp": datetime.now().isoformat(),
        }
        aggregator.add_log(log_data)
        assert len(aggregator.logs) == 1

    def test_get_logs_by_level(self, aggregator):
        """Test retrieving logs by level"""
        aggregator.add_log(
            {
                "level": "INFO",
                "message": "Info message",
                "timestamp": datetime.now().isoformat(),
            }
        )
        aggregator.add_log(
            {
                "level": "ERROR",
                "message": "Error message",
                "timestamp": datetime.now().isoformat(),
            }
        )
        aggregator.add_log(
            {
                "level": "INFO",
                "message": "Another info",
                "timestamp": datetime.now().isoformat(),
            }
        )

        info_logs = aggregator.get_logs_by_level("INFO")
        error_logs = aggregator.get_logs_by_level("ERROR")

        assert len(info_logs) == 2
        assert len(error_logs) == 1

    def test_search_logs(self, aggregator):
        """Test searching logs by message"""
        aggregator.add_log(
            {
                "message": "Order placed successfully",
                "timestamp": datetime.now().isoformat(),
            }
        )
        aggregator.add_log(
            {
                "message": "Order cancelled",
                "timestamp": datetime.now().isoformat(),
            }
        )
        aggregator.add_log(
            {
                "message": "Order failed",
                "timestamp": datetime.now().isoformat(),
            }
        )

        results = aggregator.search_logs("Order")
        assert len(results) == 3

        results = aggregator.search_logs("placed")
        assert len(results) == 1

    def test_cleanup_old_logs(self, aggregator):
        """Test removing logs older than retention period"""
        old_time = (datetime.now() - timedelta(days=10)).isoformat()
        new_time = datetime.now().isoformat()

        aggregator.add_log({"message": "Old log", "timestamp": old_time})
        aggregator.add_log({"message": "New log", "timestamp": new_time})

        aggregator.cleanup_old_logs()

        # Only new log should remain
        assert len(aggregator.logs) == 1
        assert aggregator.logs[0]["message"] == "New log"


class TestTraceContext:
    """Test TraceContext for correlation"""

    def test_create_trace_context(self):
        """Test creating a trace context"""
        context = TraceContext(trace_id="trace_123", parent_span_id="span_456")
        assert context.trace_id == "trace_123"
        assert context.parent_span_id == "span_456"

    def test_trace_context_baggage(self):
        """Test trace context baggage items"""
        context = TraceContext(trace_id="trace_123")
        context.set_baggage("user_id", "user_789")
        context.set_baggage("session_id", "sess_012")

        assert context.get_baggage("user_id") == "user_789"
        assert context.get_baggage("session_id") == "sess_012"

    def test_trace_context_baggage_not_found(self):
        """Test accessing non-existent baggage"""
        context = TraceContext(trace_id="trace_123")
        assert context.get_baggage("nonexistent") is None


class TestSpan:
    """Test Span implementation"""

    def test_create_span(self):
        """Test creating a span"""
        span = Span(
            trace_id="trace_123",
            span_id="span_456",
            operation_name="process_order",
        )
        assert span.trace_id == "trace_123"
        assert span.span_id == "span_456"
        assert span.operation_name == "process_order"

    def test_span_set_tag(self):
        """Test setting span tags"""
        span = Span(
            trace_id="trace_123",
            span_id="span_456",
            operation_name="test",
        )
        span.set_tag("user_id", "user_123")
        span.set_tag("status", "success")

        assert span.tags["user_id"] == "user_123"
        assert span.tags["status"] == "success"

    def test_span_set_log(self):
        """Test logging events in a span"""
        span = Span(
            trace_id="trace_123",
            span_id="span_456",
            operation_name="test",
        )
        span.log_event("operation_start", {"key": "value"})

        assert len(span.logs) == 1
        assert span.logs[0]["event"] == "operation_start"
        assert span.logs[0]["data"]["key"] == "value"

    def test_span_set_error(self):
        """Test marking span as error"""
        span = Span(
            trace_id="trace_123",
            span_id="span_456",
            operation_name="test",
        )

        try:
            raise ValueError("Test error")
        except ValueError as e:
            span.set_error(e)

        assert span.error is not None
        assert span.tags["error_kind"] == "ValueError"

    def test_span_duration(self):
        """Test span duration calculation"""
        span = Span(
            trace_id="trace_123",
            span_id="span_456",
            operation_name="test",
        )
        time.sleep(0.01)
        span.finish()

        duration_ms = span.get_duration_ms()
        assert duration_ms > 5  # At least 5ms


class TestTracer:
    """Test Tracer implementation"""

    @pytest.fixture
    def tracer(self) -> Tracer:
        """Create a tracer"""
        return Tracer(
            service_name="test_service",
            sampling_strategy=SamplingStrategy.ALWAYS,
        )

    def test_tracer_initialization(self, tracer):
        """Test tracer initialization"""
        assert tracer.service_name == "test_service"
        assert tracer.sampling_strategy == SamplingStrategy.ALWAYS

    def test_start_span(self, tracer):
        """Test starting a span"""
        span = tracer.start_span("test_operation")
        assert span is not None
        assert span.operation_name == "test_operation"
        span.finish()

    def test_span_hierarchy(self, tracer):
        """Test parent-child span relationships"""
        parent_span = tracer.start_span("parent_op")

        child_span = tracer.start_span(
            "child_op",
            child_of=parent_span,
        )

        assert child_span.parent_span_id == parent_span.span_id

        child_span.finish()
        parent_span.finish()

    def test_span_context_propagation(self, tracer):
        """Test context propagation across spans"""
        span = tracer.start_span("test_op")
        context = tracer.extract_context(span)

        assert context.trace_id == span.trace_id
        assert context.parent_span_id == span.span_id

        span.finish()

    def test_tracer_always_sample(self):
        """Test ALWAYS sampling strategy"""
        tracer = Tracer(
            service_name="test",
            sampling_strategy=SamplingStrategy.ALWAYS,
        )

        span = tracer.start_span("test")
        assert span is not None
        span.finish()

    def test_tracer_never_sample(self):
        """Test NEVER sampling strategy"""
        tracer = Tracer(
            service_name="test",
            sampling_strategy=SamplingStrategy.NEVER,
        )

        span = tracer.start_span("test")
        # Span is still created but marked as not sampled
        assert span is not None
        span.finish()

    def test_tracer_probabilistic_sample(self):
        """Test probabilistic sampling"""
        tracer = Tracer(
            service_name="test",
            sampling_strategy=SamplingStrategy.PROBABILISTIC,
            sample_rate=0.5,
        )

        # Create multiple spans and verify some are created
        spans = []
        for _ in range(10):
            span = tracer.start_span("test_op")
            if span:
                spans.append(span)
                span.finish()

        # With 0.5 probability, we should get some spans
        assert len(spans) > 0

    def test_span_tags_propagation(self, tracer):
        """Test that tags are recorded in spans"""
        span = tracer.start_span("test_op")
        span.set_tag("user_id", "user_123")
        span.set_tag("transaction_id", "txn_456")

        assert span.tags["user_id"] == "user_123"
        assert span.tags["transaction_id"] == "txn_456"

        span.finish()

    def test_span_logs_propagation(self, tracer):
        """Test that logs are recorded in spans"""
        span = tracer.start_span("test_op")
        span.log_event("started", {"action": "begin"})
        span.log_event("finished", {"action": "end"})

        assert len(span.logs) == 2
        assert span.logs[0]["event"] == "started"
        assert span.logs[1]["event"] == "finished"

        span.finish()


class TestDistributedTracing:
    """Test distributed tracing scenarios"""

    @pytest.fixture
    def tracer(self) -> Tracer:
        """Create a tracer for distributed tracing tests"""
        return Tracer(
            service_name="distributed_service",
            sampling_strategy=SamplingStrategy.ALWAYS,
        )

    def test_cross_service_trace(self, tracer):
        """Test tracing across service boundaries"""
        # Service A starts a request
        request_span = tracer.start_span("http_request")
        request_span.set_tag("endpoint", "/api/orders")

        # Extract context for propagation
        trace_context = tracer.extract_context(request_span)

        # Service B receives the trace context
        # (In real scenario, context is serialized and sent over network)
        child_span = tracer.start_span(
            "process_order",
            child_of=request_span,
        )

        # Both spans share the same trace_id
        assert request_span.trace_id == trace_context.trace_id
        assert child_span.parent_span_id == request_span.span_id

        child_span.finish()
        request_span.finish()

    def test_span_timing_information(self, tracer):
        """Test that span timing information is captured"""
        span = tracer.start_span("timed_operation")
        time.sleep(0.01)
        span.finish()

        duration = span.get_duration_ms()
        assert duration > 5  # Should be at least 5ms due to sleep


class TestLoggingIntegration:
    """Test integration of logging with tracing"""

    def test_logger_with_trace_context(self):
        """Test logging with trace context information"""
        output = StringIO()
        logger = StructuredLogger(name="test", output_stream=output)
        tracer = Tracer(service_name="test", sampling_strategy=SamplingStrategy.ALWAYS)

        span = tracer.start_span("operation")
        logger.set_context(trace_id=span.trace_id, span_id=span.span_id)

        logger.info("Operation started")

        output_line = output.getvalue().strip()
        data = json.loads(output_line)

        assert data["trace_id"] == span.trace_id
        assert data["span_id"] == span.span_id

        span.finish()

    def test_structured_logging_format_compliance(self):
        """Test that structured logs comply with standard format"""
        output = StringIO()
        logger = StructuredLogger(name="compliance_test", output_stream=output)

        logger.info(
            "Test message",
            extra={
                "component": "trading",
                "action": "place_order",
                "user_id": "user_123",
            },
        )

        output_data = output.getvalue().strip()
        data = json.loads(output_data)

        # Verify required fields
        assert "timestamp" in data
        assert "level" in data
        assert "logger" in data
        assert "message" in data

        # Verify custom fields
        assert data["component"] == "trading"
        assert data["action"] == "place_order"
        assert data["user_id"] == "user_123"
