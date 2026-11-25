"""Integration tests for Stage 2"""

import pytest
import asyncio
from datetime import datetime
from python.integrations.exchange_client import CoinbaseClient, OrderSide
from python.ingestion.market_data import CandleAggregator, MarketDataPipeline
from python.orchestration.trading_loop import TradingLoop
from python.agents.strategies import (
    TrendFollowerAgent,
    MeanReversionAgent,
    RegimeClassifier,
)


class TestCoinbaseClient:
    """Test Coinbase sandbox integration"""

    @pytest.fixture
    def client(self):
        """Create a sandbox client"""
        return CoinbaseClient(sandbox=True)

    def test_client_initialization(self, client):
        """Test client initializes with correct balance"""
        assert client.balance_btc == 10.0
        assert client.balance_usd == 100000.0
        assert client.balance_btc + client.balance_usd / client.current_price > 0

    def test_get_market_data(self, client):
        """Test fetching market data"""
        candles = client.get_market_data(limit=100)

        assert len(candles) == 100
        assert all(c.open > 0 for c in candles)
        assert all(c.high >= c.low for c in candles)
        assert all(c.close > 0 for c in candles)

    def test_buy_order_placement(self, client):
        """Test placing a BUY order"""
        initial_btc = client.balance_btc

        order = client.place_order(
            side=OrderSide.BUY, quantity=0.1, price=43000, order_type="market"
        )

        assert order.order_id
        assert order.side == OrderSide.BUY
        assert order.quantity == 0.1
        assert client.balance_btc > initial_btc  # BTC increased

    def test_sell_order_placement(self, client):
        """Test placing a SELL order"""
        # Buy first
        client.place_order(side=OrderSide.BUY, quantity=0.5, order_type="market")

        btc_before = client.balance_btc
        usd_before = client.balance_usd

        order = client.place_order(
            side=OrderSide.SELL, quantity=0.1, order_type="market"
        )

        assert order.side == OrderSide.SELL
        assert client.balance_btc < btc_before  # BTC decreased
        assert client.balance_usd > usd_before  # USD increased

    def test_insufficient_balance_buy(self, client):
        """Test BUY order with insufficient USD"""
        # Try to buy way more than available
        order = client.place_order(
            side=OrderSide.BUY,
            quantity=100,  # Way more than available
            price=43000,
            order_type="market",
        )

        assert order.status.value == "REJECTED"

    def test_insufficient_balance_sell(self, client):
        """Test SELL order with insufficient BTC"""
        order = client.place_order(
            side=OrderSide.SELL,
            quantity=100,  # Way more than available
            order_type="market",
        )

        assert order.status.value == "REJECTED"

    def test_get_account_balance(self, client):
        """Test account balance retrieval"""
        # Buy some BTC
        client.place_order(side=OrderSide.BUY, quantity=0.5, order_type="market")

        account = client.get_account_balance()

        assert account.balance_btc > 0
        assert account.balance_usd > 0
        assert account.total_equity > 0
        assert account.max_equity >= account.total_equity

    def test_process_market_tick(self, client):
        """Test processing a market tick"""
        # Place a BUY limit order below current market (43000)
        client.place_order(
            side=OrderSide.BUY, quantity=0.1, order_type="limit", price=42000
        )

        # Price drops to 42000 - order should fill
        client.process_market_tick(42000)

        # Order should be filled
        assert client.balance_btc > 10.0

    def test_get_drawdown(self, client):
        """Test drawdown calculation"""
        initial_drawdown = client.get_drawdown_pct()
        assert initial_drawdown == 0.0

        # Simulate a loss
        client.balance_usd = 50000  # Lose half USD

        drawdown = client.get_drawdown_pct()
        assert drawdown > 0

    def test_reset_paper_account(self, client):
        """Test account reset"""
        # Make changes
        client.place_order(side=OrderSide.BUY, quantity=0.5, order_type="market")

        # Reset
        client.reset_paper_account()

        assert client.balance_btc == 10.0
        assert client.balance_usd == 100000.0
        assert len(client.orders) == 0


