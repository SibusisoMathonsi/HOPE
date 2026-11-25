# Multi-stage build for efficiency
FROM python:3.11-slim as builder

LABEL maintainer="HOPE Trading Bot Team"
LABEL description="AI BTC Trading System - Builder Stage"
LABEL version="1.0.0"

WORKDIR /build

# Install system dependencies for building
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Final stage
FROM python:3.11-slim

LABEL maintainer="HOPE Trading Bot Team"
LABEL description="AI BTC Trading System - Production"
LABEL version="1.0.0"

WORKDIR /app

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    tini \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security
RUN useradd -m -u 1000 tradingbot

# Copy Python dependencies from builder
COPY --from=builder /root/.local /home/tradingbot/.local
ENV PATH=/home/tradingbot/.local/bin:$PATH

# Copy application code
COPY --chown=tradingbot:tradingbot python/ ./python/
COPY --chown=tradingbot:tradingbot pyproject.toml .

# Switch to non-root user
USER tradingbot

# Expose application port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 CMD curl -f http://localhost:8000/health || exit 1

# Use tini as init system for proper signal handling
ENTRYPOINT ["/usr/bin/tini", "--"]

# Default command to run the application
CMD ["python", "-m", "python.main"]
