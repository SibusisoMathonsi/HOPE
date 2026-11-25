def test_csv_to_paper_fill_and_next_session(client, candle_rows) -> None:
    rows = candle_rows(["5", "4", "3", "4", "5", "6"])
    csv_content = "symbol,interval,open_time,open,high,low,close,volume\n" + "\n".join(
        ",".join(row.values()) for row in rows
    )

    imported = client.post(
        "/api/v1/market/candles/import",
        files={"file": ("candles.csv", csv_content, "text/csv")},
    )
    started = client.post("/api/v1/paper/session/start")
    steps = [
        client.post(
            "/api/v1/paper/session/step",
            headers={"Idempotency-Key": f"journey-{index}"},
        )
        for index in range(len(rows))
    ]
    performance = client.get("/api/v1/paper/performance").json()
    paused = client.post("/api/v1/paper/session/pause")
    replacement = client.post("/api/v1/paper/session/new")
    history = client.get("/api/v1/paper/sessions").json()["sessions"]

    assert imported.status_code == 201
    assert imported.json() == {"imported": 6, "duplicates": 0}
    assert started.status_code == 200
    assert all(step.status_code == 200 for step in steps)
    assert steps[4].json()["signal"] == "buy"
    assert steps[4].json()["fill"] is None
    assert steps[5].json()["fill"]["side"] == "buy"
    assert paused.json()["status"] == "paused"
    assert replacement.json()["id"] != started.json()["id"]
    assert any(
        item["id"] == started.json()["id"] and item["status"] == "paused"
        for item in history
    )
    assert performance["backtest_observations"] == 6
    assert performance["paper_final_equity"] == steps[5].json()["equity"]
