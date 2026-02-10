"""Slack notifications for alerts and actions."""
import os
from datetime import datetime
from typing import Any, Optional

import httpx

try:
    from backend.alert_models import StoredAlert
except ImportError:
    from alert_models import StoredAlert


def get_slack_webhook_url() -> Optional[str]:
    return os.environ.get("SLACK_WEBHOOK_URL") or os.environ.get("SLACK_WEBHOOK")


def send_slack_message(
    text: str,
    blocks: Optional[list[dict[str, Any]]] = None,
    webhook_url: Optional[str] = None,
) -> bool:
    """Post message to Slack. Returns True if sent successfully."""
    url = webhook_url or get_slack_webhook_url()
    if not url:
        return False
    payload: dict[str, Any] = {"text": text}
    if blocks:
        payload["blocks"] = blocks
    try:
        r = httpx.post(url, json=payload, timeout=10.0)
        return r.status_code == 200
    except Exception:
        return False


def format_alert_message(alert: StoredAlert, resolved: bool = False) -> str:
    status = "RESOLVED" if resolved else "FIRING"
    service = alert.service or "unknown"
    lines = [
        f":warning: *Incident Autopilot* — Alert *{status}*",
        f"*Alert:* {alert.alertname}",
        f"*Service:* {service}",
        f"*Fingerprint:* `{alert.fingerprint}`",
    ]
    if alert.annotations:
        for k, v in alert.annotations.items():
            lines.append(f"*{k}:* {v}")
    if alert.actions_run:
        lines.append("\n*Actions run:*")
        for a in alert.actions_run:
            outcome = a.get("outcome", "?")
            detail = a.get("detail", "")[:200]
            lines.append(f"  • {outcome}: {detail}")
    return "\n".join(lines)


def notify_alert(alert: StoredAlert, resolved: bool = False) -> bool:
    """Send Slack notification for this alert (firing or resolved)."""
    text = format_alert_message(alert, resolved=resolved)
    return send_slack_message(text)


def notify_action_result(alert: StoredAlert, action_name: str, outcome: str, detail: str) -> bool:
    """Send a short Slack message about an action result."""
    text = (
        f"*Autopilot action:* `{action_name}` for alert `{alert.alertname}` — *{outcome}*\n"
        f"Detail: {detail[:300]}"
    )
    return send_slack_message(text)
