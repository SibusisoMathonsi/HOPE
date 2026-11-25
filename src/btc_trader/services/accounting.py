from decimal import Decimal

from btc_trader.services.risk import OrderPlan


def apply_fill(
    cash: Decimal,
    btc_position: Decimal,
    plan: OrderPlan,
    price: Decimal,
    fee_rate: Decimal,
) -> tuple[Decimal, Decimal, Decimal]:
    notional = plan.quantity * price
    fee = notional * fee_rate
    if plan.side == "buy":
        return cash - notional - fee, btc_position + plan.quantity, fee
    if plan.side == "sell":
        if plan.quantity > btc_position:
            raise ValueError("sell quantity exceeds the available BTC position")
        return cash + notional - fee, btc_position - plan.quantity, fee
    raise ValueError("order side must be buy or sell")
