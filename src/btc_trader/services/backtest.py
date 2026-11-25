from dataclasses import dataclass
from decimal import Decimal

from btc_trader.config import Settings
from btc_trader.domain.candles import SUPPORTED_INTERVALS, Candle
from btc_trader.domain.decisions import Signal
from btc_trader.services.accounting import apply_fill
from btc_trader.services.risk import RiskManager
from btc_trader.services.strategy import MovingAverageCrossover


@dataclass(frozen=True)
class BacktestResult:
    observations: int
    strategy_final_equity: Decimal
    buy_and_hold_final_equity: Decimal
    strategy_max_drawdown: Decimal
    strategy_orders: int
    halted: bool


class BacktestDataError(ValueError):
    pass


class BacktestEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.strategy = MovingAverageCrossover(
            settings.fast_window, settings.slow_window
        )
        self.risk_manager = RiskManager(settings.risk_limits)

    def run(self, candles: list[Candle]) -> BacktestResult:
        if not candles:
            return BacktestResult(
                observations=0,
                strategy_final_equity=self.settings.initial_cash,
                buy_and_hold_final_equity=self.settings.initial_cash,
                strategy_max_drawdown=Decimal("0"),
                strategy_orders=0,
                halted=False,
            )
        self._validate_sequence(candles)

        cash = self.settings.initial_cash
        btc_position = Decimal("0")
        desired_exposure = Decimal("0")
        peak_equity = cash
        max_drawdown = Decimal("0")
        orders = 0
        halted = False

        baseline_price = candles[0].open * (Decimal("1") + self.settings.slippage_rate)
        baseline_quantity = cash / (
            baseline_price * (Decimal("1") + self.settings.fee_rate)
        )
        baseline_position = baseline_quantity

        for index, candle in enumerate(candles):
            if index > 0 and not halted:
                equity_at_open = cash + btc_position * candle.open
                drawdown_at_open = max(
                    Decimal("0"),
                    (peak_equity - equity_at_open) / peak_equity,
                )
                if drawdown_at_open >= self.settings.risk_limits.max_drawdown_fraction:
                    halted = True
                else:
                    target_quantity = equity_at_open * desired_exposure / candle.open
                    direction = (
                        Decimal("1")
                        if target_quantity > btc_position
                        else Decimal("-1")
                    )
                    fill_price = candle.open * (
                        Decimal("1") + direction * self.settings.slippage_rate
                    )
                    risk_decision = self.risk_manager.plan_rebalance(
                        cash=cash,
                        btc_position=btc_position,
                        equity=cash + btc_position * fill_price,
                        target_exposure=desired_exposure,
                        price=fill_price,
                        fee_rate=self.settings.fee_rate,
                        halted=False,
                    )
                    if risk_decision.plan is not None:
                        cash, btc_position, _ = apply_fill(
                            cash,
                            btc_position,
                            risk_decision.plan,
                            fill_price,
                            self.settings.fee_rate,
                        )
                        orders += 1

            equity = cash + btc_position * candle.close
            peak_equity = max(peak_equity, equity)
            drawdown = (peak_equity - equity) / peak_equity
            max_drawdown = max(max_drawdown, drawdown)
            if drawdown >= self.settings.risk_limits.max_drawdown_fraction:
                halted = True
            signal_start = max(0, index - self.settings.slow_window)
            signal = self.strategy.decide(candles[signal_start : index + 1])
            if not halted:
                if signal is Signal.BUY:
                    desired_exposure = self.settings.target_exposure
                elif signal is Signal.SELL:
                    desired_exposure = Decimal("0")

        baseline_final_equity = baseline_position * candles[-1].close
        return BacktestResult(
            observations=len(candles),
            strategy_final_equity=cash + btc_position * candles[-1].close,
            buy_and_hold_final_equity=baseline_final_equity,
            strategy_max_drawdown=max_drawdown,
            strategy_orders=orders,
            halted=halted,
        )

    @staticmethod
    def _validate_sequence(candles: list[Candle]) -> None:
        first = candles[0]
        previous_time = first.normalized_open_time()
        interval = SUPPORTED_INTERVALS[first.interval]
        for candle in candles[1:]:
            if candle.symbol != first.symbol or candle.interval != first.interval:
                raise BacktestDataError(
                    "backtest candles must share symbol and interval"
                )
            current_time = candle.normalized_open_time()
            if current_time - previous_time != interval:
                raise BacktestDataError("backtest candles must be ordered and gap-free")
            previous_time = current_time
