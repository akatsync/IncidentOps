"""Smoke tests for the IncidentOps API. Run with: pytest -q"""
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def _payload(status: str, fingerprint: str) -> dict:
    return {
        "version": "4",
        "groupKey": "{}",
        "status": status,
        "alerts": [
            {
                "status": status,
                "labels": {"alertname": "UnmatchedTestAlert", "job": "ci", "instance": "ci:0"},
                "annotations": {"summary": "CI test alert"},
                "fingerprint": fingerprint,
                "startsAt": "2026-01-01T00:00:00Z",
            }
        ],
    }


def test_health():
    r = client.get("/health")
    assert r.status_code == 200


def test_webhook_firing_then_resolved():
    r = client.post("/webhooks/alertmanager", json=_payload("firing", "ci-fp-1"))
    assert r.status_code == 200
    firing = client.get("/api/alerts/firing").json()
    assert any(a.get("fingerprint") == "ci-fp-1" for a in firing)

    r = client.post("/webhooks/alertmanager", json=_payload("resolved", "ci-fp-1"))
    assert r.status_code == 200
    firing = client.get("/api/alerts/firing").json()
    assert not any(a.get("fingerprint") == "ci-fp-1" for a in firing)
