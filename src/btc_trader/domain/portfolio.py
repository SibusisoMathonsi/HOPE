from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Portfolio:
    cash: Decimal
    btc_position: Decimal
    equity: Decimal
    peak_equity: Decimal

    @property
    def drawdown_fraction(self) -> Decimal:
        if self.peak_equity <= 0:
            return Decimal("0")
        return max(Decimal("0"), (self.peak_equity - self.equity) / self.peak_equity)
