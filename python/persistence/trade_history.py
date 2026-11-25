"""
Trade History & Performance Metrics - Layer 2 of Persistence
Tracks individual trades, calculates performance metrics, and maintains equity curves
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import List, Optional, Dict
import statistics


class TradeStatus(Enum):
    """Status of a trade"""

    OPEN = "open"
    CLOSED = "closed"
    CANCELLED = "cancelled"


@dataclass
class TradeRecord:
    """Represents a single trade record"""

    trade_id: str
    agent_id: str
    instrument: str
    entry_price: Decimal
    size: Decimal
    entry_time: datetime
    status: TradeStatus
    exit_price: Optional[Decimal] = None
    exit_time: Optional[datetime] = None
    pnl: Optional[Decimal] = None
    pnl_percent: Optional[Decimal] = None
    trading_regime: Optional[str] = None
    strategy: Optional[str] = None
    notes: Optional[str] = None

    def get_duration(self) -> Optional[timedelta]:
        """
        Calculate duration of the trade

        Returns:
            timedelta if trade is closed, None if open
        """
        if self.exit_time is None or self.status != TradeStatus.CLOSED:
            return None
        return self.exit_time - self.entry_time


@dataclass
class PerformanceMetrics:
    """Calculates and stores performance metrics from trades"""

    trades: List[TradeRecord]
    num_trades: int = field(init=False)
    num_winning_trades: int = field(init=False)
    num_losing_trades: int = field(init=False)
    win_rate: Decimal = field(init=False)
    total_pnl: Decimal = field(init=False)
    avg_pnl: Decimal = field(init=False)
    avg_win: Optional[Decimal] = field(init=False)
    avg_loss: Optional[Decimal] = field(init=False)
    profit_factor: Optional[Decimal] = field(init=False)
    max_consecutive_wins: int = field(init=False)
    max_consecutive_losses: int = field(init=False)
    roi: Optional[Decimal] = field(init=False)
    sharpe_ratio: Optional[Decimal] = field(init=False)
    max_drawdown: Optional[Decimal] = field(init=False)

    def __post_init__(self):
        """Calculate all metrics after initialization"""
        self._calculate_metrics()

    def _calculate_metrics(self) -> None:
        """Calculate all performance metrics"""
        # Basic counts
        self.num_trades = len(self.trades)

        if self.num_trades == 0:
            self.num_winning_trades = 0
            self.num_losing_trades = 0
            self.win_rate = Decimal("0")
            self.total_pnl = Decimal("0")
            self.avg_pnl = Decimal("0")
            self.avg_win = None
            self.avg_loss = None
            self.profit_factor = None
            self.max_consecutive_wins = 0
            self.max_consecutive_losses = 0
            self.roi = None
            self.sharpe_ratio = None
            self.max_drawdown = Decimal("0")
            return

        # Count wins/losses
        closed_trades = [t for t in self.trades if t.status == TradeStatus.CLOSED]
        self.num_winning_trades = sum(
            1 for t in closed_trades if t.pnl and t.pnl > Decimal("0")
        )
        self.num_losing_trades = sum(
            1 for t in closed_trades if t.pnl and t.pnl < Decimal("0")
        )

        # Win rate
        if self.num_trades > 0:
            self.win_rate = (
                Decimal(self.num_winning_trades) / Decimal(self.num_trades)
            ) * Decimal("100")
        else:
            self.win_rate = Decimal("0")

        # Total and average PnL
        pnl_values = [t.pnl for t in closed_trades if t.pnl is not None]
        self.total_pnl = sum(pnl_values) if pnl_values else Decimal("0")

        if closed_trades:
            self.avg_pnl = self.total_pnl / Decimal(len(closed_trades))
        else:
            self.avg_pnl = Decimal("0")

        # Average win and loss
        winning_trades = [
            t.pnl for t in closed_trades if t.pnl and t.pnl > Decimal("0")
        ]
        losing_trades = [t.pnl for t in closed_trades if t.pnl and t.pnl < Decimal("0")]

        if winning_trades:
            self.avg_win = sum(winning_trades) / Decimal(len(winning_trades))
        else:
            self.avg_win = None

        if losing_trades:
            self.avg_loss = sum(losing_trades) / Decimal(len(losing_trades))
        else:
            self.avg_loss = None

        # Profit factor
        if losing_trades:
            gross_wins = sum(winning_trades) if winning_trades else Decimal("0")
            gross_losses = abs(sum(losing_trades))
            if gross_losses != Decimal("0"):
                self.profit_factor = gross_wins / gross_losses
            else:
                self.profit_factor = None
        else:
            self.profit_factor = None if not winning_trades else Decimal("999999")

        # Consecutive wins/losses
        self.max_consecutive_wins = self._calculate_max_consecutive_wins(closed_trades)
        self.max_consecutive_losses = self._calculate_max_consecutive_losses(
            closed_trades
        )

        # ROI calculation
        self.roi = self._calculate_roi()

        # Sharpe ratio
        self.sharpe_ratio = self._calculate_sharpe_ratio()

        # Maximum drawdown
        self.max_drawdown = self._calculate_max_drawdown()

    def _calculate_max_consecutive_wins(self, trades: List[TradeRecord]) -> int:
        """Calculate maximum consecutive winning trades"""
        if not trades:
            return 0

        max_wins = 0
        current_wins = 0

        for trade in trades:
            if trade.pnl and trade.pnl > Decimal("0"):
                current_wins += 1
                max_wins = max(max_wins, current_wins)
            else:
                current_wins = 0

        return max_wins

    def _calculate_max_consecutive_losses(self, trades: List[TradeRecord]) -> int:
        """Calculate maximum consecutive losing trades"""
        if not trades:
            return 0

        max_losses = 0
        current_losses = 0

        for trade in trades:
            if trade.pnl and trade.pnl < Decimal("0"):
                current_losses += 1
                max_losses = max(max_losses, current_losses)
            else:
                current_losses = 0

        return max_losses

    def _calculate_roi(self) -> Optional[Decimal]:
        """Calculate return on investment"""
        if self.num_trades == 0:
            return None

        # Calculate total capital invested
        total_capital = Decimal("0")
        for trade in self.trades:
            if trade.entry_price and trade.size:
                total_capital += trade.entry_price * trade.size

        if total_capital == Decimal("0"):
            return None

        return (self.total_pnl / total_capital) * Decimal("100")

    def _calculate_sharpe_ratio(
        self, risk_free_rate: Decimal = Decimal("0.02")
    ) -> Optional[Decimal]:
        """
        Calculate Sharpe ratio

        Args:
            risk_free_rate: Annual risk-free rate (default 2%)

        Returns:
            Sharpe ratio or None if insufficient data
        """
        if self.num_trades < 2:
            return None

        # Get PnL returns
        closed_trades = [t for t in self.trades if t.status == TradeStatus.CLOSED]
        pnl_values = [t.pnl for t in closed_trades if t.pnl is not None]

        if len(pnl_values) < 2:
            return None

        # Calculate returns (PnL / entry value)
        returns = []
        for trade in closed_trades:
            if trade.pnl and trade.entry_price and trade.size:
                entry_value = trade.entry_price * trade.size
                if entry_value != Decimal("0"):
                    ret = trade.pnl / entry_value
                    returns.append(ret)

        if len(returns) < 2:
            return None

        # Calculate mean return
        mean_return = sum(returns) / Decimal(len(returns))

        # Calculate standard deviation
        variance = sum((r - mean_return) ** 2 for r in returns) / Decimal(len(returns))
        std_dev = variance.sqrt()

        if std_dev == Decimal("0"):
            return None

        # Sharpe ratio = (mean_return - risk_free_rate) / std_dev
        # Annualize for approximately 252 trading days
        sharpe = ((mean_return - risk_free_rate) / std_dev) * Decimal("252").sqrt()

        return sharpe

    def _calculate_max_drawdown(self) -> Decimal:
        """Calculate maximum drawdown from equity curve"""
        if not self.trades:
            return Decimal("0")

        # Build equity curve
        equity_curve = [Decimal("0")]
        for trade in self.trades:
            if trade.pnl is not None:
                equity_curve.append(equity_curve[-1] + trade.pnl)

        # Find max drawdown
        peak = equity_curve[0]
        max_dd = Decimal("0")

        for value in equity_curve[1:]:
            if value > peak:
                peak = value
            drawdown = (value - peak) / peak if peak != Decimal("0") else Decimal("0")
            if drawdown < max_dd:
                max_dd = drawdown

        return max_dd


class TradeHistory:
    """In-memory trade history storage with performance metrics"""

    def __init__(self):
        """Initialize empty trade history"""
        self.trades: List[TradeRecord] = []

    def add_trade(self, trade: TradeRecord) -> None:
        """
        Add a trade to the history

        Args:
            trade: TradeRecord to add
        """
        self.trades.append(trade)

    def get_trade(self, trade_id: str) -> Optional[TradeRecord]:
        """
        Get a trade by ID

        Args:
            trade_id: ID of the trade to retrieve

        Returns:
            TradeRecord if found, None otherwise
        """
        for trade in self.trades:
            if trade.trade_id == trade_id:
                return trade
        return None

    def count(self) -> int:
        """
        Get total number of trades

        Returns:
            Number of trades in history
        """
        return len(self.trades)

    def get_trades_by_agent(self, agent_id: str) -> List[TradeRecord]:
        """
        Get all trades by a specific agent

        Args:
            agent_id: Agent ID to filter by

        Returns:
            List of trades for the agent
        """
        return [t for t in self.trades if t.agent_id == agent_id]

    def get_trades_by_instrument(self, instrument: str) -> List[TradeRecord]:
        """
        Get all trades for a specific instrument

        Args:
            instrument: Instrument symbol to filter by

        Returns:
            List of trades for the instrument
        """
        return [t for t in self.trades if t.instrument == instrument]

    def get_trades_by_time_range(
        self, start: datetime, end: datetime
    ) -> List[TradeRecord]:
        """
        Get trades within a time range

        Args:
            start: Start time (inclusive)
            end: End time (inclusive)

        Returns:
            List of trades in the time range
        """
        return [t for t in self.trades if start <= t.entry_time <= end]

    def get_closed_trades(self) -> List[TradeRecord]:
        """
        Get all closed trades

        Returns:
            List of closed trades
        """
        return [t for t in self.trades if t.status == TradeStatus.CLOSED]

    def get_open_trades(self) -> List[TradeRecord]:
        """
        Get all open trades

        Returns:
            List of open trades
        """
        return [t for t in self.trades if t.status == TradeStatus.OPEN]

    def get_metrics(self) -> PerformanceMetrics:
        """
        Get performance metrics for all trades

        Returns:
            PerformanceMetrics object
        """
        return PerformanceMetrics(trades=self.trades)

    def get_metrics_by_agent(self, agent_id: str) -> PerformanceMetrics:
        """
        Get performance metrics for a specific agent

        Args:
            agent_id: Agent ID to filter by

        Returns:
            PerformanceMetrics for the agent's trades
        """
        agent_trades = self.get_trades_by_agent(agent_id)
        return PerformanceMetrics(trades=agent_trades)

    def get_metrics_by_instrument(self, instrument: str) -> PerformanceMetrics:
        """
        Get performance metrics for a specific instrument

        Args:
            instrument: Instrument to filter by

        Returns:
            PerformanceMetrics for the instrument's trades
        """
        instrument_trades = self.get_trades_by_instrument(instrument)
        return PerformanceMetrics(trades=instrument_trades)

    def get_equity_curve(self, initial_balance: Decimal) -> List[Decimal]:
        """
        Calculate equity curve over time

        Args:
            initial_balance: Starting balance

        Returns:
            List of equity values over time
        """
        equity_curve = [initial_balance]
        current_equity = initial_balance

        for trade in self.trades:
            if trade.pnl is not None:
                current_equity += trade.pnl
                equity_curve.append(current_equity)

        return equity_curve
