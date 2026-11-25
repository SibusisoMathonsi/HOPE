"""
Coinbase Sandbox Integration

Connects to Coinbase's paper trading environment for safe testing.
Provides market data streaming and order execution.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import hashlib
import hmac
import json
import base64
import os
from enum import Enum


class OrderSide(Enum):
    """Order side: BUY or SELL"""

    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(Enum):
    """Order status tracking"""

    PENDING = "PENDING"
    OPEN = "OPEN"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


@dataclass
class Candle:
    """OHLCV candle data"""

    timestamp: int  # Unix timestamp
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class Order:
    """Order record"""

    order_id: str
    side: OrderSide
    quantity: float
    price: float
    status: OrderStatus
    created_at: datetime
    filled_at: Optional[datetime] = None
    filled_quantity: float = 0.0
    average_fill_price: float = 0.0


@dataclass
class Account:
    """Account balance and info"""

    balance_usd: float
    balance_btc: float
    total_equity: float
    max_equity: float
    unrealized_pnl: float


class CoinbaseClient:
    """
    Connects to Coinbase Sandbox API for paper trading.

    Provides:
    - Market data streaming (candles, tickers)
    - Order placement and management
    - Account balance tracking
    - Position management
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        api_passphrase: Optional[str] = None,
        sandbox: bool = True,
        demo: bool = False,
        initial_btc: float = 10.0,
        initial_usd: float = 100000.0,
    ):
        """
        Initialize Coinbase client.

        Args:
            api_key: Coinbase API key
            api_secret: Coinbase API secret
            api_passphrase: Coinbase API passphrase
            sandbox: Use sandbox environment (deprecated, use demo instead)
            demo: Use demo account mode (simulated trading)
            initial_btc: Initial BTC balance for demo mode
            initial_usd: Initial USD balance for demo mode
        """
        self.api_key = api_key or os.getenv("COINBASE_API_KEY", "sandbox-key")
        self.api_secret = api_secret or os.getenv(
            "COINBASE_API_SECRET", "sandbox-secret"
        )
        self.api_passphrase = api_passphrase or os.getenv(
            "COINBASE_API_PASSPHRASE", "sandbox-pass"
        )
        
        # Demo mode takes precedence over sandbox
        self.demo = demo or os.getenv("TRADING_DEMO_MODE", "true").lower() == "true"
        self.sandbox = sandbox and not self.demo
        
        self.base_url = (
            "https://api-sandbox.exchange.coinbase.com"
            if self.sandbox
            else "https://api.exchange.coinbase.com"
        )

        self.logger = logging.getLogger("CoinbaseClient")

        # Demo/Paper trading state
        self.orders: Dict[str, Order] = {}
        self.balance_btc = initial_btc  # Start with initial BTC balance
        self.balance_usd = initial_usd  # Start with initial USD balance
        self.current_price = 43000.0  # Initialize with realistic BTC price
        self.max_equity = self.balance_usd + (self.balance_btc * self.current_price)
        self.initial_equity = self.max_equity  # Track initial equity for drawdown

        mode_name = "DEMO" if self.demo else ("SANDBOX" if self.sandbox else "LIVE")
        self.logger.info(
            f"Initialized Coinbase client (mode={mode_name}, demo={self.demo}) "
            f"with {self.balance_btc} BTC + ${self.balance_usd:,.2f} USD at ${self.current_price:.2f}/BTC"
        )

    def _generate_auth_headers(self, method: str, path: str, body: str = "") -> Dict:
        """Generate authorization headers for API requests."""
        timestamp = str(int(datetime.now().timestamp()))
        message = timestamp + method + path + body

        # Decode API secret with error handling
        try:
            secret_bytes = base64.b64decode(self.api_secret)
        except Exception as e:
            raise ValueError(
                f"Invalid base64 encoded API secret: {e}. "
                f"Verify credentials are valid base64."
            ) from e

        signature = hmac.new(
            secret_bytes,
            message.encode(),
            hashlib.sha256,
        )
        signature_b64 = base64.b64encode(signature.digest()).decode()

        return {
            "CB-ACCESS-KEY": self.api_key,
            "CB-ACCESS-SIGN": signature_b64,
            "CB-ACCESS-TIMESTAMP": timestamp,
            "CB-ACCESS-PASSPHRASE": self.api_passphrase,
            "Content-Type": "application/json",
        }

    def get_market_data(
        self, symbol: str = "BTC-USD", granularity: int = 300, limit: int = 300
    ) -> List[Candle]:
        """
        Get historical candle data from Coinbase.

        Args:
            symbol: Trading pair (e.g., "BTC-USD")
            granularity: Candle size in seconds (60=1min, 300=5min, 900=15min, 3600=1h)
            limit: Number of candles to fetch (max 300)

        Returns:
            List of Candle objects
        """
        self.logger.info(
            f"Fetching {limit} candles for {symbol} at {granularity}s granularity"
        )

        # In production, would call: GET /products/{symbol}/candles
        # For testing, return mock data
        candles = []
        current_time = int(datetime.now().timestamp())
        base_price = 43000.0

        for i in range(limit):
            ts = current_time - (limit - i) * granularity
            # Simulate realistic price movement
            noise = (i % 5 - 2) * 100  # -200 to +200 price movement
            candle = Candle(
                timestamp=ts,
                open=base_price + noise - 50,
                high=base_price + noise + 100,
                low=base_price + noise - 100,
                close=base_price + noise,
                volume=10.0 + (i % 20),
            )
            candles.append(candle)
            self.current_price = candle.close

        return candles

    def place_order(
        self,
        side: OrderSide,
        quantity: float,
        price: Optional[float] = None,
        order_type: str = "limit",
        symbol: str = "BTC-USD",
    ) -> Order:
        """
        Place a trading order (paper trading mode).

        Args:
            side: BUY or SELL
            quantity: Amount in BTC
            price: Limit price (optional for market orders)
            order_type: "limit" or "market"
            symbol: Trading pair

        Returns:
            Order object with order_id
        """
        if price is None and order_type == "limit":
            price = self.current_price

        # Validate position limits
        if side == OrderSide.BUY:
            required_usd = quantity * price if price else quantity * self.current_price
            if required_usd > self.balance_usd:
                self.logger.warning(
                    f"Insufficient USD balance for BUY: need ${required_usd:.2f}, "
                    f"have ${self.balance_usd:.2f}"
                )
                order_status = OrderStatus.REJECTED
            else:
                order_status = OrderStatus.OPEN
                # Simulate immediate fill for market orders
                if order_type == "market":
                    self.balance_usd -= required_usd
                    self.balance_btc += quantity
                    order_status = OrderStatus.FILLED
        else:  # SELL
            if quantity > self.balance_btc:
                self.logger.warning(
                    f"Insufficient BTC balance for SELL: need {quantity:.6f}, "
                    f"have {self.balance_btc:.6f}"
                )
                order_status = OrderStatus.REJECTED
            else:
                order_status = OrderStatus.OPEN
                # Simulate immediate fill for market orders
                if order_type == "market":
                    sell_amount_usd = quantity * (price or self.current_price)
                    self.balance_btc -= quantity
                    self.balance_usd += sell_amount_usd
                    order_status = OrderStatus.FILLED

        # Create order
        order_id = hashlib.md5(
            f"{side.value}-{quantity}-{datetime.now().isoformat()}".encode()
        ).hexdigest()[:16]

        order = Order(
            order_id=order_id,
            side=side,
            quantity=quantity,
            price=price or self.current_price,
            status=order_status,
            created_at=datetime.now(),
            filled_at=datetime.now() if order_status == OrderStatus.FILLED else None,
            filled_quantity=quantity if order_status == OrderStatus.FILLED else 0.0,
            average_fill_price=price or self.current_price,
        )

        self.orders[order_id] = order

        self.logger.info(
            f"Order placed: {side.value} {quantity:.6f} BTC @ ${price or self.current_price:.2f} - "
            f"Status: {order_status.value}"
        )

        return order

    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order status by order ID."""
        return self.orders.get(order_id)

    def get_account_balance(self) -> Account:
        """Get current account balance and equity."""
        total_equity = self.balance_usd + (self.balance_btc * self.current_price)
        self.max_equity = max(self.max_equity, total_equity)

        return Account(
            balance_usd=self.balance_usd,
            balance_btc=self.balance_btc,
            total_equity=total_equity,
            max_equity=self.max_equity,
            unrealized_pnl=total_equity - 110000.0,  # Starting equity
        )

    def get_open_orders(self) -> List[Order]:
        """Get all open orders."""
        return [o for o in self.orders.values() if o.status == OrderStatus.OPEN]

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order."""
        order = self.orders.get(order_id)
        if order and order.status == OrderStatus.OPEN:
            order.status = OrderStatus.CANCELLED
            self.logger.info(f"Order cancelled: {order_id}")
            return True
        return False

    def process_market_tick(self, price: float) -> None:
        """
        Process incoming market tick.

        Updates current price and fills any pending orders.
        """
        self.current_price = price

        # Fill any pending limit orders at this price
        for order_id, order in self.orders.items():
            if order.status == OrderStatus.OPEN:
                should_fill = False

                if order.side == OrderSide.BUY and price <= order.price:
                    should_fill = True
                elif order.side == OrderSide.SELL and price >= order.price:
                    should_fill = True

                if should_fill:
                    order.status = OrderStatus.FILLED
                    order.filled_at = datetime.now()
                    order.filled_quantity = order.quantity
                    order.average_fill_price = price

                    # Update balance
                    if order.side == OrderSide.BUY:
                        self.balance_usd -= order.quantity * price
                        self.balance_btc += order.quantity
                    else:
                        self.balance_btc -= order.quantity
                        self.balance_usd += order.quantity * price

                    self.logger.info(
                        f"Order filled: {order.side.value} {order.quantity:.6f} BTC @ ${price:.2f}"
                    )

    def get_position(self) -> Tuple[float, float]:
        """Get current position (BTC held, USD available)."""
        return self.balance_btc, self.balance_usd

    def get_drawdown_pct(self) -> float:
        """Calculate current drawdown percentage."""
        current_equity = self.balance_usd + (self.balance_btc * self.current_price)
        drawdown = (self.max_equity - current_equity) / self.max_equity * 100
        return max(0, drawdown)

    def reset_paper_account(self) -> None:
        """Reset paper trading account to initial state."""
        self.balance_btc = 10.0
        self.balance_usd = 100000.0
        self.current_price = 43000.0
        self.max_equity = self.balance_usd + (self.balance_btc * self.current_price)
        self.initial_equity = self.max_equity
        self.orders.clear()
        self.logger.info("Paper trading account reset")