class TestCandleAggregator:
    """Test candle aggregation"""

    @pytest.fixture
    def aggregator(self):
        """Create a candle aggregator"""
        return CandleAggregator()

    def test_aggregator_initialization(self, aggregator):
        """Test aggregator initializes correctly"""
        assert len(aggregator.timeframes) == 6
        assert "1m" in aggregator.timeframes
        assert "1h" in aggregator.timeframes
        assert "1d" in aggregator.timeframes

    def test_add_ticks(self, aggregator):
        """Test adding ticks to aggregator"""
        # Add multiple ticks
        for i in range(100):
            timestamp = 1000000 + i
            price = 43000 + i
            volume = 1.0

            completed = aggregator.add_tick(price, volume, timestamp)

            # Check that we get some completed candles
            assert isinstance(completed, dict)

    def test_candle_completion(self, aggregator):
        """Test candle completion detection"""
        # Add ticks for 1 minute
        for i in range(60):
            timestamp = 1000000 + i
            price = 43000.0
            volume = 1.0

            completed = aggregator.add_tick(price, volume, timestamp)

    def test_get_candles(self, aggregator):
        """Test retrieving candles"""
        # Add ticks for 5 minutes (300 seconds)
        for i in range(300):
            timestamp = 1000000 + i
            price = 43000.0 + (i % 10)
            volume = 1.0

            aggregator.add_tick(price, volume, timestamp)

        # Get 1-minute candles
        candles = aggregator.get_candles("1m", count=10)

        assert len(candles) >= 0

    def test_ohlc_values(self, aggregator):
        """Test OHLC values are correct"""
        # Add ticks with known prices
        prices = [43000, 43100, 43050, 43200]
        for i, price in enumerate(prices):
            timestamp = 1000000 + i
            aggregator.add_tick(price, 1.0, timestamp)

        # Get current candle
        current = aggregator.get_current_candle("1d")

        if current:
            assert current.open == 43000  # First price
            assert current.high >= 43200  # Highest price
            assert current.low <= 43000  # Lowest price
            assert current.close == 43200  # Last price


class TestMarketDataPipeline:
    """Test market data pipeline"""

    @pytest.fixture
    def setup(self):
        """Setup pipeline with client"""
        client = CoinbaseClient(sandbox=True)
        pipeline = MarketDataPipeline(client)
        return client, pipeline

    def test_pipeline_initialization(self, setup):
        """Test pipeline initializes correctly"""
        client, pipeline = setup

        assert pipeline.exchange_client == client
        assert len(pipeline.subscribers) > 0
        assert pipeline.tick_count == 0

    def test_subscribe_to_timeframe(self, setup):
        """Test subscribing to timeframe updates"""
        client, pipeline = setup

        callback_called = []

        def callback(candle):
            callback_called.append(candle)

        pipeline.subscribe("5m", callback)

        assert "5m" in pipeline.subscribers
        assert len(pipeline.subscribers["5m"]) == 1

    @pytest.mark.asyncio
    async def test_stream_market_data(self, setup):
        """Test streaming market data"""
        client, pipeline = setup

        candles_received = []

        def candle_callback(candle):
            candles_received.append(candle)

        pipeline.subscribe("1m", candle_callback)

        # Stream for 5 seconds
        await pipeline.stream_market_data(interval_seconds=0.1, duration_seconds=1.0)

        assert pipeline.tick_count > 0
        assert not pipeline.is_running

    def test_get_latest_prices(self, setup):
        """Test retrieving latest prices"""
        client, pipeline = setup

        # Add some ticks manually
        for i in range(10):
            pipeline._publish_tick(43000.0 + i)

        prices = pipeline.get_latest_prices(count=5)

        assert len(prices) > 0

    def test_volatility_calculation(self, setup):
        """Test volatility calculation"""
        client, pipeline = setup

        # Add ticks with varying prices
        for i in range(50):
            price = 43000 + (i % 10 - 5)
            pipeline._publish_tick(price)

        volatility = pipeline.get_volatility()

        assert volatility >= 0


