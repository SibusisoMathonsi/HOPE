from dataclasses import dataclass
from decimal import Decimal

from btc_trader.domain.risk import RiskLimits


@dataclass(frozen=True)
class OrderPlan:
    side: str
    quantity: Decimal
    notional: Decimal


@dataclass(frozen=True)
class RiskDecision:
    plan: OrderPlan | None
    reason: str | None = None


class RiskManager:
    def __init__(self, limits: RiskLimits) -> None:
        self.limits = limits

    def plan_rebalance(
        self,
        *,
        cash: Decimal,
        btc_position: Decimal,
        equity: Decimal,
        target_exposure: Decimal,
        price: Decimal,
        fee_rate: Decimal,
        halted: bool,
    ) -> RiskDecision:
        if halted:
            return RiskDecision(None, "session_halted")
        values = (cash, btc_position, equity, target_exposure, price, fee_rate)
        if not all(value.is_finite() for value in values):
            raise ValueError("risk inputs must be finite")
        if cash < 0 or btc_position < 0 or equity <= 0 or price <= 0:
            raise ValueError("portfolio and price inputs are outside valid ranges")
        if not Decimal("0") <= fee_rate < 1:
            raise ValueError("fee_rate must be in [0, 1)")
        if not Decimal("0") <= target_exposure <= 1:
            raise ValueError("target_exposure must be in [0, 1]")
        if target_exposure > self.limits.max_position_fraction:
            return RiskDecision(None, "target_exposure_exceeds_limit")

        target_quantity = equity * target_exposure / price
        quantity_delta = target_quantity - btc_position
        if quantity_delta == 0:
            return RiskDecision(None, "no_rebalance_needed")
        max_order_quantity = equity * self.limits.max_order_fraction / price

        if quantity_delta > 0:
            affordable_quantity = cash / (price * (Decimal("1") + fee_rate))
            quantity = min(quantity_delta, max_order_quantity, affordable_quantity)
            side = "buy"
        else:
            quantity = min(-quantity_delta, max_order_quantity, btc_position)
            side = "sell"

        if quantity <= 0:
            reason = "insufficient_cash" if side == "buy" else "no_position"
            return RiskDecision(None, reason)
        return RiskDecision(
            OrderPlan(side, quantity, quantity * price),
            None,
        )
