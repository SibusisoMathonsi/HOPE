from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from btc_trader.domain.candles import Candle, CandleValidationError


class CandleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    interval: str
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

    def to_domain(self) -> Candle:
        try:
            return Candle(
                symbol=self.symbol,
                interval=self.interval,
                open_time=self.open_time,
                open=self.open,
                high=self.high,
                low=self.low,
                close=self.close,
                volume=self.volume,
            )
        except CandleValidationError as exc:
            raise ValueError(str(exc)) from exc


class CandleImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candles: list[CandleInput] = Field(min_length=1)
