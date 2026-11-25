from copy import deepcopy

from fastapi.testclient import TestClient

from btc_trader.app import create_app
from btc_trader.config import Settings


def test_imports_valid_candles_and_reports_duplicates(client, candle_rows) -> None:
    rows = candle_rows(["100", "101"])

    first = client.post("/api/v1/market/candles/import", json={"candles": rows})
    second = client.post("/api/v1/market/candles/import", json={"candles": rows})

    assert first.status_code == 201
    assert first.json() == {"imported": 2, "duplicates": 0}
    assert second.status_code == 200
    assert second.json() == {"imported": 0, "duplicates": 2}


def test_invalid_batch_is_atomic(client, candle_rows) -> None:
    rows = candle_rows(["100", "101"])
    rows[1]["high"] = "1"

    response = client.post("/api/v1/market/candles/import", json={"candles": rows})

    assert response.status_code == 422
    assert client.get("/api/v1/market/candles").json() == {"candles": []}


def test_conflicting_duplicate_is_rejected(client, candle_rows) -> None:
    rows = candle_rows(["100"])
    client.post("/api/v1/market/candles/import", json={"candles": rows})
    conflict = candle_rows(["101"])

    response = client.post("/api/v1/market/candles/import", json={"candles": conflict})

    assert response.status_code == 409
    assert len(client.get("/api/v1/market/candles").json()["candles"]) == 1


def test_conflicting_row_rolls_back_prior_rows_in_the_same_batch(
    client, candle_rows
) -> None:
    rows = candle_rows(["100", "101"])
    client.post("/api/v1/market/candles/import", json={"candles": [rows[1]]})
    batch = deepcopy(rows)
    batch[1].update({"open": "102", "high": "103", "low": "101", "close": "102"})

    response = client.post("/api/v1/market/candles/import", json={"candles": batch})

    assert response.status_code == 409
    result = client.get("/api/v1/market/candles").json()["candles"]
    assert len(result) == 1
    assert result[0]["open"] == "101"


def test_import_rejects_empty_or_oversized_batches(client, candle_rows) -> None:
    empty_response = client.post("/api/v1/market/candles/import", json={"candles": []})
    oversized_response = client.post(
        "/api/v1/market/candles/import",
        json={"candles": candle_rows(["100"] * 10001)},
    )

    assert empty_response.status_code == 422
    assert oversized_response.status_code == 413


def test_imports_csv_and_filters_candles_by_time(client) -> None:
    csv_data = (
        "symbol,interval,open_time,open,high,low,close,volume\n"
        "BTC-USD,1h,2026-01-01T00:00:00+00:00,100,101,99,100,10\n"
        "BTC-USD,1h,2026-01-01T01:00:00+00:00,101,102,100,101,10\n"
    )
    imported = client.post(
        "/api/v1/market/candles/import",
        files={"file": ("candles.csv", csv_data, "text/csv")},
    )
    filtered = client.get(
        "/api/v1/market/candles",
        params={"start": "2026-01-01T01:00:00+00:00"},
    )

    assert imported.status_code == 201
    assert imported.json()["imported"] == 2
    assert len(filtered.json()["candles"]) == 1
    assert filtered.json()["candles"][0]["open"] == "101"


def test_csv_rejects_duplicate_headers(client) -> None:
    csv_data = (
        "symbol,interval,open_time,open,open,high,low,close,volume\n"
        "BTC-USD,1h,2026-01-01T00:00:00+00:00,100,100,101,99,100,10\n"
    )

    response = client.post(
        "/api/v1/market/candles/import",
        files={"file": ("candles.csv", csv_data, "text/csv")},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "CSV headers do not match schema"


def test_candle_import_rejects_extreme_decimal_exponents(client, candle_rows) -> None:
    row = candle_rows(["100"])[0]
    row["open"] = "1e1000000000"
    row["high"] = "1e1000000000"
    row["low"] = "1e1000000000"
    row["close"] = "1e1000000000"

    response = client.post("/api/v1/market/candles/import", json={"candles": [row]})

    assert response.status_code == 422
    assert "bounded precision" in response.json()["detail"]
    assert client.get("/api/v1/market/candles").json() == {"candles": []}


def test_dataset_rejects_mixed_candle_intervals(client, candle_rows) -> None:
    hourly = candle_rows(["100"])
    daily = candle_rows(["100"])
    daily[0]["interval"] = "1d"
    client.post("/api/v1/market/candles/import", json={"candles": hourly})

    response = client.post("/api/v1/market/candles/import", json={"candles": daily})

    assert response.status_code == 422
    assert "match the interval" in response.json()["detail"]


def test_request_body_size_is_bounded(tmp_path) -> None:
    settings = Settings(
        database_path=tmp_path / "bounded.sqlite3",
        max_request_bytes=1024,
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/api/v1/market/candles/import",
            content=b"x" * 2048,
            headers={"content-type": "application/json"},
        )

    assert response.status_code == 413
    assert response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_total_market_dataset_limit_is_atomic(tmp_path, candle_rows) -> None:
    settings = Settings(
        database_path=tmp_path / "limited.sqlite3",
        max_dataset_candles=1,
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/api/v1/market/candles/import",
            json={"candles": candle_rows(["100", "101"])},
        )
        stored = client.get("/api/v1/market/candles").json()["candles"]

    assert response.status_code == 413
    assert stored == []
