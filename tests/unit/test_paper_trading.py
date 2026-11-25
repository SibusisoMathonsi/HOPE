def test_buy_signal_fills_on_the_next_candle_with_fees(client, candle_rows) -> None:
    client.post(
        "/api/v1/market/candles/import",
        json={"candles": candle_rows(["5", "4", "3", "4", "5", "6"])},
    )
    client.post("/api/v1/paper/session/start")

    responses = [
        client.post(
            "/api/v1/paper/session/step",
            headers={"Idempotency-Key": f"step-{index}"},
        )
        for index in range(6)
    ]

    assert responses[4].json()["signal"] == "buy"
    assert responses[4].json()["fill"] is None
    assert responses[5].json()["fill"]["side"] == "buy"
    assert float(responses[5].json()["fill"]["fee"]) > 0
    assert float(client.get("/api/v1/paper/portfolio").json()["btc_position"]) > 0


def test_rejects_gapped_market_data_without_advancing_session(
    client, candle_rows
) -> None:
    rows = candle_rows(["100", "101", "102"])
    client.post(
        "/api/v1/market/candles/import",
        json={"candles": [rows[0], rows[2]]},
    )
    client.post("/api/v1/paper/session/start")
    client.post(
        "/api/v1/paper/session/step",
        headers={"Idempotency-Key": "first-candle"},
    )

    gap = client.post(
        "/api/v1/paper/session/step",
        headers={"Idempotency-Key": "gap-candle"},
    )

    assert gap.status_code == 409
    assert "missing 1h candle" in gap.json()["detail"]
    assert len(client.get("/api/v1/paper/decisions").json()["decisions"]) == 1


def test_risk_halt_blocks_resume_and_preserves_position(client, candle_rows) -> None:
    rows = candle_rows(["50", "40", "30", "40", "50", "60", "60", "60", "10"])
    client.post("/api/v1/market/candles/import", json={"candles": rows})
    client.post("/api/v1/paper/session/start")

    for index in range(8):
        client.post(
            "/api/v1/paper/session/step",
            headers={"Idempotency-Key": f"risk-step-{index}"},
        )
    fills_before = client.get("/api/v1/paper/fills").json()["fills"]
    halted = client.post(
        "/api/v1/paper/session/step",
        headers={"Idempotency-Key": "risk-step-8"},
    )
    fills_after = client.get("/api/v1/paper/fills").json()["fills"]
    session = client.get("/api/v1/paper/session").json()
    resume = client.post("/api/v1/paper/session/start")

    assert halted.json()["status"] == "halted"
    assert session["status"] == "halted"
    assert len(fills_after) == len(fills_before)
    assert resume.status_code == 409
    assert float(session["btc_position"]) > 0
    new_session = client.post("/api/v1/paper/session/new")
    history = client.get("/api/v1/paper/sessions").json()["sessions"]
    assert new_session.status_code == 200
    assert new_session.json()["status"] == "paused"
    assert any(
        item["id"] == session["id"] and item["status"] == "halted" for item in history
    )


def test_step_requires_an_idempotency_key(client) -> None:
    response = client.post("/api/v1/paper/session/step")

    assert response.status_code == 422