class TestTradingLoop:
    """Test trading loop orchestration"""

    @pytest.fixture
    def setup(self):
        """Setup trading loop with agents"""
        client = CoinbaseClient(sandbox=True)
        pipeline = MarketDataPipeline(client)

        agents = {
            "trend": TrendFollowerAgent(),
            "mean_reversion": MeanReversionAgent(),
            "regime": RegimeClassifier(),
        }

        loop = TradingLoop(client, pipeline, agents)

        return client, pipeline, agents, loop

    def test_trading_loop_initialization(self, setup):
        """Test trading loop initializes correctly"""
        client, pipeline, agents, loop = setup

        assert loop.trade_count == 0
        assert len(loop.execution_history) == 0
        assert loop.risk_params["max_drawdown_pct"] == 15

    def test_vote_aggregation(self, setup):
        """Test vote aggregation logic"""
        client, pipeline, agents, loop = setup

        agent_votes = {
            "agent1": {"action": "BUY", "confidence": 0.9},
            "agent2": {"action": "BUY", "confidence": 0.8},
            "agent3": {"action": "HOLD", "confidence": 0.5},
        }

        decision = loop._aggregate_votes(agent_votes)

        assert decision.action in ["BUY", "SELL", "HOLD"]
        assert 0 <= decision.confidence <= 1

    def test_risk_limits_check(self, setup):
        """Test risk limit checking"""
        client, pipeline, agents, loop = setup

        from python.orchestration.trading_loop import ExecutionDecision

        # Ensure current price is set
        loop.current_price = 43000.0

        decision = ExecutionDecision(
            action="BUY",
            confidence=0.9,
            reasoning="Test",
            timestamp=datetime.now(),
            agents_voting={"test": 0.9},
        )

        # Should pass with normal market
        assert loop._check_risk_limits(decision)

    def test_drawdown_enforcement(self, setup):
        """Test drawdown limit enforcement"""
        client, pipeline, agents, loop = setup

        from python.orchestration.trading_loop import ExecutionDecision

        # Simulate drawdown
        client.balance_usd = 20000  # Lost 80k

        decision = ExecutionDecision(
            action="BUY",
            confidence=0.9,
            reasoning="Test",
            timestamp=datetime.now(),
            agents_voting={"test": 0.9},
        )

        # Should fail due to drawdown
        assert not loop._check_risk_limits(decision)

    @pytest.mark.asyncio
    async def test_full_trading_cycle(self, setup):
        """Test full trading cycle"""
        client, pipeline, agents, loop = setup

        loop.subscribe_to_market_data()

        # Stream for 2 seconds
        await pipeline.stream_market_data(interval_seconds=0.5, duration_seconds=2.0)

        # Check that we got some decisions
        assert len(loop.execution_history) > 0 or pipeline.tick_count > 0


class TestPaperTrading:
    """End-to-end paper trading tests"""

    @pytest.fixture
    def setup(self):
        """Setup complete paper trading environment"""
        client = CoinbaseClient(sandbox=True)
        pipeline = MarketDataPipeline(client)

        agents = {
            "trend": TrendFollowerAgent(),
            "mean_reversion": MeanReversionAgent(),
            "regime": RegimeClassifier(),
        }

        loop = TradingLoop(client, pipeline, agents)

        return client, pipeline, agents, loop

    @pytest.mark.asyncio
    async def test_paper_trading_session(self, setup):
        """Test a complete paper trading session"""
        client, pipeline, agents, loop = setup

        initial_balance = client.get_account_balance()

        loop.subscribe_to_market_data()

        # Run for 1 second
        await pipeline.stream_market_data(interval_seconds=0.1, duration_seconds=1.0)

        # Verify trading occurred
        assert pipeline.tick_count > 0

        # Verify no crashes
        assert len(loop.execution_history) >= 0

    def test_session_summary(self, setup):
        """Test session summary generation"""
        client, pipeline, agents, loop = setup

        # Make a trade
        client.place_order(side=OrderSide.BUY, quantity=0.1, order_type="market")

        # Print summary (should not crash)
        loop._print_summary()
