"""Models for Alertmanager webhooks and internal alert state."""
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# --- Alertmanager webhook payload (incoming) ---

class AMAlert(BaseModel):
    """Single alert in Alertmanager webhook."""
    status: str  # "firing" | "resolved"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: Optional[str] = None
    endsAt: Optional[str] = None
    generatorURL: Optional[str] = None
    fingerprint: Optional[str] = None


class AMWebhookPayload(BaseModel):
    """Alertmanager webhook POST body."""
    version: Optional[str] = None
    groupKey: Optional[str] = None
    status: str  # "firing" | "resolved"
    receiver: Optional[str] = None
    groupLabels: dict[str, str] = Field(default_factory=dict)
    commonLabels: dict[str, str] = Field(default_factory=dict)
    commonAnnotations: dict[str, str] = Field(default_factory=dict)
    externalURL: Optional[str] = None
    alerts: list[AMAlert] = Field(default_factory=list)
    truncatedAlerts: Optional[int] = None


# --- Internal state ---

class AlertState(str, Enum):
    FIRING = "firing"
    RESOLVED = "resolved"


class ActionOutcome(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    SKIPPED = "skipped"


class StoredAlert(BaseModel):
    """Alert we're tracking (from Alertmanager)."""
    fingerprint: str
    alertname: str
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    status: AlertState = AlertState.FIRING
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    service: Optional[str] = None  # derived from labels (job, service, etc.)
    actions_run: list[dict[str, Any]] = Field(default_factory=list)
    slack_sent_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
