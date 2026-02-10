"""In-memory store for alert state (firing/resolved, actions run)."""
from datetime import datetime
from typing import Optional

try:
    from backend.alert_models import AMAlert, AlertState, StoredAlert
except ImportError:
    from alert_models import AMAlert, AlertState, StoredAlert


_store: dict[str, StoredAlert] = {}


def fingerprint_from_alert(alert: AMAlert) -> str:
    """Unique id for this alert (Alertmanager fingerprint or fallback)."""
    if alert.fingerprint:
        return alert.fingerprint
    labels = alert.labels or {}
    parts = [labels.get("alertname", ""), labels.get("instance", ""), labels.get("job", "")]
    return "_".join(parts) or "unknown"


def get_impacted_service(alert: AMAlert) -> Optional[str]:
    labels = alert.labels or {}
    return labels.get("service") or labels.get("job") or labels.get("instance")


def upsert_from_am_alert(alert: AMAlert, status: str) -> StoredAlert:
    """Create or update stored alert from Alertmanager alert. status is 'firing' or 'resolved'."""
    fp = fingerprint_from_alert(alert)
    now = datetime.utcnow()
    alert_state = AlertState.RESOLVED if status == "resolved" else AlertState.FIRING
    if fp in _store:
        existing = _store[fp]
        existing.status = alert_state
        existing.updated_at = now
        existing.annotations = alert.annotations or {}
        existing.labels = alert.labels or {}
        return existing
    stored = StoredAlert(
        fingerprint=fp,
        alertname=(alert.labels or {}).get("alertname", "Unknown"),
        labels=alert.labels or {},
        annotations=alert.annotations or {},
        status=alert_state,
        service=get_impacted_service(alert),
    )
    _store[fp] = stored
    return stored


def get(fingerprint: str) -> Optional[StoredAlert]:
    return _store.get(fingerprint)


def list_firing() -> list[StoredAlert]:
    return [a for a in _store.values() if a.status == AlertState.FIRING]


def list_all() -> list[StoredAlert]:
    return list(_store.values())


def record_action(fingerprint: str, action_name: str, outcome: str, detail: str) -> None:
    a = _store.get(fingerprint)
    if not a:
        return
    a.actions_run.append({
        "action": action_name,
        "outcome": outcome,
        "detail": detail,
        "at": datetime.utcnow().isoformat(),
    })
    a.updated_at = datetime.utcnow()


def mark_slack_sent(fingerprint: str) -> None:
    a = _store.get(fingerprint)
    if a:
        a.slack_sent_at = datetime.utcnow()
