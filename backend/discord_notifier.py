"""Discord notifications for alerts and actions (webhook)."""
import os
from typing import Any, Optional

import httpx

try:
    from backend.alert_models import StoredAlert
except ImportError:
    from alert_models import StoredAlert


def get_discord_webhook_url() -> Optional[str]:
    return os.environ.get("DISCORD_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK")


def send_discord_message(
    content: str,
    embeds: Optional[list[dict[str, Any]]] = None,
    webhook_url: Optional[str] = None,
) -> bool:
    """
    Post message to Discord webhook. content is plain text (max 2000 chars).
    Optional embeds for rich layout.
    """
    url = webhook_url or get_discord_webhook_url()
    if not url:
        return False
    if len(content) > 2000:
        content = content[:1997] + "..."
    payload: dict[str, Any] = {"content": content}
    if embeds:
        payload["embeds"] = embeds
    try:
        r = httpx.post(url, json=payload, timeout=10.0)
        return r.status_code in (200, 204)
    except Exception:
        return False


def format_alert_message(alert: StoredAlert, resolved: bool = False) -> str:
    """Plain-text message for Discord (same structure as Slack, Discord-friendly markdown)."""
    status = "RESOLVED" if resolved else "FIRING"
    service = alert.service or "unknown"
    lines = [
        f"**Incident Autopilot** — Alert **{status}**",
        f"**Alert:** {alert.alertname}",
        f"**Service:** {service}",
        f"**Fingerprint:** `{alert.fingerprint}`",
    ]
    if alert.annotations:
        for k, v in alert.annotations.items():
            lines.append(f"**{k}:** {v}")
    if alert.actions_run:
        lines.append("\n**Actions run:**")
        for a in alert.actions_run:
            outcome = a.get("outcome", "?")
            detail = (a.get("detail", "") or "")[:200]
            lines.append(f"  • {outcome}: {detail}")
    return "\n".join(lines)


def notify_alert(alert: StoredAlert, resolved: bool = False) -> bool:
    """Send Discord notification for this alert (firing or resolved)."""
    text = format_alert_message(alert, resolved=resolved)
    return send_discord_message(text)


def notify_action_result(alert: StoredAlert, action_name: str, outcome: str, detail: str) -> bool:
    """Send a short Discord message about an action result."""
    text = (
        f"**Autopilot action:** `{action_name}` for alert `{alert.alertname}` — **{outcome}**\n"
        f"Detail: {(detail or '')[:300]}"
    )
    return send_discord_message(text)