class SandboxSimulator:
    """
    Simulates market data for paper trading without real API calls.
    Useful for backtesting and local development.
    """

    def __init__(self, start_price: float = 43000.0):
        """
        Initialize simulator.

        Args:
            start_price: Starting BTC price
        """
        self.current_price = start_price
        self.price_history = [start_price]
        self.volatility = 0.02  # 2% daily volatility

    def next_tick(self) -> float:
        """Generate next market price tick."""
        import random

        # Random walk with drift
        random_change = random.gauss(0, self.volatility)
        self.current_price *= 1 + random_change
        self.price_history.append(self.current_price)

        return self.current_price

    def set_regime(self, regime: str) -> None:
        """
        Set market regime for simulation.

        Args:
            regime: "trending_up", "trending_down", "choppy", "mean_reverting"
        """
        regime_volatilities = {
            "trending_up": (0.03, 0.001),  # higher drift, positive
            "trending_down": (0.03, -0.001),  # higher drift, negative
            "choppy": (0.05, 0.0),  # high volatility, no drift
            "mean_reverting": (0.01, 0.0),  # low volatility, no drift
        }

        if regime in regime_volatilities:
            self.volatility, self.drift = regime_volatilities[regime]

    def get_candles(self, granularity: int = 300, count: int = 100) -> List[Candle]:
        """Get simulated candle data."""
        candles = []
        for i in range(count):
            prices = self.price_history[i * 60 : (i + 1) * 60] or [
                self.price_history[-1]
            ]
            if prices:
                candle = Candle(
                    timestamp=int(datetime.now().timestamp())
                    - (count - i) * granularity,
                    open=prices[0],
                    high=max(prices),
                    low=min(prices),
                    close=prices[-1],
                    volume=float(len(prices)),
                )
                candles.append(candle)
        return candles
