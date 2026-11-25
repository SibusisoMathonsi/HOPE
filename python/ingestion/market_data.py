"""
Market Data Pipeline

Ingests market data, aggregates into candles, and publishes to agents.
Handles candle aggregation at multiple timeframes.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from collections import deque
import json


@dataclass
class Tick:
    """Single price tick"""

    timestamp: int
    price: float
    volume: float


@dataclass
class CandleUpdate:
    """Candle update event"""

    symbol: str
    timeframe: str  # "1m", "5m", "15m", "1h", "4h", "1d"
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


class CandleAggregator:
    """
    Aggregates ticks into OHLCV candles at multiple timeframes.

    Handles:
    - Tick buffering
    - Multi-timeframe aggregation (1m, 5m, 15m, 1h, 4h, 1d)
    - Candle completion detection
    - Volume tracking
    """

    def __init__(self, logger: Optional[logging.Logger] = None):
        """Initialize candle aggregator."""
        self.logger = logger or logging.getLogger("CandleAggregator")

        # Timeframe configurations (seconds)
        self.timeframes = {
            "1m": 60,
            "5m": 300,
            "15m": 900,
            "1h": 3600,
            "4h": 14400,
            "1d": 86400,
        }

        # Buffer for in-progress candles
        self.candles_in_progress: Dict[str, Dict] = {
            tf: {
                "timestamp": None,
                "open": None,
                "high": None,
                "low": None,
                "close": None,
                "volume": 0.0,
            }
            for tf in self.timeframes
        }

        # Completed candles history
        self.candle_history: Dict[str, deque] = {
            tf: deque(maxlen=1000) for tf in self.timeframes
        }

        self.last_tick_time = None
        self.logger.info(
            f"Initialized CandleAggregator with timeframes: {list(self.timeframes.keys())}"
        )

    def add_tick(
        self, price: float, volume: float, timestamp: Optional[int] = None
    ) -> Dict[str, List[CandleUpdate]]:
        """
        Add a price tick and return any completed candles.

        Args:
            price: Price of the tick
            volume: Volume of the tick
            timestamp: Unix timestamp (defaults to now)

        Returns:
            Dict mapping timeframe to list of completed candles
        """
        if timestamp is None:
            timestamp = int(datetime.now().timestamp())

        completed_candles: Dict[str, List[CandleUpdate]] = {
            tf: [] for tf in self.timeframes
        }

        for timeframe, duration in self.timeframes.items():
            candle_start = (timestamp // duration) * duration
            current_candle = self.candles_in_progress[timeframe]

            # Check if we're starting a new candle
            if current_candle["timestamp"] != candle_start:
                # Save old candle if it exists
                if current_candle["timestamp"] is not None:
                    completed = self._finalize_candle(timeframe, current_candle)
                    completed_candles[timeframe].append(completed)
                    self.candle_history[timeframe].append(completed)

                # Start new candle
                current_candle["timestamp"] = candle_start
                current_candle["open"] = price
                current_candle["high"] = price
                current_candle["low"] = price
                current_candle["close"] = price
                current_candle["volume"] = volume
            else:
                # Update existing candle
                current_candle["high"] = max(current_candle["high"], price)
                current_candle["low"] = min(current_candle["low"], price)
                current_candle["close"] = price
                current_candle["volume"] += volume

        self.last_tick_time = timestamp
        return completed_candles

    def _finalize_candle(self, timeframe: str, candle_data: Dict) -> CandleUpdate:
        """Convert in-progress candle to completed CandleUpdate."""
        return CandleUpdate(
            symbol="BTC-USD",
            timeframe=timeframe,
            timestamp=candle_data["timestamp"],
            open=candle_data["open"],
            high=candle_data["high"],
            low=candle_data["low"],
            close=candle_data["close"],
            volume=candle_data["volume"],
        )

    def get_candles(self, timeframe: str, count: int = 100) -> List[CandleUpdate]:
        """
        Get recent completed candles.

        Args:
            timeframe: "1m", "5m", etc.
            count: Number of candles to return

        Returns:
            List of candles (oldest first)
        """
        if timeframe not in self.candle_history:
            return []

        history = self.candle_history[timeframe]
        if not history:
            return []

        return list(history)[-count:]

    def get_current_candle(self, timeframe: str) -> Optional[CandleUpdate]:
        """Get the candle currently being built."""
        candle_data = self.candles_in_progress[timeframe]
        if candle_data["timestamp"] is None:
            return None

        return self._finalize_candle(timeframe, candle_data)

    def to_dict(self) -> Dict:
        """Export aggregator state as dict."""
        return {
            "last_tick_time": self.last_tick_time,
            "candles_in_progress": self.candles_in_progress,
            "candle_history": {
                tf: list(history) for tf, history in self.candle_history.items()
            },
        }


class MarketDataPipeline:
    """
    Main market data ingestion pipeline.

    Handles:
    - Connecting to exchange
    - Processing ticks
    - Aggregating into candles
    - Publishing to agents
    - Event logging
    """

    def __init__(self, exchange_client, logger: Optional[logging.Logger] = None):
        """
        Initialize market data pipeline.

        Args:
            exchange_client: CoinbaseClient or similar
            logger: Optional logger instance
        """
        self.exchange_client = exchange_client
        self.logger = logger or logging.getLogger("MarketDataPipeline")

        self.aggregator = CandleAggregator(self.logger)
        self.subscribers: Dict[str, List[Callable]] = {
            "1m": [],
            "5m": [],
            "15m": [],
            "1h": [],
            "4h": [],
            "1d": [],
            "tick": [],
        }

        self.is_running = False
        self.tick_count = 0
        self.last_prices = deque(maxlen=100)

        self.logger.info("Initialized MarketDataPipeline")

    def subscribe(self, timeframe: str, callback: Callable) -> None:
        """
        Subscribe to candle updates.

        Args:
            timeframe: "1m", "5m", etc., or "tick" for every tick
            callback: Function to call on candle update: callback(candle_update)
        """
        if timeframe not in self.subscribers:
            self.logger.warning(f"Unknown timeframe: {timeframe}")
            return

        self.subscribers[timeframe].append(callback)
        self.logger.info(f"Subscribed to {timeframe} candles")

    def _publish_candle(self, candle_update: CandleUpdate) -> None:
        """Publish candle to all subscribers."""
        for callback in self.subscribers[candle_update.timeframe]:
            try:
                callback(candle_update)
            except Exception as e:
                self.logger.error(f"Error in {candle_update.timeframe} subscriber: {e}")

    def _publish_tick(self, price: float) -> None:
        """Publish tick to tick subscribers and track price history."""
        self.last_prices.append(price)
        for callback in self.subscribers["tick"]:
            try:
                callback(price)
            except Exception as e:
                self.logger.error(f"Error in tick subscriber: {e}")

    async def stream_market_data(
        self, interval_seconds: float = 1.0, duration_seconds: Optional[float] = None
    ) -> None:
        """
        Stream market data at regular intervals.

        Args:
            interval_seconds: Time between ticks (default 1 second for testing)
            duration_seconds: Optional max duration to stream
        """
        self.is_running = True
        self.logger.info(f"Starting market data stream (interval: {interval_seconds}s)")

        start_time = datetime.now()
        tick_number = 0

        try:
            while self.is_running:
                # Get current price
                candles = self.exchange_client.get_market_data(limit=1)
                if candles:
                    price = candles[-1].close
                    volume = candles[-1].volume
                    timestamp = candles[-1].timestamp
                else:
                    price = self.exchange_client.current_price
                    volume = 1.0
                    timestamp = int(datetime.now().timestamp())

                # Add tick and get completed candles
                completed_candles = self.aggregator.add_tick(price, volume, timestamp)

                # Publish tick
                self._publish_tick(price)
                self.last_prices.append(price)
                self.tick_count += 1
                tick_number += 1

                # Publish completed candles
                for timeframe, candles_list in completed_candles.items():
                    for candle_update in candles_list:
                        self._publish_candle(candle_update)
                        self.logger.info(
                            f"Candle completed: {timeframe} @ ${candle_update.close:.2f} "
                            f"(H: ${candle_update.high:.2f}, L: ${candle_update.low:.2f})"
                        )

                # Check if we should stop
                if (
                    duration_seconds
                    and (datetime.now() - start_time).total_seconds() > duration_seconds
                ):
                    self.logger.info(f"Stopping stream after {duration_seconds}s")
                    break

                await asyncio.sleep(interval_seconds)

        except Exception as e:
            self.logger.error(f"Error in market data stream: {e}")
        finally:
            self.is_running = False
            self.logger.info(f"Market data stream stopped after {tick_number} ticks")

    def stop_streaming(self) -> None:
        """Stop the market data stream."""
        self.is_running = False
        self.logger.info("Requested stop of market data stream")

    def get_latest_prices(self, count: int = 20) -> List[float]:
        """Get latest prices."""
        return list(self.last_prices)[-count:]

    def get_volatility(self, window: int = 20) -> float:
        """Calculate price volatility (standard deviation of returns)."""
        import statistics

        prices = list(self.last_prices)[-window:]
        if len(prices) < 2:
            return 0.0

        returns = []
        for i in range(1, len(prices)):
            ret = (prices[i] - prices[i - 1]) / prices[i - 1]
            returns.append(ret)

        if not returns:
            return 0.0

        return statistics.stdev(returns) if len(returns) > 1 else 0.0

    def get_current_price(self) -> float:
        """Get current price."""
        return self.exchange_client.current_price

    def get_stats(self) -> Dict:
        """Get pipeline statistics."""
        prices = list(self.last_prices)
        if not prices:
            return {}

        return {
            "tick_count": self.tick_count,
            "current_price": prices[-1],
            "price_min": min(prices),
            "price_max": max(prices),
            "price_avg": sum(prices) / len(prices),
            "volatility": self.get_volatility(),
            "is_running": self.is_running,
        }
