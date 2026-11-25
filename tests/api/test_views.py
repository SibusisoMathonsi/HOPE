def test_dashboard_renders_accessible_paper_controls(client) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "BTC Paper-Trading Research Platform" in response.text
    assert 'id="mt5-sync-state"' in response.text
    assert 'id="mt5-sync-message"' in response.text
    assert 'id="mt5-account-balance"' in response.text
    assert 'id="mt5-account-equity"' in response.text
    assert 'id="mt5-account-free-margin"' in response.text
    assert 'id="mt5-positions-table"' in response.text
    assert 'class="metric-grid"' not in response.text
    assert 'aria-label="Paper portfolio summary"' not in response.text
    assert "Waiting for automatic MT5 candle sync." in response.text
    assert "import a CSV to view price history" not in response.text
    assert 'id="market-data-form"' not in response.text
    assert 'type="file"' not in response.text
    assert 'id="start-session"' in response.text
    assert 'id="step-session"' in response.text
    assert 'aria-live="polite"' in response.text
    assert 'aria-label="Dashboard sections"' in response.text
    assert 'href="#market-data"' in response.text
    assert 'href="#activity"' in response.text
    assert "/static/app.js" in response.text
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_dashboard_assets_are_served(client) -> None:
    stylesheet = client.get("/static/app.css")
    script = client.get("/static/app.js")

    assert stylesheet.status_code == 200
    assert "text/css" in stylesheet.headers["content-type"]
    assert script.status_code == 200
    assert script.headers["content-type"].startswith(
        ("application/javascript", "text/javascript")
    )
