"""
Orchestrator: process incoming Alertmanager alerts → match runbooks → run actions → Slack/Discord.
"""
import os
from pathlib import Path
from typing import Optional

try:
    from backend.alert_models import AMAlert, ActionOutcome, StoredAlert
    from backend.alert_store import (
        get,
        list_firing,
        mark_slack_sent,
        record_action,
        upsert_from_am_alert,
    )
    from backend.executor import run_action
    from backend.runbook_config import load_runbooks, match_runbook
    from backend.slack_notifier import notify_alert as slack_notify_alert, notify_action_result as slack_notify_action
    from backend.discord_notifier import notify_alert as discord_notify_alert, notify_action_result as discord_notify_action
except ImportError:
    from alert_models import AMAlert, ActionOutcome, StoredAlert
    from alert_store import (
        get,
        list_firing,
        mark_slack_sent,
        record_action,
        upsert_from_am_alert,
    )
    from executor import run_action
    from runbook_config import load_runbooks, match_runbook
    from slack_notifier import notify_alert as slack_notify_alert, notify_action_result as slack_notify_action
    from discord_notifier import notify_alert as discord_notify_alert, notify_action_result as discord_notify_action


def _has_any_webhook() -> bool:
    return bool(
        os.environ.get("SLACK_WEBHOOK_URL") or os.environ.get("SLACK_WEBHOOK")
        or os.environ.get("DISCORD_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK")
    )


def _notify_alert(alert: StoredAlert, resolved: bool = False) -> None:
    if os.environ.get("SLACK_WEBHOOK_URL") or os.environ.get("SLACK_WEBHOOK"):
        slack_notify_alert(alert, resolved=resolved)
    if os.environ.get("DISCORD_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK"):
        discord_notify_alert(alert, resolved=resolved)


def _notify_action_result(alert: StoredAlert, action_name: str, outcome: str, detail: str) -> None:
    if os.environ.get("SLACK_WEBHOOK_URL") or os.environ.get("SLACK_WEBHOOK"):
        slack_notify_action(alert, action_name, outcome, detail)
    if os.environ.get("DISCORD_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK"):
        discord_notify_action(alert, action_name, outcome, detail)


def get_runbooks_path() -> Path:
    root = Path(__file__).resolve().parent.parent
    return root / "runbooks"


def get_runbooks():
    return load_runbooks(get_runbooks_path())


def process_alert(am_alert: AMAlert, status: str) -> StoredAlert:
    """
    Process one alert from Alertmanager (firing or resolved).
    - Upsert into store
    - If firing: match runbook, run actions, send Slack/Discord
    - If resolved: send Slack/Discord (resolved)
    """
    stored = upsert_from_am_alert(am_alert, status)

    if status == "resolved":
        _notify_alert(stored, resolved=True)
        return stored

    # Firing: run runbook actions only once per fingerprint (avoid re-run on repeat webhooks)
    runbooks = get_runbooks()
    runbook = match_runbook(am_alert, runbooks)

    # Notify Slack/Discord about firing (once)
    if not stored.slack_sent_at and _has_any_webhook():
        _notify_alert(stored, resolved=False)
        mark_slack_sent(stored.fingerprint)

    if not runbook:
        return stored

    # Run actions only if we haven't already (first time this alert fired)
    if stored.actions_run:
        return get(stored.fingerprint) or stored

    for i, action_config in enumerate(runbook.actions):
        action_name = action_config.get("name") or runbook.name + f"_step_{i}"
        outcome, detail = run_action(action_config, stored)
        record_action(stored.fingerprint, action_name, outcome.value, detail)
        if _has_any_webhook():
            _notify_action_result(stored, action_name, outcome.value, detail)

    # Re-notify with action results
    if runbook.actions and _has_any_webhook():
        _notify_alert(get(stored.fingerprint) or stored, resolved=False)

    return get(stored.fingerprint) or stored


def process_webhook_payload(alerts: list[AMAlert], status: str) -> list[StoredAlert]:
    """Process all alerts from a webhook payload."""
    return [process_alert(a, status) for a in alerts]
