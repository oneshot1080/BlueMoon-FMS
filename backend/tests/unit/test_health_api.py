from fastapi.testclient import TestClient

from app.main import app


def test_health_and_metrics_endpoints() -> None:
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert "X-Request-ID" in resp.headers

    m = client.get("/metrics")
    assert m.status_code == 200
    assert "bluemoon_http_requests_total" in m.text
