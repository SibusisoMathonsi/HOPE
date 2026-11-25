"""Consolidation pipeline for learning layer."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import Session

from btc_trader.learning.domain import ConsolidationReport, ConsolidationStatus
from btc_trader.learning.models import (
    DBBelief,
    DBConsolidationRun,
    DBLesson,
    DBTrade,
)

logger = logging.getLogger(__name__)


class ConsolidationPipelineService:
    """
    Runs consolidation pipeline:
    1. Reflect on pending trades
    2. Deduplicate similar lessons
    3. Apply decay to old lessons
    4. Promote high-confidence lessons to beliefs
    5. Prune inactive/stale knowledge
    """

    MIN_BELIEF_CONFIRMATION_COUNT = 20
    MIN_BELIEF_CONFIDENCE = Decimal("0.7")
    PRUNE_AGE_DAYS = 90
    DECAY_LAMBDA = 0.1

    def __init__(self, db_session: Session, reflection_service, knowledge_base_service):
        self.db_session = db_session
        self.reflection_service = reflection_service
        self.knowledge_base = knowledge_base_service

    def run_consolidation(self) -> ConsolidationReport:
        """
        Run full consolidation pipeline.

        Returns ConsolidationReport with counts of all operations.
        """
        start_time = datetime.utcnow()
        run_record = None

        try:
            # Create run record with initial values
            run_record = DBConsolidationRun(
                lessons_processed=0,
                lessons_deduplicated=0,
                lessons_pruned=0,
                new_beliefs_created=0,
                beliefs_decayed=0,
                total_duration_seconds=Decimal("0"),
                status=ConsolidationStatus.RUNNING,
            )
            self.db_session.add(run_record)
            self.db_session.flush()

            # 1. Reflect on pending trades
            lessons_processed = self._reflect_on_pending_trades()

            # 2. Deduplicate similar lessons
            lessons_deduplicated = self._deduplicate_similar_lessons()

            # 3. Apply decay to old lessons
            self._apply_decay_to_lessons()

            # 4. Promote lessons to beliefs
            new_beliefs_created = self._promote_lessons_to_beliefs()

            # 5. Prune stale knowledge
            lessons_pruned = self._prune_inactive_knowledge()

            # 6. Decay beliefs
            beliefs_decayed = self._decay_beliefs()

            # Calculate duration
            duration = datetime.utcnow() - start_time
            duration_seconds = duration.total_seconds()

            # Update run record
            run_record.lessons_processed = lessons_processed
            run_record.lessons_deduplicated = lessons_deduplicated
            run_record.lessons_pruned = lessons_pruned
            run_record.new_beliefs_created = new_beliefs_created
            run_record.beliefs_decayed = beliefs_decayed
            run_record.total_duration_seconds = Decimal(str(duration_seconds))
            run_record.status = ConsolidationStatus.COMPLETED

            self.db_session.commit()

            report = ConsolidationReport(
                lessons_processed=lessons_processed,
                lessons_deduplicated=lessons_deduplicated,
                lessons_pruned=lessons_pruned,
                new_beliefs_created=new_beliefs_created,
                beliefs_decayed=beliefs_decayed,
                total_duration_seconds=Decimal(str(duration_seconds)),
                status=ConsolidationStatus.COMPLETED,
            )

            logger.info(f"Consolidation completed: {report}")
            return report

        except Exception as e:
            logger.error(f"Consolidation failed: {e}")

            # Update run record with error
            if run_record:
                run_record.status = ConsolidationStatus.FAILED
                run_record.error_message = str(e)
                self.db_session.commit()

            return ConsolidationReport(
                lessons_processed=0,
                lessons_deduplicated=0,
                lessons_pruned=0,
                new_beliefs_created=0,
                beliefs_decayed=0,
                total_duration_seconds=Decimal("0"),
                status=ConsolidationStatus.FAILED,
                error_message=str(e),
            )

    def _reflect_on_pending_trades(self) -> int:
        """Reflect on all trades with status='pending'."""
        try:
            pending_trades = (
                self.db_session.query(DBTrade)
                .filter(DBTrade.reflection_status == "pending")
                .limit(100)  # Process in batches
                .all()
            )

            count = 0
            for db_trade in pending_trades:
                # Build Trade domain object
                from btc_trader.learning.domain import (
                    ExitReason,
                    MarketContext,
                    MarketRegime,
                    OutcomeActual,
                    OutcomeExpectation,
                    Trade,
                )

                trade = Trade(
                    id=db_trade.id,
                    session_id=db_trade.session_id,
                    decision_id=db_trade.decision_id,
                    signal=db_trade.signal,
                    expected_outcome=OutcomeExpectation(
                        direction=db_trade.expected_direction,
                        magnitude=Decimal(str(db_trade.expected_magnitude)),
                        confidence=Decimal(str(db_trade.expected_confidence)),
                    ),
                    actual_outcome=OutcomeActual(
                        entry_price=Decimal(str(db_trade.entry_price)),
                        exit_price=Decimal(str(db_trade.exit_price)),
                        exit_reason=ExitReason(db_trade.exit_reason.value),
                        pnl=Decimal(str(db_trade.pnl)),
                        pnl_percent=Decimal(str(db_trade.pnl_percent)),
                        fee_cost=Decimal(str(db_trade.fee_cost)),
                        holding_minutes=db_trade.holding_minutes,
                    ),
                    market_context=MarketContext(
                        regime=MarketRegime(db_trade.market_regime.value),
                        volatility_percentile=(
                            Decimal(str(db_trade.volatility_percentile))
                            if db_trade.volatility_percentile
                            else None
                        ),
                        funding_rate_extreme=db_trade.funding_rate_extreme,
                    ),
                )

                # Reflect
                reflection_output = self.reflection_service.reflect_on_trade(trade)

                # Store lessons
                for lesson in reflection_output.lessons:
                    self.knowledge_base.store_lesson(self.db_session, lesson)

                # Update trade status
                db_trade.reflection_status = "completed"
                db_trade.reflection_completed_at = datetime.utcnow()
                count += 1

            self.db_session.commit()
            logger.info(f"Reflected on {count} pending trades")
            return count

        except Exception as e:
            logger.error(f"Reflection batch failed: {e}")
            return 0

    def _deduplicate_similar_lessons(self) -> int:
        """
        Find highly similar lessons and merge them.

        Keep highest confidence, sum confirmation counts.
        Returns number of deduplicates merged.
        """
        # Note: Requires pgvector similarity search
        # Placeholder for now
        logger.warning("Deduplication not yet implemented")
        return 0

    def _apply_decay_to_lessons(self) -> None:
        """Apply exponential decay to all active lessons."""
        try:
            all_lessons = (
                self.db_session.query(DBLesson).filter(DBLesson.is_active).all()
            )

            for db_lesson in all_lessons:
                if db_lesson.created_at:
                    days_old = (datetime.utcnow() - db_lesson.created_at).days
                    decay_weight = self.knowledge_base.apply_decay(
                        days_old, self.DECAY_LAMBDA
                    )
                    db_lesson.decay_weight = decay_weight

            self.db_session.commit()
            logger.info(f"Applied decay to {len(all_lessons)} lessons")

        except Exception as e:
            logger.error(f"Decay application failed: {e}")

    def _promote_lessons_to_beliefs(self) -> int:
        """
        Promote high-confidence lessons to beliefs.

        Criteria:
        - confirmation_count >= 20
        - llm_confidence >= 0.7
        - decay_weight >= 0.5
        """
        try:
            # Find promotion candidates
            candidates = (
                self.db_session.query(DBLesson)
                .filter(DBLesson.is_active)
                .filter(~DBLesson.is_promoted_belief)
                .filter(
                    DBLesson.confirmation_count >= self.MIN_BELIEF_CONFIRMATION_COUNT
                )
                .filter(DBLesson.llm_confidence >= self.MIN_BELIEF_CONFIDENCE)
                .filter(DBLesson.decay_weight >= Decimal("0.5"))
                .all()
            )

            count = 0
            for db_lesson in candidates:
                belief = DBBelief(
                    id=uuid4(),
                    belief_text=db_lesson.lesson_text,
                    confirmation_count=db_lesson.confirmation_count,
                    statistical_confidence=Decimal(str(db_lesson.llm_confidence)),
                    decay_weight=db_lesson.decay_weight,
                    is_active=True,
                )
                self.db_session.add(belief)

                # Mark lesson as promoted
                db_lesson.is_promoted_belief = True

                count += 1

            self.db_session.commit()
            logger.info(f"Promoted {count} lessons to beliefs")
            return count

        except Exception as e:
            logger.error(f"Belief promotion failed: {e}")
            return 0

    def _prune_inactive_knowledge(self) -> int:
        """
        Prune stale knowledge.

        Remove:
        - Lessons with decay_weight < 0.1 not re-confirmed
        - Lessons inactive for > 90 days
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=self.PRUNE_AGE_DAYS)

            # Prune low-decay lessons
            count_low_decay = (
                self.db_session.query(DBLesson)
                .filter(DBLesson.decay_weight < Decimal("0.1"))
                .filter(
                    (DBLesson.last_confirmed_at.is_(None))
                    | (DBLesson.last_confirmed_at < cutoff_date)
                )
                .delete()
            )

            # Prune very old inactive lessons
            count_old = (
                self.db_session.query(DBLesson)
                .filter(~DBLesson.is_active)
                .filter(DBLesson.created_at < cutoff_date)
                .delete()
            )

            self.db_session.commit()
            total_pruned = count_low_decay + count_old
            logger.info(f"Pruned {total_pruned} stale lessons")
            return total_pruned

        except Exception as e:
            logger.error(f"Pruning failed: {e}")
            return 0

    def _decay_beliefs(self) -> int:
        """Apply decay to beliefs and deactivate very stale ones."""
        try:
            all_beliefs = (
                self.db_session.query(DBBelief).filter(DBBelief.is_active).all()
            )

            count = 0
            for db_belief in all_beliefs:
                if db_belief.last_reconfirmed_at:
                    days_old = (datetime.utcnow() - db_belief.last_reconfirmed_at).days
                    decay_weight = self.knowledge_base.apply_decay(
                        days_old, self.DECAY_LAMBDA
                    )
                    db_belief.decay_weight = decay_weight

                    # Deactivate if too stale
                    if db_belief.decay_weight < Decimal("0.2"):
                        db_belief.is_active = False
                        count += 1

            self.db_session.commit()
            logger.info(f"Decayed {len(all_beliefs)} beliefs, deactivated {count}")
            return count

        except Exception as e:
            logger.error(f"Belief decay failed: {e}")
            return 0
