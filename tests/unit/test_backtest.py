import pytest

from btc_trader.api.schemas import CandleInput
from btc_trader.services.backtest import BacktestEngine


def test_backtest_reports_strategy_and_buy_and_hold_after_costs(
    settings, candle_rows
) -> None:
    candles = [
        CandleInput.model_validate(row).to_domain()
        for row in candle_rows(["50", "40", "30", "40", "50", "60"])
    ]
    engine = BacktestEngine(settings)

    result = engine.run(candles)

    assert result.observations == 6
    assert result.strategy_final_equity > 0
    assert result.buy_and_hold_final_equity > 0
    assert result.strategy_max_drawdown >= 0
    assert result.strategy_orders >= 1


def test_backtest_handles_empty_input_and_rejects_gaps(settings, candle_rows) -> None:
    engine = BacktestEngine(settings)
    rows = candle_rows(["100", "101", "102"])
    candles = [CandleInput.model_validate(row).to_domain() for row in rows]
    gap = [candles[0], candles[2]]

    assert engine.run([]).observations == 0
    with pytest.raises(ValueError, match="gap"):
        engine.run(gap)
