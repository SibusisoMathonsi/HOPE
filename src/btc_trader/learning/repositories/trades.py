"""Repository for trade records (linking Phase 1-2 to Phase 3)."""

import logging
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from btc_trader.learning.domain import (
    ExitReason,
    MarketContext,
    MarketRegime,
    OutcomeActual,
    OutcomeExpectation,
    Trade,
)
from btc_trader.learning.models import DBTrade

logger = logging.getLogger(__name__)


class TradeRepository:
    """Manage trade records for reflection and learning."""

    @staticmethod
    def create_trade(
        db_session: Session,
        session_id: int,
        decision_id: int,
        signal: str,
        expected_outcome: OutcomeExpectation,
        actual_outcome: OutcomeActual,
        market_context: MarketContext,
    ) -> UUID:
        """
        Create a new trade record from a closed paper trade.

        Called after a paper trading session completes a trade.
        """
        db_trade = DBTrade(
            session_id=session_id,
            decision_id=decision_id,
            signal=signal,
            expected_direction=expected_outcome.direction,
            expected_magnitude=actual_outcome.pnl_percent,  # Actual move
            expected_confidence=expected_outcome.confidence,
            entry_price=actual_outcome.entry_price,
            exit_price=actual_outcome.exit_price,
            exit_reason=actual_outcome.exit_reason,
            pnl=actual_outcome.pnl,
            pnl_percent=actual_outcome.pnl_percent,
            fee_cost=actual_outcome.fee_cost,
            holding_minutes=actual_outcome.holding_minutes,
            market_regime=market_context.regime,
            volatility_percentile=market_context.volatility_percentile,
            funding_rate_extreme=market_context.funding_rate_extreme,
        )

        db_session.add(db_trade)
        db_session.commit()

        logger.info(f"Created trade record {db_trade.id}")
        return db_trade.id

    @staticmethod
    def get_pending_trades(db_session: Session, limit: int = 100) -> list[Trade]:
        """Get all trades pending reflection."""
        db_trades = (
            db_session.query(DBTrade)
            .filter(DBTrade.reflection_status == "pending")
            .limit(limit)
            .all()
        )

        trades = [
            Trade(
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
                reflection_status=db_trade.reflection_status,
                created_at=db_trade.created_at,
            )
            for db_trade in db_trades
        ]

        return trades

    @staticmethod
    def mark_reflected(db_session: Session, trade_id: UUID) -> None:
        """Mark a trade as reflected."""
        db_trade = db_session.query(DBTrade).filter(DBTrade.id == trade_id).first()
        if db_trade:
            db_trade.reflection_status = "completed"
            db_trade.reflection_completed_at = datetime.utcnow()
            db_session.commit()

    @staticmethod
    def get_trade_count(db_session: Session) -> int:
        """Get total trade count."""
        return db_session.query(DBTrade).count()
