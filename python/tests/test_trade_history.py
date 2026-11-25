"""
Test suite for Trade History & Performance Metrics (Layer 2 of Persistence)
TDD: All tests written first, then implementation follows
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List

from python.persistence.trade_history import (
    TradeRecord,
    TradeStatus,
    PerformanceMetrics,
    TradeHistory,
)


class TestTradeRecord:
    """Tests for TradeRecord dataclass"""

    def test_trade_record_creation_complete(self):
        """Test creating a TradeRecord with all fields"""
        entry_time = datetime.now()
        exit_time = entry_time + timedelta(hours=1)

        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=entry_time,
            exit_time=exit_time,
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
            pnl_percent=Decimal("0.58"),
            trading_regime="uptrend",
            strategy="dca",
            notes="Test trade",
        )

        assert trade.trade_id == "trade_001"
        assert trade.agent_id == "agent_001"
        assert trade.instrument == "BTC-USD"
        assert trade.entry_price == Decimal("43000.00")
        assert trade.exit_price == Decimal("43500.00")
        assert trade.size == Decimal("0.5")
        assert trade.pnl == Decimal("250.00")
        assert trade.status == TradeStatus.CLOSED

    def test_trade_record_creation_minimal(self):
        """Test creating a TradeRecord with minimal required fields"""
        entry_time = datetime.now()

        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            size=Decimal("0.5"),
            entry_time=entry_time,
            status=TradeStatus.OPEN,
        )

        assert trade.trade_id == "trade_001"
        assert trade.exit_price is None
        assert trade.exit_time is None
        assert trade.pnl is None
        assert trade.pnl_percent is None

    def test_trade_record_duration_calculation(self):
        """Test calculating trade duration"""
        entry_time = datetime.now()
        exit_time = entry_time + timedelta(hours=2, minutes=30)

        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=entry_time,
            exit_time=exit_time,
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
        )

        duration = trade.get_duration()
        assert duration == timedelta(hours=2, minutes=30)

    def test_trade_record_duration_open_trade(self):
        """Test that open trade returns None for duration"""
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            size=Decimal("0.5"),
            entry_time=datetime.now(),
            status=TradeStatus.OPEN,
        )

        assert trade.get_duration() is None

    def test_trade_status_enum(self):
        """Test all TradeStatus enum values"""
        assert TradeStatus.OPEN
        assert TradeStatus.CLOSED
        assert TradeStatus.CANCELLED


class TestPerformanceMetrics:
    """Tests for PerformanceMetrics calculation"""

    @pytest.fixture
    def sample_trades(self) -> List[TradeRecord]:
        """Create sample trades for testing"""
        base_time = datetime.now()
        trades = []

        # Winning trade: $500 PnL
        trades.append(
            TradeRecord(
                trade_id="trade_001",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("43500.00"),
                size=Decimal("0.5"),
                entry_time=base_time,
                exit_time=base_time + timedelta(hours=1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00"),
                pnl_percent=Decimal("0.58"),
            )
        )

        # Losing trade: -$200 PnL
        trades.append(
            TradeRecord(
                trade_id="trade_002",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43500.00"),
                exit_price=Decimal("43300.00"),
                size=Decimal("0.5"),
                entry_time=base_time + timedelta(hours=2),
                exit_time=base_time + timedelta(hours=3),
                status=TradeStatus.CLOSED,
                pnl=Decimal("-100.00"),
                pnl_percent=Decimal("-0.23"),
            )
        )

        # Another winning trade: $400 PnL
        trades.append(
            TradeRecord(
                trade_id="trade_003",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43300.00"),
                exit_price=Decimal("43600.00"),
                size=Decimal("0.5"),
                entry_time=base_time + timedelta(hours=4),
                exit_time=base_time + timedelta(hours=5),
                status=TradeStatus.CLOSED,
                pnl=Decimal("150.00"),
                pnl_percent=Decimal("0.35"),
            )
        )

        return trades

    def test_win_rate_calculation(self, sample_trades):
        """Test win rate calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # 2 winning trades out of 3 = 66.666...%
        assert round(float(metrics.win_rate), 2) == 66.67

    def test_total_pnl_calculation(self, sample_trades):
        """Test total PnL calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        expected_pnl = Decimal("250.00") + Decimal("-100.00") + Decimal("150.00")
        assert metrics.total_pnl == expected_pnl

    def test_average_pnl_calculation(self, sample_trades):
        """Test average PnL per trade"""
        metrics = PerformanceMetrics(trades=sample_trades)
        expected_avg = (
            Decimal("250.00") + Decimal("-100.00") + Decimal("150.00")
        ) / Decimal("3")
        assert metrics.avg_pnl == expected_avg

    def test_num_trades(self, sample_trades):
        """Test number of trades"""
        metrics = PerformanceMetrics(trades=sample_trades)
        assert metrics.num_trades == 3

    def test_num_winning_trades(self, sample_trades):
        """Test counting winning trades"""
        metrics = PerformanceMetrics(trades=sample_trades)
        assert metrics.num_winning_trades == 2

    def test_num_losing_trades(self, sample_trades):
        """Test counting losing trades"""
        metrics = PerformanceMetrics(trades=sample_trades)
        assert metrics.num_losing_trades == 1

    def test_avg_win(self, sample_trades):
        """Test average winning trade calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        expected_avg_win = (Decimal("250.00") + Decimal("150.00")) / Decimal("2")
        assert metrics.avg_win == expected_avg_win

    def test_avg_loss(self, sample_trades):
        """Test average losing trade calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # Only one losing trade: -100
        assert metrics.avg_loss == Decimal("-100.00")

    def test_profit_factor(self, sample_trades):
        """Test profit factor calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # Profit factor = gross wins / gross losses
        # Gross wins = 250 + 150 = 400
        # Gross losses = 100
        expected_pf = Decimal("400") / Decimal("100")
        assert metrics.profit_factor == expected_pf

    def test_max_consecutive_wins(self, sample_trades):
        """Test max consecutive wins tracking"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # First trade wins, second loses, third wins = max 1
        assert metrics.max_consecutive_wins >= 1

    def test_max_consecutive_losses(self, sample_trades):
        """Test max consecutive losses tracking"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # Can't have 2 consecutive losses with only 1 losing trade
        assert metrics.max_consecutive_losses <= 1

    def test_roi_calculation(self, sample_trades):
        """Test ROI calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # Initial investment = 43000 * 0.5 = 21500 per trade
        # Total PnL = 300
        # ROI should be calculable
        assert metrics.roi is not None

    def test_metrics_with_no_trades(self):
        """Test metrics with empty trade list"""
        metrics = PerformanceMetrics(trades=[])
        assert metrics.num_trades == 0
        assert metrics.win_rate == Decimal("0")
        assert metrics.total_pnl == Decimal("0")

    def test_metrics_with_only_winning_trades(self):
        """Test metrics with only winning trades"""
        base_time = datetime.now()
        trades = [
            TradeRecord(
                trade_id="trade_001",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("43500.00"),
                size=Decimal("1.0"),
                entry_time=base_time,
                exit_time=base_time + timedelta(hours=1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("500.00"),
                pnl_percent=Decimal("1.16"),
            ),
            TradeRecord(
                trade_id="trade_002",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43500.00"),
                exit_price=Decimal("44000.00"),
                size=Decimal("1.0"),
                entry_time=base_time + timedelta(hours=2),
                exit_time=base_time + timedelta(hours=3),
                status=TradeStatus.CLOSED,
                pnl=Decimal("500.00"),
                pnl_percent=Decimal("1.15"),
            ),
        ]

        metrics = PerformanceMetrics(trades=trades)
        assert metrics.win_rate == Decimal("100.00")
        assert metrics.num_losing_trades == 0
        assert metrics.profit_factor > 0

    def test_metrics_with_only_losing_trades(self):
        """Test metrics with only losing trades"""
        base_time = datetime.now()
        trades = [
            TradeRecord(
                trade_id="trade_001",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("42500.00"),
                size=Decimal("1.0"),
                entry_time=base_time,
                exit_time=base_time + timedelta(hours=1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("-500.00"),
                pnl_percent=Decimal("-1.16"),
            ),
        ]

        metrics = PerformanceMetrics(trades=trades)
        assert metrics.win_rate == Decimal("0.00")
        assert metrics.num_winning_trades == 0

    def test_sharpe_ratio_calculation(self, sample_trades):
        """Test Sharpe ratio calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # Sharpe ratio requires returns to calculate
        # It should be calculable as long as we have multiple trades
        assert metrics.sharpe_ratio is not None

    def test_max_drawdown_calculation(self, sample_trades):
        """Test maximum drawdown calculation"""
        metrics = PerformanceMetrics(trades=sample_trades)
        # Max drawdown should be calculable from the trades
        assert metrics.max_drawdown is not None
        # Drawdown should be non-positive
        assert metrics.max_drawdown <= Decimal("0")


