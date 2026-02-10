"""Fetch firing alerts from Alertmanager API (for polling mode)."""
import os
from typing import Any

import httpx

try:
    from backend.alert_models import AMAlert
except ImportError:
    from alert_models import AMAlert


def get_alertmanager_url() -> str | None:
    return os.environ.get("ALERTMANAGER_URL") or os.environ.get("ALERTMANAGER_API")


def fetch_firing_alerts(base_url: str) -> list[AMAlert]:
    """
    GET /api/v2/alerts?active=true returns list of active alerts.
    Each item has: fingerprint, status, labels, annotations, startsAt, endsAt, ...
    """
    url = base_url.rstrip("/") + "/api/v2/alerts"
    params = {"active": "true"}
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(url, params=params)
            r.raise_for_status()
            data = r.json()
    except Exception:
        return []
    out: list[AMAlert] = []
    for item in data if isinstance(data, list) else []:
        if item.get("status", {}).get("state") == "active" or item.get("status") == "firing":
            labels = item.get("labels") or {}
            annotations = item.get("annotations") or {}
            out.append(AMAlert(
                status="firing",
                labels=labels,
                annotations=annotations,
                startsAt=item.get("startsAt"),
                endsAt=item.get("endsAt"),
                generatorURL=item.get("generatorURL"),
                fingerprint=item.get("fingerprint"),
            ))
    return out
