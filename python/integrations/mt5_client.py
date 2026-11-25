"""
MetaTrader 5 (MT5) Demo Account Integration

Connects to MT5 Demo trading accounts for Forex and CFD trading.
Provides market data streaming, order execution, and account management.

NOTE: This requires MT5 terminal to be running and Python installed via MT5's Python module.
For demo purposes, this provides a simulation layer that mimics MT5 behavior.
"""

import asyncio
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import os


class MT5OrderType(Enum):
    """MT5 Order types"""
    BUY = "BUY"
    SELL = "SELL"
    BUY_LIMIT = "BUY_LIMIT"
    SELL_LIMIT = "SELL_LIMIT"
    BUY_STOP = "BUY_STOP"
    SELL_STOP = "SELL_STOP"


class MT5OrderStatus(Enum):
    """MT5 Order status"""
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PENDING = "PENDING"
    REJECTED = "REJECTED"


@dataclass
class MT5Candle:
    """OHLCV candle data for MT5"""
    time: int  # Unix timestamp
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    spread: int
    real_volume: int


@dataclass
class MT5Order:
    """MT5 Order record"""
    ticket: str
    symbol: str
    type: MT5OrderType
    volume: float
    open_price: float
    current_price: float
    sl: Optional[float] = None  # Stop Loss
    tp: Optional[float] = None  # Take Profit
    status: MT5OrderStatus = MT5OrderStatus.OPEN
    open_time: Optional[datetime] = None
    close_time: Optional[datetime] = None
    commission: float = 0.0
    swap: float = 0.0
    profit: float = 0.0
    magic: int = 0  # Magic number for order identification


@dataclass
class MT5AccountInfo:
    """MT5 Account information"""
    login: int
    server: str
    account_type: str  # DEMO, REAL, etc.
    balance: float
    credit: float
    profit: float
    equity: float
    margin: float
    margin_free: float
    margin_level: float
    currency: str
    company: str
    name: str
    leverage: int
    max_orders: int
    trade_allowed: bool


