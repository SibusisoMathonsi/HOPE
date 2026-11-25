def test_cannot_start_without_market_data(client) -> None:
    response = client.post("/api/v1/paper/session/start")

    assert response.status_code == 409
    assert client.get("/api/v1/paper/session").json()["status"] == "paused"


def test_auto_simulation_status_is_available(client) -> None:
    response = client.get("/api/v1/paper/auto/status")

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["state"] == "disabled"


def test_cannot_step_a_paused_session(client) -> None:
    response = client.post(
        "/api/v1/paper/session/step",
        headers={"Idempotency-Key": "paused-step"},
    )

    assert response.status_code == 409
    assert "paused" in response.json()["detail"]


def test_mutating_api_rejects_cross_origin_browser_requests(client) -> None:
    response = client.post(
        "/api/v1/paper/session/new",
        headers={"Origin": "https://attacker.example"},
    )

    assert response.status_code == 403
    assert client.get("/api/v1/paper/session").json()["id"] == 1


def test_mutating_api_accepts_same_origin_loopback_request(client) -> None:
    response = client.post(
        "/api/v1/paper/session/new",
        headers={"Origin": "http://127.0.0.1", "Host": "127.0.0.1"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == 2


def test_session_transitions_are_idempotent(client, candle_rows) -> None:
    client.post(
        "/api/v1/market/candles/import",
        json={"candles": candle_rows(["100", "101", "102"])},
    )

    first_start = client.post("/api/v1/paper/session/start")
    repeated_start = client.post("/api/v1/paper/session/start")
    running_new = client.post("/api/v1/paper/session/new")
    first_pause = client.post("/api/v1/paper/session/pause")
    repeated_pause = client.post("/api/v1/paper/session/pause")

    assert first_start.status_code == 200
    assert repeated_start.status_code == 200
    assert running_new.status_code == 409
    assert first_pause.status_code == 200
    assert repeated_pause.status_code == 200
    assert client.get("/api/v1/paper/session").json()["status"] == "paused"
    new_session = client.post("/api/v1/paper/session/new")
    assert new_session.status_code == 200
    assert new_session.json()["status"] == "paused"
    assert new_session.json()["id"] != first_start.json()["id"]


def test_step_processes_one_candle_and_retry_is_idempotent(client, candle_rows) -> None:
    client.post(
        "/api/v1/market/candles/import",
        json={"candles": candle_rows(["100", "101", "102"])},
    )
    client.post("/api/v1/paper/session/start")

    headers = {"Idempotency-Key": "paper-step-1"}
    first = client.post("/api/v1/paper/session/step", headers=headers)
    retry = client.post("/api/v1/paper/session/step", headers=headers)

    assert first.status_code == 200
    assert first.json()["processed"] is True
    assert retry.status_code == 200
    assert retry.json() == first.json()
    assert len(client.get("/api/v1/paper/decisions").json()["decisions"]) == 1
    next_step = client.post(
        "/api/v1/paper/session/step",
        headers={"Idempotency-Key": "paper-step-2"},
    )
    assert next_step.status_code == 200
    assert next_step.json()["open_time"] != first.json()["open_time"]
