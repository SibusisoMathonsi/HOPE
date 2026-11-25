from dataclasses import dataclass
from decimal import Decimal

from btc_trader.domain.numeric import is_bounded_decimal


@dataclass(frozen=True)
class RiskLimits:
    max_position_fraction: Decimal
    max_order_fraction: Decimal
    max_drawdown_fraction: Decimal

    def __post_init__(self) -> None:
        for name, value in (
            ("max_position_fraction", self.max_position_fraction),
            ("max_order_fraction", self.max_order_fraction),
            ("max_drawdown_fraction", self.max_drawdown_fraction),
        ):
            if not is_bounded_decimal(value) or not Decimal("0") < value <= 1:
                raise ValueError(f"{name} must be finite and in (0, 1]")
