from fastapi.testclient import TestClient

from app.main import app


def test_metrics_endpoint():
    """D61: every service serves Prometheus metrics at /metrics."""
    r = TestClient(app).get("/metrics")
    assert r.status_code == 200 and "dsd_llm_calls_total" in r.text
