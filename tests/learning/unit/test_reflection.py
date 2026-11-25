"""Unit tests for reflection and consolidation services."""

from decimal import Decimal

from btc_trader.learning.domain import (
    ExitReason,
    OutcomeActual,
    OutcomeExpectation,
)
from btc_trader.learning.services.reflection import LessonReflectionService


class TestReflectionService:
    """Tests for LLM reflection service."""

    def test_reflection_service_initialization(self, mock_openai_api_key):
        """Test service initialization with parameters."""
        service = LessonReflectionService(
            api_key=mock_openai_api_key,
            model="gpt-4",
            temperature=0.7,
            max_tokens=1024,
        )

        assert service.model == "gpt-4"
        assert service.temperature == 0.7
        assert service.max_tokens == 1024

    def test_prompt_building_includes_trade_details(self, sample_trade):
        """Test that reflection prompt includes all relevant trade details."""
        service = LessonReflectionService(api_key="test-key")
        prompt = service._build_reflection_prompt(sample_trade)

        # Verify prompt contains key information
        assert "TRADE DETAILS" in prompt
        # Check numeric values are present (formatted or raw)
        assert "45" in prompt  # entry price contains 45
        assert "500" in prompt  # exit price difference
        assert sample_trade.signal.upper() in prompt
        assert sample_trade.market_context.regime.value.upper() in prompt

    def test_actual_direction_calculation_up(self):
        """Test direction detection when price goes up."""
        actual = OutcomeActual(
            entry_price=Decimal("100"),
            exit_price=Decimal("110"),
            exit_reason=ExitReason.TARGET_HIT,
            pnl=Decimal("10"),
            pnl_percent=Decimal("10.0"),
            fee_cost=Decimal("0"),
            holding_minutes=60,
        )

        direction = LessonReflectionService._get_actual_direction(actual)
        assert direction == "UP"

    def test_actual_direction_calculation_down(self):
        """Test direction detection when price goes down."""
        actual = OutcomeActual(
            entry_price=Decimal("100"),
            exit_price=Decimal("90"),
            exit_reason=ExitReason.STOP_LOSS,
            pnl=Decimal("-10"),
            pnl_percent=Decimal("-10.0"),
            fee_cost=Decimal("0"),
            holding_minutes=15,
        )

        direction = LessonReflectionService._get_actual_direction(actual)
        assert direction == "DOWN"

    def test_actual_direction_calculation_flat(self):
        """Test direction detection when price stays flat."""
        actual = OutcomeActual(
            entry_price=Decimal("100"),
            exit_price=Decimal("100"),
            exit_reason=ExitReason.TIMEOUT,
            pnl=Decimal("0"),
            pnl_percent=Decimal("0.0"),
            fee_cost=Decimal("0.5"),
            holding_minutes=1440,
        )

        direction = LessonReflectionService._get_actual_direction(actual)
        assert direction == "FLAT"

    def test_outcome_classification_met_expectation(self):
        """Test outcome classified as MET_EXPECTATION."""
        expected = OutcomeExpectation(
            direction="up",
            magnitude=Decimal("1.0"),
            confidence=Decimal("0.5"),
        )
        actual = OutcomeActual(
            entry_price=Decimal("100"),
            exit_price=Decimal("101"),
            exit_reason=ExitReason.TARGET_HIT,
            pnl=Decimal("1"),
            pnl_percent=Decimal("1.0"),
            fee_cost=Decimal("0"),
            holding_minutes=60,
        )

        outcome = LessonReflectionService._classify_outcome(expected, actual)
        assert outcome == "MET_EXPECTATION"

    def test_outcome_classification_exceeded_expectation(self):
        """Test outcome classified as EXCEEDED_EXPECTATION."""
        expected = OutcomeExpectation(
            direction="up",
            magnitude=Decimal("1.0"),
            confidence=Decimal("0.5"),
        )
        actual = OutcomeActual(
            entry_price=Decimal("100"),
            exit_price=Decimal("105"),
            exit_reason=ExitReason.TARGET_HIT,
            pnl=Decimal("5"),
            pnl_percent=Decimal("5.0"),
            fee_cost=Decimal("0"),
            holding_minutes=120,
        )

        outcome = LessonReflectionService._classify_outcome(expected, actual)
        assert outcome == "EXCEEDED_EXPECTATION"

    def test_outcome_classification_missed_expectation(self):
        """Test outcome classified as MISSED_EXPECTATION."""
        expected = OutcomeExpectation(
            direction="up",
            magnitude=Decimal("1.0"),
            confidence=Decimal("0.5"),
        )
        actual = OutcomeActual(
            entry_price=Decimal("100"),
            exit_price=Decimal("99"),
            exit_reason=ExitReason.STOP_LOSS,
            pnl=Decimal("-1"),
            pnl_percent=Decimal("-1.0"),
            fee_cost=Decimal("0"),
            holding_minutes=10,
        )

        outcome = LessonReflectionService._classify_outcome(expected, actual)
        assert outcome == "MISSED_EXPECTATION"


class TestTradeOutcomeTracking:
    """Tests for trade outcome tracking."""

    def test_profitable_trade_tracking(self):
        """Test that profitable trades are properly tracked."""
        actual = OutcomeActual(
            entry_price=Decimal("45000"),
            exit_price=Decimal("46000"),
            exit_reason=ExitReason.TARGET_HIT,
            pnl=Decimal("1000"),
            pnl_percent=Decimal("2.22"),
            fee_cost=Decimal("10"),
            holding_minutes=120,
        )

        assert actual.pnl > 0
        assert actual.pnl_percent > 0
        assert actual.exit_reason == ExitReason.TARGET_HIT

    def test_losing_trade_tracking(self):
        """Test that losing trades are properly tracked."""
        actual = OutcomeActual(
            entry_price=Decimal("45000"),
            exit_price=Decimal("44500"),
            exit_reason=ExitReason.STOP_LOSS,
            pnl=Decimal("-500"),
            pnl_percent=Decimal("-1.11"),
            fee_cost=Decimal("10"),
            holding_minutes=15,
        )

        assert actual.pnl < 0
        assert actual.pnl_percent < 0
        assert actual.exit_reason == ExitReason.STOP_LOSS

    def test_breakeven_trade_tracking(self):
        """Test that breakeven trades are properly tracked."""
        actual = OutcomeActual(
            entry_price=Decimal("45000"),
            exit_price=Decimal("45000"),
            exit_reason=ExitReason.TIMEOUT,
            pnl=Decimal("-10"),  # Only fees lost
            pnl_percent=Decimal("-0.02"),
            fee_cost=Decimal("10"),
            holding_minutes=1440,
        )

        assert actual.pnl <= 0
        assert abs(actual.pnl_percent) < Decimal("1.0")


class TestExitReasons:
    """Tests for trade exit reasons."""

    def test_all_exit_reasons_valid(self):
        """Test that all exit reasons are defined and accessible."""
        reasons = [
            ExitReason.TARGET_HIT,
            ExitReason.STOP_LOSS,
            ExitReason.SIGNAL_REVERSED,
            ExitReason.DRAWDOWN_HALT,
            ExitReason.TIMEOUT,
        ]

        assert len(reasons) == 5

    def test_exit_reason_values(self):
        """Test exit reason enum string values."""
        assert ExitReason.TARGET_HIT.value == "target_hit"
        assert ExitReason.STOP_LOSS.value == "stop_loss"
        assert ExitReason.DRAWDOWN_HALT.value == "drawdown_halt"