class MT5Client:
    """
    Connects to MetaTrader 5 Demo Account.
    
    Provides:
    - Market data streaming (Forex, CFDs, Indices)
    - Order placement and management (Limit, Stop, Market)
    - Account balance and position tracking
    - Demo account simulation with virtual funds
    
    DEMO MODE: All trades are simulated, no real money is involved.
    """

    # Supported symbols for DEMO account
    SUPPORTED_SYMBOLS = {
        # Forex pairs
        "EURUSD": {"description": "Euro vs USD", "type": "forex", "pip_value": 0.0001},
        "GBPUSD": {"description": "GBP vs USD", "type": "forex", "pip_value": 0.0001},
        "USDJPY": {"description": "USD vs JPY", "type": "forex", "pip_value": 0.01},
        "AUDUSD": {"description": "AUD vs USD", "type": "forex", "pip_value": 0.0001},
        "USDCAD": {"description": "USD vs CAD", "type": "forex", "pip_value": 0.0001},
        "NZDUSD": {"description": "NZD vs USD", "type": "forex", "pip_value": 0.0001},
        
        # CFD Indices
        "GER40": {"description": "DAX Index", "type": "cfd_index"},
        "US30": {"description": "Dow Jones 30", "type": "cfd_index"},
        "UK100": {"description": "FTSE 100", "type": "cfd_index"},
        "JP225": {"description": "Nikkei 225", "type": "cfd_index"},
        
        # CFD Commodities
        "XAUUSD": {"description": "Gold vs USD", "type": "cfd_commodity", "pip_value": 0.01},
        "XAGUSD": {"description": "Silver vs USD", "type": "cfd_commodity", "pip_value": 0.0001},
        "BRENT": {"description": "Brent Oil", "type": "cfd_commodity"},
        "WTIUSD": {"description": "WTI Oil", "type": "cfd_commodity"},
    }

    def __init__(
        self,
        login: int = 1000000,
        password: str = "demo",
        server: str = "DEMO",
        demo: bool = True,
        initial_balance: float = 100000.0,
        leverage: int = 100,
    ):
        """
        Initialize MT5 Demo Client.

        Args:
            login: MT5 Account login (demo account number)
            password: MT5 Account password
            server: MT5 Server (DEMO, etc.)
            demo: Use demo account (always True for safety)
            initial_balance: Initial account balance in USD
            leverage: Account leverage (1:100 is standard for DEMO)
        """
        self.login = login
        self.password = password
        self.server = server
        self.demo = demo
        self.leverage = leverage
        self.logger = logging.getLogger("MT5Client")

        # Demo account state
        self.initial_balance = initial_balance
        self.balance = initial_balance
        self.credit = 0.0
        self.orders: Dict[str, MT5Order] = {}
        self.closed_orders: List[MT5Order] = []
        self.current_prices: Dict[str, float] = {
            "EURUSD": 1.0850,
            "GBPUSD": 1.2650,
            "USDJPY": 145.50,
            "AUDUSD": 0.6750,
            "USDCAD": 1.3550,
            "NZDUSD": 0.6150,
            "GER40": 18500.0,
            "US30": 38500.0,
            "UK100": 8250.0,
            "JP225": 32500.0,
            "XAUUSD": 2050.0,
            "XAGUSD": 24.50,
            "BRENT": 85.0,
            "WTIUSD": 78.0,
        }
        self.order_counter = 1000

        if not demo:
            self.logger.warning(
                "WARNING: MT5Client initialized with demo=False. "
                "Demo mode is REQUIRED for safety. Forcing demo=True."
            )
            self.demo = True

        self.logger.info(
            f"MT5 Demo Account initialized | "
            f"Login: {self.login} | Server: {self.server} | "
            f"Balance: ${self.initial_balance:,.2f} USD | "
            f"Leverage: 1:{self.leverage}"
        )

    def get_account_info(self) -> MT5AccountInfo:
        """Get current account information"""
        profit = sum(order.profit for order in self.orders.values())
        equity = self.balance + profit

        return MT5AccountInfo(
            login=self.login,
            server=self.server,
            account_type="DEMO",
            balance=self.balance,
            credit=self.credit,
            profit=profit,
            equity=equity,
            margin=self._calculate_margin(),
            margin_free=self._calculate_margin_free(equity),
            margin_level=self._calculate_margin_level(equity),
            currency="USD",
            company="MetaQuotes Software Corp.",
            name="Demo Account",
            leverage=self.leverage,
            max_orders=250,
            trade_allowed=True,
        )

    def _calculate_margin(self) -> float:
        """Calculate used margin"""
        margin = 0.0
        for order in self.orders.values():
            if order.type in [MT5OrderType.BUY, MT5OrderType.SELL]:
                position_value = order.volume * order.open_price
                margin += position_value / self.leverage
        return margin

    def _calculate_margin_free(self, equity: float) -> float:
        """Calculate free margin"""
        return equity - self._calculate_margin()

    def _calculate_margin_level(self, equity: float) -> float:
        """Calculate margin level percentage"""
        margin = self._calculate_margin()
        if margin == 0:
            return 0.0
        return (equity / margin) * 100

    def get_symbol_info(self, symbol: str) -> Optional[Dict]:
        """Get symbol information"""
        if symbol not in self.SUPPORTED_SYMBOLS:
            self.logger.warning(f"Symbol {symbol} not found in supported symbols")
            return None

        info = self.SUPPORTED_SYMBOLS[symbol].copy()
        info["symbol"] = symbol
        info["bid"] = self.current_prices.get(symbol, 0.0)
        info["ask"] = self.current_prices.get(symbol, 0.0) + 0.0005
        info["last"] = self.current_prices.get(symbol, 0.0)

        return info

    async def place_order(
        self,
        symbol: str,
        order_type: MT5OrderType,
        volume: float,
        price: Optional[float] = None,
        sl: Optional[float] = None,
        tp: Optional[float] = None,
        magic: int = 0,
        comment: str = "",
    ) -> Optional[str]:
        """
        Place a demo order on MT5.
        
        Args:
            symbol: Trading symbol (e.g., "EURUSD")
            order_type: Order type (BUY, SELL, BUY_LIMIT, etc.)
            volume: Order volume/lot size
            price: Order price (for limit orders)
            sl: Stop loss price
            tp: Take profit price
            magic: Magic number for order identification
            comment: Order comment
            
        Returns:
            Order ticket (ID) if successful, None if failed
        """
        if symbol not in self.SUPPORTED_SYMBOLS:
            self.logger.error(f"❌ Symbol {symbol} not supported")
            return None

        current_price = self.current_prices.get(symbol, 0.0)
        if current_price == 0:
            self.logger.error(f"❌ No price data for {symbol}")
            return None

        # Check margin availability
        required_margin = (volume * current_price) / self.leverage
        account_info = self.get_account_info()

        if required_margin > account_info.margin_free:
            self.logger.error(
                f"❌ Insufficient margin for {symbol}: "
                f"required ${required_margin:,.2f}, "
                f"available ${account_info.margin_free:,.2f}"
            )
            return None

        # Create order
        ticket = str(self.order_counter)
        self.order_counter += 1

        order = MT5Order(
            ticket=ticket,
            symbol=symbol,
            type=order_type,
            volume=volume,
            open_price=price or current_price,
            current_price=current_price,
            sl=sl,
            tp=tp,
            status=MT5OrderStatus.OPEN,
            open_time=datetime.now(),
            magic=magic,
        )

        self.orders[ticket] = order
        sl_str = f"${sl:.5f}" if sl else "None"
        tp_str = f"${tp:.5f}" if tp else "None"
        self.logger.info(
            f"Order placed | Ticket: {ticket} | {order_type.value} {volume} {symbol} "
            f"@ ${order.open_price:.5f} | SL: {sl_str} | TP: {tp_str}"
        )

        return ticket

    async def close_order(self, ticket: str, price: Optional[float] = None) -> bool:
        """Close an open order"""
        if ticket not in self.orders:
            self.logger.error(f"❌ Order {ticket} not found")
            return False

        order = self.orders[ticket]
        close_price = price or self.current_prices.get(order.symbol, order.current_price)

        # Calculate P&L
        if order.type == MT5OrderType.BUY:
            order.profit = order.volume * (close_price - order.open_price)
        else:  # SELL
            order.profit = order.volume * (order.open_price - close_price)

        order.status = MT5OrderStatus.CLOSED
        order.close_time = datetime.now()

        # Update balance
        self.balance += order.profit

        self.closed_orders.append(order)
        del self.orders[ticket]

        self.logger.info(
            f"Order closed | Ticket: {ticket} | P&L: ${order.profit:+.2f} | "
            f"Balance: ${self.balance:,.2f}"
        )

        return True

    def update_prices(self, prices: Dict[str, float]) -> None:
        """Update current market prices (for demo simulation)"""
        for symbol, price in prices.items():
            if symbol in self.current_prices:
                self.current_prices[symbol] = price
                # Update order current prices
                for order in self.orders.values():
                    if order.symbol == symbol:
                        order.current_price = price

    def get_open_orders(self) -> List[MT5Order]:
        """Get all open orders"""
        return list(self.orders.values())

    def get_closed_orders(self, limit: int = 100) -> List[MT5Order]:
        """Get closed orders"""
        return self.closed_orders[-limit:]

    def get_positions(self) -> Dict[str, Dict]:
        """Get current positions by symbol"""
        positions = {}
        for order in self.orders.values():
            symbol = order.symbol
            if symbol not in positions:
                positions[symbol] = {
                    "volume": 0.0,
                    "profit": 0.0,
                    "open_price": 0.0,
                    "current_price": order.current_price,
                }

            if order.type == MT5OrderType.BUY:
                positions[symbol]["volume"] += order.volume
            else:
                positions[symbol]["volume"] -= order.volume

            positions[symbol]["profit"] += order.profit
            positions[symbol]["open_price"] = order.open_price

        return positions

    def get_account_stats(self) -> Dict:
        """Get account statistics"""
        account = self.get_account_info()
        positions = self.get_positions()

        total_volume = sum(abs(pos["volume"]) for pos in positions.values())
        total_profit = sum(pos["profit"] for pos in positions.values())

        return {
            "account_type": "DEMO",
            "login": self.login,
            "balance": account.balance,
            "equity": account.equity,
            "profit": account.profit,
            "margin_level": account.margin_level,
            "open_orders": len(self.orders),
            "closed_orders": len(self.closed_orders),
            "total_volume": total_volume,
            "total_profit": total_profit,
            "positions": positions,
        }


# Global MT5 client instance
_mt5_client: Optional[MT5Client] = None


def get_mt5_client(
    login: int = 1000000,
    password: str = "demo",
    server: str = "DEMO",
    initial_balance: float = 100000.0,
    leverage: int = 100,
) -> MT5Client:
    """Get or create MT5 demo client instance"""
    global _mt5_client

    if _mt5_client is None:
        _mt5_client = MT5Client(
            login=login,
            password=password,
            server=server,
            demo=True,  # Always demo for safety
            initial_balance=initial_balance,
            leverage=leverage,
        )

    return _mt5_client
