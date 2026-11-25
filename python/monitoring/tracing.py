"""Distributed tracing with Jaeger integration"""

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class SamplingStrategy(str, Enum):
    """Sampling strategies for traces"""

    ALWAYS = "always"
    NEVER = "never"
    PROBABILISTIC = "probabilistic"


@dataclass
class TraceContext:
    """Context for distributed traces"""

    trace_id: str
    parent_span_id: Optional[str] = None
    baggage: Dict[str, str] = field(default_factory=dict)

    def set_baggage(self, key: str, value: str) -> None:
        """Set a baggage item

        Args:
            key: Baggage key
            value: Baggage value
        """
        self.baggage[key] = value

    def get_baggage(self, key: str) -> Optional[str]:
        """Get a baggage item

        Args:
            key: Baggage key

        Returns:
            Baggage value or None
        """
        return self.baggage.get(key)


@dataclass
class Span:
    """Represents a single span in a trace"""

    trace_id: str
    span_id: str
    operation_name: str
    parent_span_id: Optional[str] = None
    tags: Dict[str, Any] = field(default_factory=dict)
    logs: List[Dict[str, Any]] = field(default_factory=list)
    error: Optional[Exception] = None
    start_time: datetime = field(default_factory=datetime.now)
    end_time: Optional[datetime] = None

    def set_tag(self, key: str, value: Any) -> None:
        """Set a tag on the span

        Args:
            key: Tag key
            value: Tag value
        """
        self.tags[key] = value

    def log_event(self, event: str, data: Optional[Dict[str, Any]] = None) -> None:
        """Log an event in the span

        Args:
            event: Event name
            data: Optional event data
        """
        self.logs.append(
            {
                "timestamp": datetime.now().isoformat(),
                "event": event,
                "data": data or {},
            }
        )

    def set_error(self, error: Exception) -> None:
        """Mark span as having an error

        Args:
            error: Exception that occurred
        """
        self.error = error
        self.set_tag("error", True)
        self.set_tag("error_kind", type(error).__name__)

    def finish(self) -> None:
        """Mark span as finished"""
        self.end_time = datetime.now()

    def get_duration_ms(self) -> float:
        """Get span duration in milliseconds

        Returns:
            Duration in milliseconds
        """
        if not self.end_time:
            self.finish()

        end = self.end_time or datetime.now()
        duration = (end - self.start_time).total_seconds() * 1000
        return duration


class Tracer:
    """Main tracer for distributed tracing"""

    def __init__(
        self,
        service_name: str,
        sampling_strategy: SamplingStrategy = SamplingStrategy.PROBABILISTIC,
        sample_rate: float = 0.1,
    ) -> None:
        """Initialize tracer

        Args:
            service_name: Name of the service
            sampling_strategy: Sampling strategy to use
            sample_rate: Sampling rate (0.0-1.0) for probabilistic strategy
        """
        self.service_name = service_name
        self.sampling_strategy = sampling_strategy
        self.sample_rate = sample_rate
        self.spans: List[Span] = []

    def _should_sample(self) -> bool:
        """Determine if a trace should be sampled

        Returns:
            Whether to sample this trace
        """
        if self.sampling_strategy == SamplingStrategy.ALWAYS:
            return True
        elif self.sampling_strategy == SamplingStrategy.NEVER:
            return False
        elif self.sampling_strategy == SamplingStrategy.PROBABILISTIC:
            return __import__("random").random() < self.sample_rate
        return True

    def start_span(
        self,
        operation_name: str,
        child_of: Optional[Span] = None,
        trace_id: Optional[str] = None,
    ) -> Optional[Span]:
        """Start a new span

        Args:
            operation_name: Name of the operation
            child_of: Optional parent span
            trace_id: Optional trace ID (generates if not provided)

        Returns:
            Span object or None if not sampled
        """
        # For now, always create span (sampling affects export)
        trace = trace_id or str(uuid.uuid4())
        span_id = str(uuid.uuid4())
        parent_span_id = child_of.span_id if child_of else None

        span = Span(
            trace_id=trace,
            span_id=span_id,
            operation_name=operation_name,
            parent_span_id=parent_span_id,
        )

        self.spans.append(span)
        return span

    def extract_context(self, span: Span) -> TraceContext:
        """Extract context from a span for propagation

        Args:
            span: Span to extract from

        Returns:
            TraceContext object
        """
        return TraceContext(
            trace_id=span.trace_id,
            parent_span_id=span.span_id,
        )

    def inject_context(self, context: TraceContext) -> Dict[str, str]:
        """Inject context into carrier (for HTTP headers, etc.)

        Args:
            context: TraceContext to inject

        Returns:
            Dictionary of headers
        """
        return {
            "uber-trace-id": f"{context.trace_id}:{context.parent_span_id}:0:1",
            "X-Trace-ID": context.trace_id,
            "X-Span-ID": context.parent_span_id or "",
        }

    def get_active_spans(self) -> List[Span]:
        """Get all active (not finished) spans

        Returns:
            List of active spans
        """
        return [span for span in self.spans if span.end_time is None]

    def get_finished_spans(self) -> List[Span]:
        """Get all finished spans

        Returns:
            List of finished spans
        """
        return [span for span in self.spans if span.end_time is not None]
