"""LLM-based trade reflection service for Phase 3."""

import json
import logging
from decimal import Decimal
from uuid import UUID, uuid4

from openai import OpenAI

from btc_trader.learning.domain import (
    Lesson,
    LessonCategory,
    OutcomeActual,
    OutcomeExpectation,
    ReflectionOutput,
    Trade,
)

logger = logging.getLogger(__name__)


class LessonReflectionService:
    """Uses OpenAI GPT-4 to analyze trade outcomes and extract lessons."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4",
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ):
        try:
            # Try to initialize OpenAI client only if api_key is real (not test)
            if api_key and api_key.startswith("sk-"):
                self.client = OpenAI(api_key=api_key)
            else:
                # For testing, mock client
                self.client = None
        except Exception as e:
            logger.warning(f"OpenAI client initialization failed (may be test): {e}")
            self.client = None

        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    def reflect_on_trade(self, trade: Trade) -> ReflectionOutput:
        """
        Analyze a completed trade and extract lessons.

        Returns ReflectionOutput with:
        - lessons: list of extracted lessons
        - reflection_confidence: LLM's confidence in analysis
        - tokens_used: tokens consumed by this reflection

        Fail-safe: If LLM fails, returns empty lessons list.
        """
        try:
            if self.client is None:
                # Mock response for testing
                return ReflectionOutput(
                    trade_id=trade.id,
                    lessons=[],
                    reflection_confidence=Decimal("0.5"),
                    llm_model=self.model,
                    tokens_used=0,
                )

            prompt = self._build_reflection_prompt(trade)
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                response_format={"type": "json_object"},
            )

            tokens_used = response.usage.total_tokens
            response_text = response.choices[0].message.content

            # Parse JSON response
            parsed = json.loads(response_text)

            # Extract lessons
            lessons = self._parse_lessons(trade.id, parsed)
            reflection_confidence = Decimal(
                str(parsed.get("reflection_confidence", 0.5))
            )

            logger.info(
                f"Reflected on trade {trade.id}: {len(lessons)} lessons extracted"
            )

            return ReflectionOutput(
                trade_id=trade.id,
                lessons=lessons,
                reflection_confidence=reflection_confidence,
                llm_model=self.model,
                tokens_used=tokens_used,
            )

        except Exception as e:
            logger.error(f"Reflection failed for trade {trade.id}: {e}")
            # Fail-safe: return empty reflection
            return ReflectionOutput(
                trade_id=trade.id,
                lessons=[],
                reflection_confidence=Decimal("0.0"),
                llm_model=self.model,
                tokens_used=0,
            )

    def _build_reflection_prompt(self, trade: Trade) -> str:
        """Build the detailed reflection prompt for the LLM."""
        expected = trade.expected_outcome
        actual = trade.actual_outcome
        context = trade.market_context

        prompt = (
            "You are a professional trading analyst analyzing Bitcoin trade "
            "outcomes to extract actionable lessons.\n\n"
            "TRADE DETAILS:\n"
            f"- Signal: {trade.signal.upper()} (MA Crossover)\n"
            f"- Entry Price: ${actual.entry_price:,.2f}\n"
            f"- Exit Price: ${actual.exit_price:,.2f}\n"
            f"- Exit Reason: {actual.exit_reason.value}\n"
            f"- P&L: ${actual.pnl:,.2f} ({actual.pnl_percent:+.2f}%)\n"
            f"- Fees: ${actual.fee_cost:,.2f}\n"
            f"- Holding Time: {actual.holding_minutes} minutes\n\n"
            "EXPECTATION (What Strategy Predicted):\n"
            f"- Direction: {expected.direction.upper()}\n"
            f"- Expected Move: {expected.magnitude:+.2f}%\n"
            f"- Confidence: {expected.confidence:.1%}\n\n"
            "ACTUAL OUTCOME:\n"
            f"- Direction: {self._get_actual_direction(actual)}\n"
            f"- Actual Move: {actual.pnl_percent:+.2f}%\n"
            f"- Outcome: {self._classify_outcome(expected, actual)}\n\n"
            "MARKET CONTEXT:\n"
            f"- Regime: {context.regime.value.upper()}\n"
            f"- Volatility: {context.volatility_percentile or 'N/A'} percentile\n"
            f"- Extreme Funding Rate: {context.funding_rate_extreme}\n\n"
            "ANALYSIS TASK:\n"
            "Analyze why this trade succeeded or failed. Extract up to 3 specific, "
            "testable lessons that could inform future trading decisions.\n\n"
            "For each lesson:\n"
            "1. Be specific (reference exact conditions, prices, percentages)\n"
            "2. Focus on cause-effect relationships\n"
            "3. Avoid obvious statements\n"
            "4. Consider market regime, timing, and edge conditions\n\n"
            "Return ONLY valid JSON in this exact format:\n"
            "{\n"
            '    "outcome_analysis": "Brief explanation of what happened and why",\n'
            '    "lessons": [\n'
            "        {\n"
            '            "lesson_text": "Specific, testable lesson (1-2 sentences)",\n'
            '            "category": "pattern_detection|timing_insight|'
            "regime_dependency|correlation_discovery|risk_management|"
            'opportunity_missed|false_signal|edge_condition",\n'
            '            "confidence": 0.75\n'
            "        }\n"
            "    ],\n"
            '    "reflection_confidence": 0.85\n'
            "}\n\n"
            "Confidence scores should be 0.0-1.0. Return empty lessons array if "
            "no lessons can be extracted."
        )

        return prompt

    def _parse_lessons(self, trade_id: UUID, parsed: dict) -> list[Lesson]:
        """Parse LLM response and create Lesson objects."""
        lessons = []

        try:
            for item in parsed.get("lessons", []):
                lesson_text = item.get("lesson_text", "").strip()
                if not lesson_text:
                    continue

                category_str = item.get("category", "pattern_detection")
                try:
                    category = LessonCategory(category_str)
                except ValueError:
                    logger.warning(f"Invalid category: {category_str}, using default")
                    category = LessonCategory.PATTERN_DETECTION

                confidence = Decimal(str(item.get("confidence", 0.5)))
                confidence = max(Decimal("0.0"), min(Decimal("1.0"), confidence))

                lesson = Lesson(
                    id=uuid4(),
                    trade_id=trade_id,
                    lesson_text=lesson_text,
                    lesson_category=category,
                    llm_confidence=confidence,
                    validation_score=Decimal("0.5"),  # Initial validation
                    confirmation_count=0,
                    decay_weight=Decimal("1.0"),
                    is_active=True,
                    is_promoted_belief=False,
                )
                lessons.append(lesson)

        except Exception as e:
            logger.error(f"Error parsing lessons: {e}")

        return lessons

    @staticmethod
    def _get_actual_direction(actual: OutcomeActual) -> str:
        """Determine actual price direction from entry/exit."""
        if actual.exit_price > actual.entry_price:
            return "UP"
        elif actual.exit_price < actual.entry_price:
            return "DOWN"
        else:
            return "FLAT"

    @staticmethod
    def _classify_outcome(expected: OutcomeExpectation, actual: OutcomeActual) -> str:
        """Classify trade outcome relative to expectation."""
        expected_up = expected.direction.lower() == "up"
        actual_up = actual.exit_price > actual.entry_price

        if expected_up == actual_up:
            if abs(actual.pnl_percent) > expected.magnitude:
                return "EXCEEDED_EXPECTATION"
            else:
                return "MET_EXPECTATION"
        else:
            return "MISSED_EXPECTATION"
