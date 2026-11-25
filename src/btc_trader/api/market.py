import csv
import io
import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError
from starlette.datastructures import UploadFile

from btc_trader.api.schemas import CandleImportRequest
from btc_trader.domain.candles import Candle
from btc_trader.repositories.candles import CandleConflictError, time_text
from btc_trader.services.market_data import MarketDataService
from btc_trader.services.mt5_market_data import MT5ConnectionError

router = APIRouter(prefix="/api/v1/market", tags=["market"])


class MT5ImportRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    interval: Literal["1m", "5m", "15m", "1h", "4h", "1d"]
    count: int = Field(ge=1, le=10000)


def _validation_details(error: ValidationError) -> list[dict[str, object]]:
    return [
        {
            "loc": list(item["loc"]),
            "msg": item["msg"],
            "type": item["type"],
        }
        for item in error.errors(include_input=False)
    ]


def _parse_candles(payload: object) -> list[Candle]:
    try:
        request = CandleImportRequest.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=_validation_details(exc)) from exc
    try:
        return [item.to_domain() for item in request.candles]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _parse_csv(content: bytes, maximum_rows: int) -> list[Candle]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=422, detail="CSV must be UTF-8 encoded"
        ) from exc
    reader = csv.DictReader(io.StringIO(text))
    expected = {
        "symbol",
        "interval",
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
    }
    if (
        reader.fieldnames is None
        or len(reader.fieldnames) != len(expected)
        or set(reader.fieldnames) != expected
    ):
        raise HTTPException(status_code=422, detail="CSV headers do not match schema")
    rows = []
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise HTTPException(status_code=422, detail="CSV row has missing fields")
        rows.append(row)
        if len(rows) > maximum_rows:
            raise HTTPException(status_code=413, detail="CSV row limit exceeded")
    return _parse_candles({"candles": rows})


@router.post("/candles/import", status_code=201)
async def import_candles(request: Request, response: Response) -> dict[str, int]:
    settings = request.app.state.settings
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
    if content_type == "application/json":
        try:
            payload = await request.json()
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=422, detail="request body is not valid JSON"
            ) from exc
        candles = _parse_candles(payload)
    elif content_type == "multipart/form-data":
        form = await request.form(max_files=1, max_fields=1)
        uploaded = form.get("file")
        if not isinstance(uploaded, UploadFile):
            raise HTTPException(
                status_code=422, detail="multipart field 'file' is required"
            )
        contents = await uploaded.read(settings.max_request_bytes + 1)
        if len(contents) > settings.max_request_bytes:
            raise HTTPException(status_code=413, detail="CSV file exceeds size limit")
        candles = _parse_csv(contents, settings.max_import_rows)
    else:
        raise HTTPException(
            status_code=415,
            detail="content type must be application/json or multipart/form-data",
        )

    service: MarketDataService = request.app.state.market_data
    try:
        imported, duplicates = service.import_candles(candles, settings.max_import_rows)
    except CandleConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if imported == 0:
        response.status_code = 200
    return {"imported": imported, "duplicates": duplicates}


@router.get("/mt5/symbols")
def list_mt5_symbols(request: Request) -> dict[str, list[str]]:
    try:
        symbols = request.app.state.mt5_market_data.list_bitcoin_symbols()
    except MT5ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"symbols": symbols}


@router.get("/mt5/status")
def mt5_sync_status(request: Request) -> dict[str, object]:
    return request.app.state.mt5_auto_sync.status()


@router.get("/mt5/account")
def mt5_account_snapshot(request: Request) -> dict[str, object]:
    symbol = request.app.state.mt5_auto_sync.symbol
    try:
        snapshot = request.app.state.mt5_market_data.account_snapshot(symbol)
    except MT5ConnectionError as exc:
        return {"state": "error", "symbol": symbol, "error": str(exc)}
    return {"state": "connected", "symbol": symbol, **snapshot}


@router.post("/mt5/import", status_code=201)
def import_mt5_candles(
    payload: MT5ImportRequest, request: Request, response: Response
) -> dict[str, int]:
    settings = request.app.state.settings
    if payload.count > settings.max_import_rows:
        raise HTTPException(status_code=413, detail="MT5 candle limit exceeded")
    try:
        candles = request.app.state.mt5_market_data.fetch_candles(
            payload.symbol, payload.interval, payload.count
        )
    except MT5ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    service: MarketDataService = request.app.state.market_data
    try:
        imported, duplicates = service.import_candles(candles, settings.max_import_rows)
    except CandleConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if imported == 0:
        response.status_code = 200
    return {"imported": imported, "duplicates": duplicates}


@router.get("/candles")
def list_candles(
    request: Request,
    limit: int = Query(default=1000, ge=1, le=5000),
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, list[dict[str, str]]]:
    if start is not None and start.tzinfo is None:
        raise HTTPException(status_code=422, detail="start must include a timezone")
    if end is not None and end.tzinfo is None:
        raise HTTPException(status_code=422, detail="end must include a timezone")
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=422, detail="start must not be after end")
    rows = request.app.state.market_data.list_candles(limit, start, end)
    result = []
    for _, candle in rows:
        result.append(
            {
                "symbol": candle.symbol,
                "interval": candle.interval,
                "open_time": time_text(candle.normalized_open_time()),
                "open": format(candle.open, "f"),
                "high": format(candle.high, "f"),
                "low": format(candle.low, "f"),
                "close": format(candle.close, "f"),
                "volume": format(candle.volume, "f"),
            }
        )
    return {"candles": result}
