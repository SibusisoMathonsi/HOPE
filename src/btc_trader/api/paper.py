from decimal import Decimal

from fastapi import APIRouter, Header, HTTPException, Query, Request

from btc_trader.services.backtest import BacktestDataError
from btc_trader.services.paper_trading import (
    MarketDataGap,
    PaperSessionConflict,
    PaperTradingService,
)

router = APIRouter(prefix="/api/v1/paper", tags=["paper"])


def _format_session(session: dict[str, object]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in session.items():
        result[key] = format(value, "f") if isinstance(value, Decimal) else value
    return result


def _service(request: Request) -> PaperTradingService:
    return request.app.state.paper_trading


@router.get("/auto/status")
def get_auto_simulation_status(request: Request) -> dict[str, object]:
    return request.app.state.paper_auto_simulation.status()


@router.get("/session")
def get_session(request: Request) -> dict[str, object]:
    return _format_session(_service(request).get_session())


@router.get("/sessions")
def list_sessions(
    request: Request, limit: int = Query(default=50, ge=1, le=500)
) -> dict[str, object]:
    return {"sessions": _service(request).sessions(limit)}


@router.post("/session/start")
def start_session(request: Request) -> dict[str, object]:
    try:
        return _format_session(_service(request).start())
    except PaperSessionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/session/new")
def new_session(request: Request) -> dict[str, object]:
    try:
        return _format_session(_service(request).new_session())
    except PaperSessionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/session/pause")
def pause_session(request: Request) -> dict[str, object]:
    return _format_session(_service(request).pause())


@router.post("/session/step")
def process_step(
    request: Request,
    idempotency_key: str = Header(
        alias="Idempotency-Key", min_length=1, max_length=200
    ),
) -> dict[str, object]:
    try:
        result = _service(request).step(idempotency_key)
    except (PaperSessionConflict, MarketDataGap) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "processed": result.processed,
        "open_time": result.open_time,
        "signal": result.signal.value,
        "status": result.status,
        "fill": result.fill,
        "equity": format(result.equity, "f"),
        "drawdown": format(result.drawdown, "f"),
    }


@router.get("/portfolio")
def get_portfolio(request: Request) -> dict[str, str]:
    return _service(request).portfolio()


@router.get("/decisions")
def list_decisions(
    request: Request, limit: int = Query(default=100, ge=1, le=1000)
) -> dict[str, object]:
    return {"decisions": _service(request).decisions(limit)}


@router.get("/fills")
def list_fills(
    request: Request, limit: int = Query(default=100, ge=1, le=1000)
) -> dict[str, object]:
    return {"fills": _service(request).fills(limit)}


@router.get("/performance")
def performance(request: Request) -> dict[str, object]:
    try:
        return _service(request).performance()
    except BacktestDataError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
