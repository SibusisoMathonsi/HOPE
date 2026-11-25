import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from btc_trader.api.health import router as health_router
from btc_trader.api.market import router as market_router
from btc_trader.api.paper import router as paper_router
from btc_trader.api.views import router as views_router
from btc_trader.config import Settings
from btc_trader.db import Database
from btc_trader.middleware import RequestContextMiddleware, RequestTooLarge
from btc_trader.repositories.candles import CandleRepository
from btc_trader.repositories.events import EventsRepository
from btc_trader.repositories.paper_trading import PaperRepository
from btc_trader.services.market_data import MarketDataService
from btc_trader.services.mt5_auto_sync import MT5AutoSyncService
from btc_trader.services.mt5_market_data import MT5MarketDataService
from btc_trader.services.paper_auto_run import PaperAutoSimulationService
from btc_trader.services.paper_trading import PaperTradingService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings.database_path)
    events = EventsRepository()
    candle_repository = CandleRepository(events)
    paper_repository = PaperRepository(events)
    market_data = MarketDataService(
        database, candle_repository, settings.max_dataset_candles
    )
    mt5_market_data = MT5MarketDataService()
    mt5_auto_sync = MT5AutoSyncService(
        market_data,
        mt5_market_data,
        enabled=settings.mt5_auto_sync,
        max_import_rows=settings.max_import_rows,
        initial_candle_count=settings.mt5_initial_candle_count,
        sync_interval_seconds=settings.mt5_sync_interval_seconds,
    )

    paper_trading = PaperTradingService(database, settings, paper_repository, events)
    paper_auto_simulation = PaperAutoSimulationService(
        paper_trading,
        enabled=settings.paper_auto_run,
        interval_seconds=settings.paper_auto_interval_seconds,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.initialize()
        with database.transaction() as connection:
            paper_repository.ensure_session(connection, settings)
        tasks = []
        if settings.mt5_auto_sync:
            await mt5_auto_sync.sync_once(settings.mt5_initial_candle_count)
            tasks.append(asyncio.create_task(mt5_auto_sync.run_periodically()))
        if settings.paper_auto_run:
            tasks.append(asyncio.create_task(paper_auto_simulation.run_periodically()))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(title="BTC Paper-Trading Research Platform", lifespan=lifespan)
    app.state.settings = settings
    app.state.database = database
    app.state.market_data = market_data
    app.state.mt5_market_data = mt5_market_data
    app.state.mt5_auto_sync = mt5_auto_sync
    app.state.paper_trading = paper_trading
    app.state.paper_auto_simulation = paper_auto_simulation
    app.mount(
        "/static",
        StaticFiles(directory=str(Path(__file__).parent / "static")),
        name="static",
    )
    app.add_middleware(
        RequestContextMiddleware, maximum_bytes=settings.max_request_bytes
    )
    app.include_router(health_router)
    app.include_router(market_router)
    app.include_router(paper_router)
    app.include_router(views_router)

    @app.exception_handler(RequestTooLarge)
    async def request_too_large_handler(
        request: Request, error: RequestTooLarge
    ) -> JSONResponse:
        return JSONResponse(
            status_code=413,
            content={"detail": "request body exceeds configured size limit"},
            headers={"x-request-id": request.state.request_id},
        )

    return app
