"""Runbook configuration: YAML loader and matching by alert labels."""
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

try:
    from backend.alert_models import AMAlert
except ImportError:
    from alert_models import AMAlert


# --- Runbook action kinds ---

class ScriptAction(BaseModel):
    kind: str = "script"
    path: str = Field(..., description="Path to script (relative to scripts_dir or absolute)")
    args: list[str] = Field(default_factory=list)
    timeout_seconds: int = 60


class HttpCheckAction(BaseModel):
    kind: str = "http"
    url: str = Field(..., description="URL to GET (e.g. health endpoint)")
    expected_status: int = 200
    timeout_seconds: int = 10


class RestartAction(BaseModel):
    kind: str = "restart"
    script: str = Field(..., description="Script path to run (e.g. restart service)")
    timeout_seconds: int = 120


class SlackAction(BaseModel):
    kind: str = "slack"
    message_template: Optional[str] = None  # default: use built-in


# Union of action configs (in YAML we use kind to discriminate)
RunbookAction = ScriptAction | HttpCheckAction | RestartAction | SlackAction


class RunbookRule(BaseModel):
    """One runbook: when to match and what to do."""
    name: str
    description: Optional[str] = None
    # Match alert by these label key/values (all must match)
    match_labels: dict[str, str] = Field(default_factory=dict)
    # Or match by alertname
    match_alertname: Optional[str] = None
    # Ordered list of actions
    actions: list[dict[str, Any]] = Field(default_factory=list)


class RunbookConfig(BaseModel):
    """Root runbook config (single file or merged)."""
    runbooks: list[RunbookRule] = Field(default_factory=list)


def load_runbooks(config_path: Path) -> list[RunbookRule]:
    """Load runbooks from a YAML file or directory of YAML files."""
    if not config_path.exists():
        return []
    rules: list[RunbookRule] = []
    if config_path.is_dir():
        for f in sorted(config_path.glob("*.yaml")) + sorted(config_path.glob("*.yml")):
            rules.extend(_load_one(f))
    else:
        rules = _load_one(config_path)
    return rules


def _load_one(path: Path) -> list[RunbookRule]:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not data:
        return []
    if "runbooks" in data:
        return [RunbookRule(**r) for r in data["runbooks"]]
    if isinstance(data, list):
        return [RunbookRule(**r) for r in data]
    return [RunbookRule(**data)]


def match_runbook(alert: AMAlert, runbooks: list[RunbookRule]) -> Optional[RunbookRule]:
    """Find first runbook that matches this alert's labels."""
    labels = alert.labels or {}
    for rb in runbooks:
        if rb.match_alertname and labels.get("alertname") != rb.match_alertname:
            continue
        if rb.match_labels:
            if not all(labels.get(k) == v for k, v in rb.match_labels.items()):
                continue
        return rb
    return None


def get_impacted_service(alert: AMAlert) -> Optional[str]:
    """Derive impacted service from alert labels (job, service, instance)."""
    labels = alert.labels or {}
    return (
        labels.get("service")
        or labels.get("job")
        or labels.get("instance")
        or labels.get("alertname")
    )
