"""Send a test Alertmanager webhook payload to the autopilot. Run with autopilot up."""
import json
import sys
import urllib.request

URL = "http://127.0.0.1:8000/webhooks/alertmanager"

# Minimal Alertmanager-style payload (firing)
payload = {
    "version": "4",
    "groupKey": "{}",
    "status": "firing",
    "alerts": [
        {
            "status": "firing",
            "labels": {"alertname": "ServiceDown", "job": "mock-service", "instance": "mock-service:8080"},
            "annotations": {"summary": "Mock service is down", "description": "Test alert"},
            "fingerprint": "test-fingerprint-123",
            "startsAt": "2024-01-01T00:00:00Z",
        }
    ],
}

if __name__ == "__main__":
    data = json.dumps(payload).encode()
    req = urllib.request.Request(URL, data=data, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            print(r.status, r.read().decode())
    except Exception as e:
        print("Error:", e, file=sys.stderr)
        sys.exit(1)
