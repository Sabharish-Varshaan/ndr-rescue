"""GET /health returns 200 when the database works and 503 when it does not."""

from fastapi.testclient import TestClient

from app.main import app
from app.settings import Settings


def make_settings(db_url):
    return Settings(database_url=db_url, tms_base_url="https://tms.test", tms_api_key="",
                    phone_hash_salt="salt", poll_enabled=False, poll_interval_seconds=300,
                    poll_page_delay_seconds=4, poll_per_page=100)


def test_health_ok(db_url):
    app.state.settings = make_settings(db_url)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_db_down(db_url):
    app.state.settings = make_settings(db_url)
    with TestClient(app) as client:
        def broken_session():
            raise RuntimeError("db down")
        app.state.session_factory = broken_session
        response = client.get("/health")
    assert response.status_code == 503
