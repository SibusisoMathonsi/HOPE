import asyncio
import logging
from datetime import UTC, datetime
from uuid import uuid4

from btc_trader.services.paper_trading import (
    MarketDataGap,
    PaperSessionConflict,
    PaperTradingService,
)

logger = logging.getLogger(__name__)


class PaperAutoSimulationService:
    def __init__(
        self,
        paper_trading: PaperTradingService,
        *,
        enabled: bool,
        interval_seconds: int,
    ) -> None:
        self.paper_trading = paper_trading
        self.enabled = enabled
        self.interval_seconds = interval_seconds
        self._active_session_id: int | None = None
        self._status: dict[str, object] = {
            "enabled": enabled,
            "state": "starting" if enabled else "disabled",
            "interval_seconds": interval_seconds,
            "last_processed_open_time": None,
            "last_success_at": None,
            "error": None,
        }

    def status(self) -> dict[str, object]:
        return self._status.copy()

    async def tick(self) -> None:
        if not self.enabled:
            return

        session = await asyncio.to_thread(self.paper_trading.get_session)
        session_id = int(session["id"])

        if session["status"] == "halted":
            self._active_session_id = session_id
            self._update_status(state="halted", error=None)
            return

        if not await asyncio.to_thread(self.paper_trading.has_market_data):
            self._update_status(state="waiting_for_data", error=None)
            return

        if session_id != self._active_session_id:
            if session["status"] != "running":
                session = await asyncio.to_thread(self.paper_trading.start)
            self._active_session_id = int(session["id"])
        elif session["status"] != "running":
            self._update_status(state="paused", error=None)
            return

        if not await asyncio.to_thread(self.paper_trading.has_unprocessed_candle):
            self._update_status(state="waiting_for_candle", error=None)
            return

        try:
            result = await asyncio.to_thread(
                self.paper_trading.step, f"automatic-{uuid4()}"
            )
        except PaperSessionConflict:
            session = await asyncio.to_thread(self.paper_trading.get_session)
            if session["status"] == "halted":
                self._active_session_id = int(session["id"])
                self._update_status(state="halted", error=None)
                return
            if session["status"] != "running":
                self._update_status(state="paused", error=None)
                return
            if not await asyncio.to_thread(self.paper_trading.has_unprocessed_candle):
                self._update_status(state="waiting_for_candle", error=None)
                return
            raise

        self._update_status(
            state="halted" if result.status == "halted" else "running",
            last_processed_open_time=result.open_time,
            last_success_at=datetime.now(UTC).isoformat(),
            error=None,
        )

    async def run_periodically(self) -> None:
        while True:
            try:
                await self.tick()
            except (MarketDataGap, PaperSessionConflict) as exc:
                logger.exception(
                    "Automatic paper simulation could not process a candle"
                )
                self._update_status(state="error", error=str(exc))
            await asyncio.sleep(self.interval_seconds)

    def _update_status(self, **values: object) -> None:
        self._status.update(values)
