"""Structured logging configuration for trading platform"""

import json
import traceback
from datetime import datetime
from enum import Enum
from io import StringIO
from typing import Any, Dict, List, Optional
import sys


class LogLevel(str, Enum):
    """Log level enumeration"""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

    @property
    def value_int(self) -> int:
        """Get numeric value for level comparison"""
        values = {
            LogLevel.DEBUG: 10,
            LogLevel.INFO: 20,
            LogLevel.WARNING: 30,
            LogLevel.ERROR: 40,
            LogLevel.CRITICAL: 50,
        }
        return values[self]


class LogFormatter:
    """Formats logs as structured JSON"""

    def format(
        self,
        level: LogLevel,
        message: str,
        logger_name: str,
        extra: Optional[Dict[str, Any]] = None,
        exception: Optional[Exception] = None,
    ) -> str:
        """Format a log entry as JSON

        Args:
            level: Log level
            message: Log message
            logger_name: Name of logger
            extra: Additional fields
            exception: Optional exception

        Returns:
            JSON formatted log string
        """
        entry: Dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "level": level.value,
            "logger": logger_name,
            "message": message,
        }

        # Add extra fields
        if extra:
            for key, value in extra.items():
                try:
                    # Try to serialize
                    json.dumps(value)
                    entry[key] = value
                except (TypeError, ValueError):
                    # Fallback to string representation
                    entry[key] = str(value)

        # Add exception info
        if exception:
            entry["exception"] = traceback.format_exc()

        return json.dumps(entry)


class StructuredLogger:
    """Structured JSON logger"""

    def __init__(
        self,
        name: str,
        output_stream: Optional[Any] = None,
        level: LogLevel = LogLevel.INFO,
    ) -> None:
        """Initialize structured logger

        Args:
            name: Logger name
            output_stream: Output stream (defaults to sys.stdout)
            level: Minimum log level
        """
        self.name = name
        self.level = level
        self.output_stream = output_stream or sys.stdout
        self.formatter = LogFormatter()
        self.context: Dict[str, Any] = {}

    def set_level(self, level: LogLevel) -> None:
        """Set minimum log level

        Args:
            level: Minimum log level to output
        """
        self.level = level

    def set_context(self, **kwargs: Any) -> None:
        """Set contextual fields to include in all logs

        Args:
            **kwargs: Context fields
        """
        self.context.update(kwargs)

    def clear_context(self) -> None:
        """Clear all contextual fields"""
        self.context.clear()

    def _log(
        self,
        level: LogLevel,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
        exception: Optional[Exception] = None,
    ) -> None:
        """Internal logging method

        Args:
            level: Log level
            message: Log message
            extra: Additional fields
            exception: Optional exception
        """
        if level.value_int < self.level.value_int:
            return

        # Merge context with extra fields
        all_extra = {**self.context}
        if extra:
            all_extra.update(extra)

        log_entry = self.formatter.format(
            level=level,
            message=message,
            logger_name=self.name,
            extra=all_extra if all_extra else None,
            exception=exception,
        )

        self.output_stream.write(log_entry + "\n")
        self.output_stream.flush()

    def debug(
        self,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log debug message

        Args:
            message: Log message
            extra: Additional fields
        """
        self._log(LogLevel.DEBUG, message, extra)

    def info(
        self,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log info message

        Args:
            message: Log message
            extra: Additional fields
        """
        self._log(LogLevel.INFO, message, extra)

    def warning(
        self,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log warning message

        Args:
            message: Log message
            extra: Additional fields
        """
        self._log(LogLevel.WARNING, message, extra)

    def error(
        self,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
        exception: Optional[Exception] = None,
    ) -> None:
        """Log error message

        Args:
            message: Log message
            extra: Additional fields
            exception: Optional exception
        """
        self._log(LogLevel.ERROR, message, extra, exception)

    def critical(
        self,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
        exception: Optional[Exception] = None,
    ) -> None:
        """Log critical message

        Args:
            message: Log message
            extra: Additional fields
            exception: Optional exception
        """
        self._log(LogLevel.CRITICAL, message, extra, exception)


class LogAggregator:
    """Aggregates and stores logs for analysis"""

    def __init__(self, retention_days: int = 7) -> None:
        """Initialize log aggregator

        Args:
            retention_days: Days to retain logs
        """
        self.retention_days = retention_days
        self.logs: List[Dict[str, Any]] = []

    def add_log(self, log_data: Dict[str, Any]) -> None:
        """Add a log entry

        Args:
            log_data: Log entry dictionary
        """
        self.logs.append(log_data)

    def get_logs_by_level(self, level: str) -> List[Dict[str, Any]]:
        """Get logs filtered by level

        Args:
            level: Log level to filter by

        Returns:
            List of logs at that level
        """
        return [log for log in self.logs if log.get("level") == level]

    def search_logs(self, query: str) -> List[Dict[str, Any]]:
        """Search logs by message text

        Args:
            query: Search query

        Returns:
            List of matching logs
        """
        return [
            log for log in self.logs if query.lower() in log.get("message", "").lower()
        ]

    def cleanup_old_logs(self) -> None:
        """Remove logs older than retention period"""
        from datetime import datetime, timedelta

        cutoff_time = datetime.now() - timedelta(days=self.retention_days)

        self.logs = [
            log
            for log in self.logs
            if datetime.fromisoformat(log.get("timestamp", "")) > cutoff_time
        ]
