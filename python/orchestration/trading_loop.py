"""
Trading Loop Orchestration

Main trading loop that:
1. Waits for market ticks
2. Runs all agents
3. Aggregates votes
4. Executes trades
5. Logs all events
"""

import asyncio
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class ExecutionMode(Enum):
    """Execution mode"""

    PAPER_TRADING = "PAPER_TRADING"
    BACKTESTING = "BACKTESTING"
    PRODUCTION = "PRODUCTION"


@dataclass
class ExecutionDecision:
    """Trading decision after vote aggregation"""

    action: str  # "BUY", "SELL", "HOLD"
    confidence: float  # 0-1
    reasoning: str
    timestamp: datetime
    agents_voting: Dict[str, float]  # agent_name -> confidence


class TradingLoop:
    """
    Main autonomous trading loop.

    Orchestrates:
    - Market data ingestion
    - Agent evaluation
    - Consensus decision making
    - Order execution
    - Event logging
    """

    def __init__(
        self,
        exchange_client,
        market_pipeline,
        agents: Dict,
        risk_params: Optional[Dict] = None,
        logger: Optional[logging.Logger] = None,
    ):
        """
        Initialize trading loop.

        Args:
            exchange_client: CoinbaseClient instance
            market_pipeline: MarketDataPipeline instance
            agents: Dict of agent_name -> agent_instance
            risk_params: Risk parameters (position limits, etc.)
            logger: Optional logger
        """
        self.exchange_client = exchange_client
        self.market_pipeline = market_pipeline
        self.agents = agents
        self.logger = logger or logging.getLogger("TradingLoop")

        self.risk_params = risk_params or {
            "max_position_usd": 100000,
            "max_drawdown_pct": 15,
            "confidence_threshold": 0.6,
        }

        self.is_running = False
        self.trade_count = 0
        self.execution_history: List[ExecutionDecision] = []
        self.current_price = 0.0

        self.logger.info(
            f"Initialized TradingLoop with {len(agents)} agents "
            f"and risk params: {self.risk_params}"
        )

    def subscribe_to_market_data(self) -> None:
        """Subscribe to market data events."""
        # Subscribe to 5-minute candles for agent analysis
        self.market_pipeline.subscribe("5m", self._on_candle_5m)

        # Subscribe to ticks for price updates
        self.market_pipeline.subscribe("tick", self._on_tick)

        self.logger.info("Subscribed to market data events")

    def _on_tick(self, price: float) -> None:
        """Handle incoming market tick."""
        self.current_price = price
        self.exchange_client.process_market_tick(price)

    def _on_candle_5m(self, candle) -> None:
        """Handle incoming 5-minute candle."""
        asyncio.create_task(self._process_candle(candle))

    async def _process_candle(self, candle) -> None:
        """
        Process a new 5-minute candle through the trading loop.

        1. Get market data
        2. Evaluate all agents
        3. Aggregate votes
        4. Check risk limits
        5. Execute trade if decision is BUY/SELL
        """
        try:
            # Get latest market data
            prices = self.market_pipeline.get_latest_prices(count=100)
            if not prices:
                return

            # Evaluate all agents
            agent_votes: Dict[str, Dict] = {}
            for agent_name, agent in self.agents.items():
                try:
                    vote = agent.analyze(prices)
                    agent_votes[agent_name] = {
                        "action": vote.action,
                        "confidence": vote.confidence,
                        "reasoning": vote.reasoning,
                    }
                    self.logger.debug(
                        f"{agent_name}: {vote.action} (confidence: {vote.confidence:.2f})"
                    )
                except Exception as e:
                    self.logger.error(f"Error evaluating {agent_name}: {e}")
                    agent_votes[agent_name] = {
                        "action": "HOLD",
                        "confidence": 0.0,
                        "reasoning": f"Error: {str(e)}",
                    }

            # Aggregate votes
            decision = self._aggregate_votes(agent_votes)

            # Log decision
            self.execution_history.append(decision)

            # Check risk limits
            if not self._check_risk_limits(decision):
                self.logger.warning(
                    f"Risk limits violated for decision: {decision.action} "
                    f"@ confidence {decision.confidence:.2f}"
                )
                decision.action = "HOLD"
                decision.reasoning = "Risk limits exceeded"

            # Execute if BUY or SELL
            if decision.action in ["BUY", "SELL"]:
                await self._execute_trade(decision)
            else:
                self.logger.debug(f"No trade: {decision.reasoning}")

        except Exception as e:
            self.logger.error(f"Error processing candle: {e}")

    def _aggregate_votes(self, agent_votes: Dict[str, Dict]) -> ExecutionDecision:
        """
        Aggregate agent votes into a consensus decision.

        Returns:
            ExecutionDecision
        """
        # Count votes
        buy_confidence_sum = 0.0
        sell_confidence_sum = 0.0
        buy_count = 0
        sell_count = 0
        hold_count = 0

        for agent_name, vote in agent_votes.items():
            action = vote["action"]
            confidence = vote["confidence"]

            if action == "BUY":
                buy_confidence_sum += confidence
                buy_count += 1
            elif action == "SELL":
                sell_confidence_sum += confidence
                sell_count += 1
            else:
                hold_count += 1

        # Determine consensus
        total_agents = len(agent_votes)
        buy_avg_confidence = buy_confidence_sum / max(buy_count, 1)
        sell_avg_confidence = sell_confidence_sum / max(sell_count, 1)

        if (
            buy_count > total_agents / 2
            and buy_avg_confidence > self.risk_params["confidence_threshold"]
        ):
            action = "BUY"
            confidence = buy_avg_confidence
            reasoning = f"BUY consensus: {buy_count}/{total_agents} agents"
        elif (
            sell_count > total_agents / 2
            and sell_avg_confidence > self.risk_params["confidence_threshold"]
        ):
            action = "SELL"
            confidence = sell_avg_confidence
            reasoning = f"SELL consensus: {sell_count}/{total_agents} agents"
        else:
            action = "HOLD"
            confidence = max(buy_avg_confidence, sell_avg_confidence, 0.5)
            reasoning = f"No clear consensus: BUY {buy_count}, SELL {sell_count}, HOLD {hold_count}"

        return ExecutionDecision(
            action=action,
            confidence=confidence,
            reasoning=reasoning,
            timestamp=datetime.now(),
            agents_voting={
                name: vote["confidence"] for name, vote in agent_votes.items()
            },
        )

    def _check_risk_limits(self, decision: ExecutionDecision) -> bool:
        """
        Check if decision violates risk limits.

        Returns:
            True if safe, False if violates limits
        """
        # Check drawdown limit
        drawdown_pct = self.exchange_client.get_drawdown_pct()
        if drawdown_pct > self.risk_params["max_drawdown_pct"]:
            self.logger.warning(
                f"Drawdown {drawdown_pct:.2f}% exceeds limit {self.risk_params['max_drawdown_pct']}%"
            )
            return False

        # Check position limits
        btc_position, usd_available = self.exchange_client.get_position()
        if decision.action == "BUY":
            # Check if we have enough USD
            estimated_buy_btc = usd_available / self.current_price * 0.02  # 2% risk
            if (
                estimated_buy_btc * self.current_price
                > self.risk_params["max_position_usd"]
            ):
                self.logger.warning(
                    f"Estimated position exceeds limit: "
                    f"${estimated_buy_btc * self.current_price:.2f} > ${self.risk_params['max_position_usd']:.2f}"
                )
                return False

        elif decision.action == "SELL":
            # Check if we have enough BTC
            if btc_position <= 0.001:  # Minimum 0.001 BTC
                self.logger.warning(f"Insufficient BTC position: {btc_position:.6f}")
                return False

        return True

    async def _execute_trade(self, decision: ExecutionDecision) -> None:
        """
        Execute a BUY or SELL trade.

        Args:
            decision: ExecutionDecision
        """
        try:
            btc_position, usd_available = self.exchange_client.get_position()

            if decision.action == "BUY":
                # Calculate position size using 2% risk rule
                quantity = (usd_available * 0.02) / self.current_price
                quantity = min(quantity, 0.5)  # Max 0.5 BTC per trade for testing

                self.logger.info(
                    f"Executing BUY: {quantity:.6f} BTC @ ${self.current_price:.2f} "
                    f"(confidence: {decision.confidence:.2f})"
                )

                order = self.exchange_client.place_order(
                    side="BUY" if hasattr(self.exchange_client, "OrderSide") else "BUY",
                    quantity=quantity,
                    price=self.current_price,
                    order_type="market",
                )

                self.trade_count += 1
                self.logger.info(
                    f"Order placed: {order.order_id} - Status: {order.status}"
                )

            elif decision.action == "SELL":
                # Sell 25% of position
                quantity = btc_position * 0.25
                quantity = max(quantity, 0.001)  # Minimum 0.001 BTC

                self.logger.info(
                    f"Executing SELL: {quantity:.6f} BTC @ ${self.current_price:.2f} "
                    f"(confidence: {decision.confidence:.2f})"
                )

                order = self.exchange_client.place_order(
                    side=(
                        "SELL" if hasattr(self.exchange_client, "OrderSide") else "SELL"
                    ),
                    quantity=quantity,
                    price=self.current_price,
                    order_type="market",
                )

                self.trade_count += 1
                self.logger.info(
                    f"Order placed: {order.order_id} - Status: {order.status}"
                )

        except Exception as e:
            self.logger.error(f"Error executing trade: {e}")

    async def run_paper_trading(self, duration_seconds: float = 3600) -> None:
        """
        Run paper trading for a specified duration.

        Args:
            duration_seconds: How long to run (default 1 hour)
        """
        self.is_running = True
        self.logger.info(f"Starting paper trading for {duration_seconds}s")

        # Subscribe to market data
        self.subscribe_to_market_data()

        # Start market data stream
        try:
            await self.market_pipeline.stream_market_data(
                interval_seconds=1.0, duration_seconds=duration_seconds
            )
        except Exception as e:
            self.logger.error(f"Error in paper trading: {e}")
        finally:
            self.is_running = False
            self._print_summary()

    def stop(self) -> None:
        """Stop the trading loop."""
        self.is_running = False
        self.market_pipeline.stop_streaming()
        self.logger.info("Trading loop stopped")

    def _print_summary(self) -> None:
        """Print trading session summary."""
        account = self.exchange_client.get_account_balance()
        stats = self.market_pipeline.get_stats()

        self.logger.info("\n" + "=" * 70)
        self.logger.info("TRADING SESSION SUMMARY")
        self.logger.info("=" * 70)
        self.logger.info(f"Duration: {len(self.execution_history)} decisions")
        self.logger.info(f"Trades Executed: {self.trade_count}")
        self.logger.info(f"")
        self.logger.info("ACCOUNT BALANCE:")
        self.logger.info(f"  BTC: {account.balance_btc:.6f}")
        self.logger.info(f"  USD: ${account.balance_usd:.2f}")
        self.logger.info(f"  Total Equity: ${account.total_equity:.2f}")
        self.logger.info(f"  Unrealized P&L: ${account.unrealized_pnl:.2f}")
        self.logger.info(
            f"  Max Drawdown: {self.exchange_client.get_drawdown_pct():.2f}%"
        )
        self.logger.info(f"")
        self.logger.info("MARKET STATS:")
        for key, value in stats.items():
            if isinstance(value, float):
                self.logger.info(f"  {key}: {value:.4f}")
            else:
                self.logger.info(f"  {key}: {value}")
        self.logger.info("=" * 70 + "\n")

    def get_execution_history(self) -> List[ExecutionDecision]:
        """Get all execution decisions."""
        return self.execution_history
