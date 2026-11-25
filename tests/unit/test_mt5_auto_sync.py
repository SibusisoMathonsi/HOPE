import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from threading import Event

from btc_trader.domain.candles import Candle
from btc_trader.services.mt5_auto_sync import MT5AutoSyncService


def test_periodic_sync_rechecks_recent_closed_candles() -> None:
    candle = Candle(
        symbol="BTC-USD",
        interval="1h",
        open_time=datetime(2026, 1, 1, tzinfo=UTC),
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
        volume=Decimal("10"),
    )
    counts = []
    completed_two_syncs = Event()
    import_count = 0

    class FakeMarketData:
        def latest_candle(self):
            return None

        def import_candles(self, candles, maximum_rows):
            nonlocal import_count
            import_count += 1
            if import_count >= 2:
                completed_two_syncs.set()
            return 0, len(candles)

    class FakeMT5MarketData:
        def fetch_candles(self, symbol, interval, count):
            counts.append(count)
            return [candle]

    sync = MT5AutoSyncService(
        FakeMarketData(),
        FakeMT5MarketData(),
        enabled=True,
        max_import_rows=10,
        initial_candle_count=5,
        sync_interval_seconds=0.01,
    )

    async def run_for_a_few_intervals() -> None:
        task = asyncio.create_task(sync.run_periodically())
        reached_two_syncs = await asyncio.to_thread(completed_two_syncs.wait, 2)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        assert reached_two_syncs

    asyncio.run(run_for_a_few_intervals())

    assert len(counts) >= 2
    assert set(counts) == {2}
    assert sync.status()["state"] == "connected"