class TestTradeHistory:
    """Tests for TradeHistory persistence"""

    @pytest.fixture
    def history(self) -> TradeHistory:
        """Create a fresh TradeHistory instance"""
        return TradeHistory()

    def test_history_creation(self, history):
        """Test TradeHistory is created empty"""
        assert len(history.trades) == 0
        assert history.count() == 0

    def test_add_trade(self, history):
        """Test adding a single trade"""
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=datetime.now(),
            exit_time=datetime.now() + timedelta(hours=1),
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
        )

        history.add_trade(trade)
        assert history.count() == 1
        assert history.trades[0] == trade

    def test_add_multiple_trades(self, history):
        """Test adding multiple trades"""
        base_time = datetime.now()
        for i in range(5):
            trade = TradeRecord(
                trade_id=f"trade_{i:03d}",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00") + (i * Decimal("100")),
                exit_price=Decimal("43500.00") + (i * Decimal("100")),
                size=Decimal("0.5"),
                entry_time=base_time + timedelta(hours=i),
                exit_time=base_time + timedelta(hours=i + 1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00"),
            )
            history.add_trade(trade)

        assert history.count() == 5

    def test_get_trade_by_id(self, history):
        """Test retrieving a trade by ID"""
        trade = TradeRecord(
            trade_id="trade_001",
            agent_id="agent_001",
            instrument="BTC-USD",
            entry_price=Decimal("43000.00"),
            exit_price=Decimal("43500.00"),
            size=Decimal("0.5"),
            entry_time=datetime.now(),
            exit_time=datetime.now() + timedelta(hours=1),
            status=TradeStatus.CLOSED,
            pnl=Decimal("250.00"),
        )

        history.add_trade(trade)
        retrieved = history.get_trade("trade_001")
        assert retrieved == trade

    def test_get_trade_by_id_not_found(self, history):
        """Test retrieving non-existent trade returns None"""
        retrieved = history.get_trade("non_existent")
        assert retrieved is None

    def test_trades_by_agent(self, history):
        """Test filtering trades by agent"""
        base_time = datetime.now()

        # Agent 001 trades
        for i in range(3):
            history.add_trade(
                TradeRecord(
                    trade_id=f"agent001_trade_{i}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=Decimal("43500.00"),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("250.00"),
                )
            )

        # Agent 002 trades
        for i in range(2):
            history.add_trade(
                TradeRecord(
                    trade_id=f"agent002_trade_{i}",
                    agent_id="agent_002",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=Decimal("43300.00"),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("150.00"),
                )
            )

        agent001_trades = history.get_trades_by_agent("agent_001")
        assert len(agent001_trades) == 3

        agent002_trades = history.get_trades_by_agent("agent_002")
        assert len(agent002_trades) == 2

    def test_trades_by_instrument(self, history):
        """Test filtering trades by instrument"""
        base_time = datetime.now()

        # BTC trades
        for i in range(3):
            history.add_trade(
                TradeRecord(
                    trade_id=f"btc_trade_{i}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=Decimal("43500.00"),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("250.00"),
                )
            )

        # ETH trades
        for i in range(2):
            history.add_trade(
                TradeRecord(
                    trade_id=f"eth_trade_{i}",
                    agent_id="agent_001",
                    instrument="ETH-USD",
                    entry_price=Decimal("2300.00"),
                    exit_price=Decimal("2350.00"),
                    size=Decimal("1.0"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("50.00"),
                )
            )

        btc_trades = history.get_trades_by_instrument("BTC-USD")
        assert len(btc_trades) == 3

        eth_trades = history.get_trades_by_instrument("ETH-USD")
        assert len(eth_trades) == 2

    def test_trades_by_time_range(self, history):
        """Test filtering trades by time range"""
        base_time = datetime.now()

        for i in range(10):
            history.add_trade(
                TradeRecord(
                    trade_id=f"trade_{i:02d}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=Decimal("43500.00"),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("250.00"),
                )
            )

        start = base_time + timedelta(hours=2)
        end = base_time + timedelta(hours=5)

        trades_in_range = history.get_trades_by_time_range(start, end)
        assert len(trades_in_range) >= 3  # At least trades 2, 3, 4

        for trade in trades_in_range:
            assert start <= trade.entry_time <= end

    def test_closed_trades(self, history):
        """Test filtering closed trades"""
        base_time = datetime.now()

        # Add closed trade
        history.add_trade(
            TradeRecord(
                trade_id="closed_1",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("43500.00"),
                size=Decimal("0.5"),
                entry_time=base_time,
                exit_time=base_time + timedelta(hours=1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00"),
            )
        )

        # Add open trade
        history.add_trade(
            TradeRecord(
                trade_id="open_1",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43500.00"),
                size=Decimal("0.5"),
                entry_time=base_time + timedelta(hours=1),
                status=TradeStatus.OPEN,
            )
        )

        closed = history.get_closed_trades()
        assert len(closed) == 1
        assert closed[0].status == TradeStatus.CLOSED

    def test_open_trades(self, history):
        """Test filtering open trades"""
        base_time = datetime.now()

        # Add closed trade
        history.add_trade(
            TradeRecord(
                trade_id="closed_1",
                agent_id="agent_001",
                instrument="BTC-USD",
                entry_price=Decimal("43000.00"),
                exit_price=Decimal("43500.00"),
                size=Decimal("0.5"),
                entry_time=base_time,
                exit_time=base_time + timedelta(hours=1),
                status=TradeStatus.CLOSED,
                pnl=Decimal("250.00"),
            )
        )

        # Add open trades
        for i in range(2):
            history.add_trade(
                TradeRecord(
                    trade_id=f"open_{i}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43500.00") + (i * Decimal("100")),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.OPEN,
                )
            )

        open_trades = history.get_open_trades()
        assert len(open_trades) == 2
        for trade in open_trades:
            assert trade.status == TradeStatus.OPEN

    def test_metrics_all_trades(self, history):
        """Test getting performance metrics for all trades"""
        base_time = datetime.now()

        # Add some trades
        for i in range(5):
            pnl = Decimal("250.00") if i % 2 == 0 else Decimal("-100.00")
            history.add_trade(
                TradeRecord(
                    trade_id=f"trade_{i}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=(
                        Decimal("43500.00") if i % 2 == 0 else Decimal("42900.00")
                    ),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=pnl,
                )
            )

        metrics = history.get_metrics()
        assert metrics.num_trades == 5

    def test_metrics_by_agent(self, history):
        """Test getting performance metrics by agent"""
        base_time = datetime.now()

        # Agent 001 trades
        for i in range(3):
            history.add_trade(
                TradeRecord(
                    trade_id=f"agent001_trade_{i}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=Decimal("43500.00"),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("250.00"),
                )
            )

        # Agent 002 trades
        for i in range(2):
            history.add_trade(
                TradeRecord(
                    trade_id=f"agent002_trade_{i}",
                    agent_id="agent_002",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=Decimal("42900.00"),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("-100.00"),
                )
            )

        metrics_agent001 = history.get_metrics_by_agent("agent_001")
        assert metrics_agent001.num_trades == 3

        metrics_agent002 = history.get_metrics_by_agent("agent_002")
        assert metrics_agent002.num_trades == 2

    def test_metrics_by_instrument(self, history):
        """Test getting performance metrics by instrument"""
        base_time = datetime.now()

        # BTC trades
        for i in range(3):
            history.add_trade(
                TradeRecord(
                    trade_id=f"btc_trade_{i}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=Decimal("43500.00"),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("250.00"),
                )
            )

        # ETH trades
        for i in range(2):
            history.add_trade(
                TradeRecord(
                    trade_id=f"eth_trade_{i}",
                    agent_id="agent_001",
                    instrument="ETH-USD",
                    entry_price=Decimal("2300.00"),
                    exit_price=Decimal("2250.00"),
                    size=Decimal("1.0"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=Decimal("-50.00"),
                )
            )

        metrics_btc = history.get_metrics_by_instrument("BTC-USD")
        assert metrics_btc.num_trades == 3

        metrics_eth = history.get_metrics_by_instrument("ETH-USD")
        assert metrics_eth.num_trades == 2

    def test_equity_curve(self, history):
        """Test equity curve calculation"""
        base_time = datetime.now()
        initial_balance = Decimal("10000.00")

        for i in range(5):
            pnl = Decimal("250.00") if i % 2 == 0 else Decimal("-100.00")
            history.add_trade(
                TradeRecord(
                    trade_id=f"trade_{i}",
                    agent_id="agent_001",
                    instrument="BTC-USD",
                    entry_price=Decimal("43000.00"),
                    exit_price=(
                        Decimal("43500.00") if i % 2 == 0 else Decimal("42900.00")
                    ),
                    size=Decimal("0.5"),
                    entry_time=base_time + timedelta(hours=i),
                    exit_time=base_time + timedelta(hours=i + 1),
                    status=TradeStatus.CLOSED,
                    pnl=pnl,
                )
            )

        equity_curve = history.get_equity_curve(initial_balance)
        # Should have 6 points: initial + 5 trades
        assert len(equity_curve) == 6
        # First point should be initial balance
        assert equity_curve[0] == initial_balance
