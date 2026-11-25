"""
Agent Strategy Implementations

Each agent analyzes market data independently and votes on trading action.
Agents: TrendFollower, MeanReversion, RegimeClassifier, RiskAgent
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Literal
import statistics


@dataclass
class AgentVote:
    """Agent voting output."""
    agent_name: str
    action: Literal["BUY", "SELL", "HOLD"]
    confidence: float  # 0-1
    reasoning: str


class TrendFollowerAgent:
    """Identifies and follows trends in market data."""

    def __init__(self):
        self.name = "TREND_FOLLOWER"
        self.min_candles = 3  # Minimum consecutive candles to confirm trend

    def analyze(self, prices: List[float], volumes: Optional[List[float]] = None) -> AgentVote:
        """
        Detect trend direction from recent price action.
        
        Args:
            prices: Last 20+ prices (oldest first)
            volumes: Optional volume data for confirmation
        
        Returns:
            AgentVote with BUY/SELL/HOLD and confidence
        """
        if len(prices) < self.min_candles:
            return AgentVote(
                agent_name=self.name,
                action="HOLD",
                confidence=0.0,
                reasoning="Insufficient data"
            )

        # Calculate consecutive up/down candles
        consecutive_up = 0
        consecutive_down = 0

        for i in range(len(prices) - 1, 0, -1):
            if prices[i] > prices[i-1]:
                consecutive_up += 1
                consecutive_down = 0
            elif prices[i] < prices[i-1]:
                consecutive_down += 1
                consecutive_up = 0
            else:
                consecutive_up = 0
                consecutive_down = 0

        # Determine trend
        if consecutive_up >= self.min_candles:
            confidence = min(0.95, 0.5 + (consecutive_up * 0.15))
            # Volume confirmation
            if volumes and len(volumes) >= self.min_candles:
                avg_volume_recent = statistics.mean(volumes[-3:])
                avg_volume_overall = statistics.mean(volumes)
                if avg_volume_recent > avg_volume_overall * 1.2:
                    confidence = min(0.95, confidence + 0.1)

            return AgentVote(
                agent_name=self.name,
                action="BUY",
                confidence=confidence,
                reasoning=f"Uptrend detected ({consecutive_up} candles)"
            )

        elif consecutive_down >= self.min_candles:
            confidence = min(0.95, 0.5 + (consecutive_down * 0.15))
            # Volume confirmation
            if volumes and len(volumes) >= self.min_candles:
                avg_volume_recent = statistics.mean(volumes[-3:])
                avg_volume_overall = statistics.mean(volumes)
                if avg_volume_recent > avg_volume_overall * 1.2:
                    confidence = min(0.95, confidence + 0.1)

            return AgentVote(
                agent_name=self.name,
                action="SELL",
                confidence=confidence,
                reasoning=f"Downtrend detected ({consecutive_down} candles)"
            )

        else:
            return AgentVote(
                agent_name=self.name,
                action="HOLD",
                confidence=0.4,
                reasoning="No clear trend"
            )


class MeanReversionAgent:
    """Identifies oversold/overbought conditions for mean reversion trades."""

    def __init__(self):
        self.name = "MEAN_REVERSION"
        self.std_dev_threshold = 2.0  # 2 standard deviations

    def analyze(self, prices: List[float]) -> AgentVote:
        """
        Detect mean reversion opportunities using moving average and std dev.
        
        Args:
            prices: Last 20+ prices (oldest first)
        
        Returns:
            AgentVote with BUY/SELL/HOLD and confidence
        """
        if len(prices) < 5:
            return AgentVote(
                agent_name=self.name,
                action="HOLD",
                confidence=0.0,
                reasoning="Insufficient data"
            )

        # Calculate 20-period moving average
        ma_20 = statistics.mean(prices[-20:] if len(prices) >= 20 else prices)

        # Calculate standard deviation
        std_dev = statistics.stdev(prices[-20:] if len(prices) >= 20 else prices)

        current_price = prices[-1]

        # Bollinger Bands: MA ± 2*StdDev
        upper_band = ma_20 + (self.std_dev_threshold * std_dev)
        lower_band = ma_20 - (self.std_dev_threshold * std_dev)

        # Oversold (below lower band) → BUY
        if current_price < lower_band:
            distance_pct = abs((current_price - lower_band) / lower_band) * 100
            confidence = min(0.9, 0.6 + (distance_pct * 0.01))

            return AgentVote(
                agent_name=self.name,
                action="BUY",
                confidence=confidence,
                reasoning=f"Oversold condition detected ({distance_pct:.1f}% below band)"
            )

        # Overbought (above upper band) → SELL
        elif current_price > upper_band:
            distance_pct = abs((current_price - upper_band) / upper_band) * 100
            confidence = min(0.9, 0.6 + (distance_pct * 0.01))

            return AgentVote(
                agent_name=self.name,
                action="SELL",
                confidence=confidence,
                reasoning=f"Overbought condition detected ({distance_pct:.1f}% above band)"
            )

        else:
            # Within bands - no mean reversion signal
            return AgentVote(
                agent_name=self.name,
                action="HOLD",
                confidence=0.3,
                reasoning="Price within normal range"
            )


class RegimeClassifier:
    """Classifies market regime: TRENDING, CHOPPY, MEAN_REVERTING."""

    def __init__(self):
        self.name = "REGIME_CLASSIFIER"
        self.regimes = ["TRENDING_UP", "TRENDING_DOWN", "CHOPPY", "MEAN_REVERTING"]

    def analyze(self, prices: List[float]) -> Dict:
        """
        Classify market regime based on price action volatility and direction.
        
        Args:
            prices: Last 20+ prices
        
        Returns:
            Dict with regime, confidence, and details
        """
        if len(prices) < 5:
            return {
                "regime": "CHOPPY",
                "confidence": 0.0,
                "details": "Insufficient data"
            }

        # Calculate returns
        returns = []
        for i in range(1, len(prices)):
            ret = (prices[i] - prices[i-1]) / prices[i-1]
            returns.append(ret)

        # Analyze trend
        avg_return = statistics.mean(returns[-10:] if len(returns) >= 10 else returns)
        volatility = statistics.stdev(returns[-10:] if len(returns) >= 10 else returns)

        # Trend strength = avg_return / volatility
        trend_ratio = avg_return / max(volatility, 0.0001)

        # Classify
        if trend_ratio > 2.0:
            regime = "TRENDING_UP"
            confidence = min(0.95, 0.6 + abs(trend_ratio) * 0.1)
        elif trend_ratio < -2.0:
            regime = "TRENDING_DOWN"
            confidence = min(0.95, 0.6 + abs(trend_ratio) * 0.1)
        elif volatility > statistics.mean([abs(r) for r in returns]) * 1.5:
            regime = "CHOPPY"
            confidence = min(0.9, 0.5 + (volatility * 10))
        else:
            regime = "MEAN_REVERTING"
            confidence = 0.7

        return {
            "regime": regime,
            "confidence": max(0, min(1, confidence)),
            "trend_ratio": trend_ratio,
            "volatility": volatility
        }


class RiskAgent:
    """Manages position sizing and risk limits."""

    def __init__(self, max_position_usd: float = 100000, max_drawdown_pct: float = 0.15):
        self.name = "RISK_AGENT"
        self.max_position_usd = max_position_usd
        self.max_drawdown_pct = max_drawdown_pct

    def calculate_position_size(
        self,
        current_price: float,
        current_equity: float,
        max_equity: float,
        volatility: float,
        target_risk_pct: float = 0.05
    ) -> Dict:
        """
        Calculate safe position size based on risk parameters.
        
        Uses Kelly Criterion simplified: Position = Risk / Stop Loss Distance
        
        Args:
            current_price: Current market price (e.g., 50000)
            current_equity: Current account equity (e.g., 100000)
            max_equity: Maximum equity (for drawdown calculation)
            volatility: Market volatility std dev as decimal (e.g., 0.03 = 3%)
            target_risk_pct: Target risk per trade as % of equity (default 5%)
        
        Returns:
            Dict with position_size_btc, position_size_usd, position_size_pct
        """
        # 1. Calculate current drawdown
        drawdown = (max_equity - current_equity) / max_equity if max_equity > 0 else 0

        # 2. Can't trade if at max drawdown
        if drawdown >= self.max_drawdown_pct:
            return {
                "position_size_btc": 0,
                "position_size_usd": 0,
                "position_size_pct": 0.0,
                "confidence": 0.95,
                "reason": "AT_MAX_DRAWDOWN",
                "details": {
                    "current_drawdown_pct": drawdown * 100,
                    "max_drawdown_pct": self.max_drawdown_pct * 100
                }
            }

        # 3. Calculate stop loss distance in PRICE POINTS (not percentage)
        # Use ATR-like approach: 2-3x volatility * current price
        # E.g., if BTC=$50k and volatility=3%, stop = 50000 * 0.03 * 2.5 = $3,750
        # This gives 7.5% drawdown if stopped out
        atr_multiplier = 2.5  # Number of volatilities for stop distance
        stop_loss_in_usd = current_price * volatility * atr_multiplier

        # 4. Ensure minimum stop loss of at least $500 (even in calm markets)
        min_stop_loss = max(500, current_price * 0.001)  # $500 or 0.1% of price
        stop_loss_in_usd = max(stop_loss_in_usd, min_stop_loss)

        # 5. Calculate risk amount in USD based on target risk %
        risk_amount_usd = current_equity * target_risk_pct

        # 6. Calculate position size from risk
        # Position = Risk Amount / Stop Loss Distance
        # E.g., $5,000 risk / $3,750 stop = 1.33 BTC at $50k
        calculated_position_usd = (risk_amount_usd / stop_loss_in_usd * current_price) if stop_loss_in_usd > 0 else 0

        # 7. Apply hard limits (in order of priority)
        # - Don't exceed max position size per trade
        # - Don't exceed max account allocation (20% per trade)
        # - Don't exceed remaining drawdown budget
        max_per_trade = current_equity * 0.20
        remaining_drawdown = self.max_drawdown_pct - drawdown
        max_loss_allowed = current_equity * remaining_drawdown

        position_size_usd = min(
            calculated_position_usd,
            self.max_position_usd,
            max_per_trade,
            max_loss_allowed
        )

        # 8. Convert to BTC and round to satoshi (0.00000001 BTC)
        position_size_btc = position_size_usd / max(current_price, 1)
        position_size_btc = round(position_size_btc, 8)

        # 9. Calculate position as % of account
        position_size_pct = (position_size_usd / current_equity * 100) if current_equity > 0 else 0.0

        # 10. Set confidence
        confidence = 0.8 if position_size_usd > 0 else 0.95

        return {
            "position_size_btc": position_size_btc,
            "position_size_usd": position_size_usd,
            "position_size_pct": position_size_pct,
            "confidence": confidence,
            "reason": "POSITION_CALCULATED",
            "details": {
                "risk_amount_usd": risk_amount_usd,
                "stop_loss_in_usd": stop_loss_in_usd,
                "stop_loss_pct": (stop_loss_in_usd / current_price * 100),
                "volatility_pct": volatility * 100,
                "atr_multiplier": atr_multiplier,
                "current_drawdown_pct": drawdown * 100,
                "remaining_drawdown_pct": remaining_drawdown * 100,
                "target_risk_pct": target_risk_pct * 100
            }
        }


class AgentVoting:
    """Aggregates votes from all agents."""

    def __init__(self):
        self.name = "VOTING_ENGINE"

    def aggregate_votes(self, votes: List[AgentVote], regime: str = "NORMAL") -> Dict:
        """
        Aggregate agent votes into consensus decision.
        
        Args:
            votes: List of AgentVote objects from all agents
            regime: Market regime (affects vote weighting)
        
        Returns:
            Dict with consensus_action, confidence, vote_breakdown
        """
        if not votes:
            return {
                "consensus_action": "HOLD",
                "confidence": 0.0,
                "vote_breakdown": {},
                "reason": "No votes received"
            }

        # Count votes with confidence weighting
        buy_weight = sum(v.confidence for v in votes if v.action == "BUY")
        sell_weight = sum(v.confidence for v in votes if v.action == "SELL")
        hold_weight = sum(v.confidence for v in votes if v.action == "HOLD")

        total_weight = buy_weight + sell_weight + hold_weight

        # Determine consensus (highest weighted action)
        if buy_weight >= sell_weight and buy_weight >= hold_weight and buy_weight > 0:
            consensus = "BUY"
            confidence = buy_weight / max(total_weight, 1)
        elif sell_weight > buy_weight and sell_weight >= hold_weight and sell_weight > 0:
            consensus = "SELL"
            confidence = sell_weight / max(total_weight, 1)
        else:
            consensus = "HOLD"
            confidence = hold_weight / max(total_weight, 1)

        # Risk agent veto: if risk agent says HOLD, override to HOLD
        risk_vote = next((v for v in votes if v.agent_name == "RISK_AGENT"), None)
        if risk_vote and risk_vote.action == "HOLD" and risk_vote.confidence > 0.8:
            consensus = "HOLD"
            confidence = max(confidence, risk_vote.confidence)

        return {
            "consensus_action": consensus,
            "confidence": min(1.0, confidence),
            "vote_breakdown": {
                "BUY": buy_weight,
                "SELL": sell_weight,
                "HOLD": hold_weight
            },
            "reason": f"Consensus from {len(votes)} agents"
        }


class AgentStateManagement:
    """Manages agent state and learning updates."""

    def __init__(self):
        self.state = {
            "last_regime": None,
            "regime_change_count": 0,
            "trades_analyzed": 0,
            "lessons_learned": 0,
            "consecutive_losses": 0,
            "consecutive_wins": 0
        }

    def update_regime(self, new_regime: str) -> bool:
        """Track regime changes."""
        if new_regime != self.state["last_regime"]:
            self.state["regime_change_count"] += 1
            self.state["last_regime"] = new_regime
            return True  # Regime changed
        return False

    def record_trade_analysis(self):
        """Increment trade analysis counter."""
        self.state["trades_analyzed"] += 1

    def record_lesson(self):
        """Increment lesson counter."""
        self.state["lessons_learned"] += 1

    def update_win_loss_streak(self, is_profitable: bool):
        """Track winning/losing streaks."""
        if is_profitable:
            self.state["consecutive_wins"] += 1
            self.state["consecutive_losses"] = 0
        else:
            self.state["consecutive_losses"] += 1
            self.state["consecutive_wins"] = 0

    def reset_on_regime_change(self):
        """Reset streaks on regime change."""
        self.state["consecutive_wins"] = 0
        self.state["consecutive_losses"] = 0

    def get_state(self) -> Dict:
        """Get current agent state."""
        return self.state.copy()
