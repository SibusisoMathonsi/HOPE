from decimal import Decimal

from btc_trader.domain.risk import RiskLimits
from btc_trader.services.risk import RiskManager


def test_order_plan_respects_order_and_cash_limits() -> None:
    manager = RiskManager(
        RiskLimits(
            max_position_fraction=Decimal("0.20"),
            max_order_fraction=Decimal("0.10"),
            max_drawdown_fraction=Decimal("0.15"),
        )
    )

    plan = manager.plan_rebalance(
        cash=Decimal("1000"),
        btc_position=Decimal("0"),
        equity=Decimal("1000"),
        target_exposure=Decimal("0.20"),
        price=Decimal("100"),
        fee_rate=Decimal("0.01"),
        halted=False,
    )

    assert plan.plan is not None
    assert plan.plan.side == "buy"
    assert plan.plan.quantity == Decimal("1")
    assert plan.plan.notional <= Decimal("100")


def test_rejects_target_exposure_above_hard_limit() -> None:
    manager = RiskManager(
        RiskLimits(
            max_position_fraction=Decimal("0.20"),
            max_order_fraction=Decimal("0.10"),
            max_drawdown_fraction=Decimal("0.15"),
        )
    )

    plan = manager.plan_rebalance(
        cash=Decimal("1000"),
        btc_position=Decimal("0"),
        equity=Decimal("1000"),
        target_exposure=Decimal("0.21"),
        price=Decimal("100"),
        fee_rate=Decimal("0.01"),
        halted=False,
    )

    assert plan.plan is None
    assert plan.reason == "target_exposure_exceeds_limit"


def test_halted_session_cannot_create_an_order() -> None:
    manager = RiskManager(
        RiskLimits(
            max_position_fraction=Decimal("0.20"),
            max_order_fraction=Decimal("0.10"),
            max_drawdown_fraction=Decimal("0.15"),
        )
    )

    plan = manager.plan_rebalance(
        cash=Decimal("1000"),
        btc_position=Decimal("0"),
        equity=Decimal("1000"),
        target_exposure=Decimal("0.10"),
        price=Decimal("100"),
        fee_rate=Decimal("0.01"),
        halted=True,
    )

    assert plan.plan is None
    assert plan.reason == "session_halted"
