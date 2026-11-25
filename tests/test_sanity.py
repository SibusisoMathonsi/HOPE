from fastapi.testclient import TestClient

from btc_trader.app import create_app
from btc_trader.config import Settings


def test_health_endpoint_reports_readiness(tmp_path) -> None:
    settings = Settings(database_path=tmp_path / "sanity.sqlite3")
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
