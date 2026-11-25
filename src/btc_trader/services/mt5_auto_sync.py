import asyncio
import logging
from datetime import UTC, datetime
from threading import Lock

from btc_trader.repositories.candles import CandleConflictError
from btc_trader.services.market_data import MarketDataService
from btc_trader.services.mt5_market_data import (
    MT5ConnectionError,
    MT5MarketDataService,
)

logger = logging.getLogger(__name__)


class MT5AutoSyncService:
    def __init__(
        self,
        market_data: MarketDataService,
        mt5_market_data: MT5MarketDataService,
        *,
        enabled: bool,
        max_import_rows: int,
        initial_candle_count: int,
        sync_interval_seconds: int,
    ) -> None:
        self.market_data = market_data
        self.mt5_market_data = mt5_market_data
        self.enabled = enabled
        self.max_import_rows = max_import_rows
        self.initial_candle_count = initial_candle_count
        self.sync_interval_seconds = sync_interval_seconds
        self.symbol = "BTCUSDm"
        self.interval = "1h"
        self._status_lock = Lock()
        self._status: dict[str, object] = {
            "enabled": enabled,
            "state": "starting" if enabled else "disabled",
            "symbol": self.symbol,
            "interval": self.interval,
            "sync_interval_seconds": sync_interval_seconds,
            "last_attempt_at": None,
            "last_success_at": None,
            "latest_candle_at": None,
            "last_imported": 0,
            "last_duplicates": 0,
            "error": None,
        }

    def status(self) -> dict[str, object]:
        with self._status_lock:
            return self._status.copy()

    async def sync_once(self, count: int) -> None:
        if not self.enabled:
            return

        self._update_status(
            state="syncing",
            last_attempt_at=datetime.now(UTC).isoformat(),
            error=None,
        )
        try:
            latest = await asyncio.to_thread(self.market_data.latest_candle)
            if latest is not None and latest.interval != self.interval:
                raise ValueError(
                    f"MT5 sync uses {self.interval}, but the dataset uses "
                    f"{latest.interval}"
                )
            candles = await asyncio.to_thread(
                self.mt5_market_data.fetch_candles,
                self.symbol,
                self.interval,
                count,
            )
            if latest is not None:
                latest_time = latest.normalized_open_time()
                candles = [
                    candle
                    for candle in candles
                    if candle.normalized_open_time() > latest_time
                ]
            if latest is None and not candles:
                raise ValueError("MT5 returned no candles for the initial sync")
            if candles:
                imported, duplicates = await asyncio.to_thread(
                    self.market_data.import_candles, candles, self.max_import_rows
                )
            else:
                imported, duplicates = 0, 0
        except (
            MT5ConnectionError,
            CandleConflictError,
            OverflowError,
            ValueError,
        ) as exc:
            logger.error("Automatic MT5 candle sync failed: %s", exc)
            self._update_status(state="error", error=str(exc))
            return

        self._update_status(
            state="connected",
            last_success_at=datetime.now(UTC).isoformat(),
            latest_candle_at=(
                candles[-1].normalized_open_time().isoformat()
                if candles
                else latest.normalized_open_time().isoformat()
            ),
            last_imported=imported,
            last_duplicates=duplicates,
            error=None,
        )

    async def run_periodically(self) -> None:
        while True:
            await asyncio.sleep(self.sync_interval_seconds)
            await self.sync_once(min(2, self.max_import_rows))

    def _update_status(self, **values: object) -> None:
        with self._status_lock:
            self._status.update(values)
