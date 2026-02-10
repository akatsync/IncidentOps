"""Pydantic models for incidents and copilot responses."""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Severity(str, Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class IncidentStatus(str, Enum):
    NEW = "new"
    TRIAGING = "triaging"
    INVESTIGATING = "investigating"
    MITIGATING = "mitigating"
    RESOLVED = "resolved"
    POST_MORTEM = "post_mortem"


class IncidentInput(BaseModel):
    """Raw incident or alert payload from user or webhook."""
    title: str = Field(..., description="Short incident/alert title")
    description: Optional[str] = Field(None, description="Full description or alert body")
    source: Optional[str] = Field(None, description="e.g. PagerDuty, Datadog, manual")
    service: Optional[str] = Field(None, description="Affected service or component")
    raw_payload: Optional[dict] = Field(None, description="Original webhook/alert JSON")


class Incident(BaseModel):
    """Stored incident with copilot metadata."""
    id: str
    title: str
    description: Optional[str] = None
    source: Optional[str] = None
    service: Optional[str] = None
    severity: Optional[Severity] = None
    status: IncidentStatus = IncidentStatus.NEW
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    raw_payload: Optional[dict] = None


class RunbookSuggestion(BaseModel):
    """A suggested runbook step or playbook."""
    name: str
    description: str
    order: int = 0
    commands_or_steps: list[str] = Field(default_factory=list)


class CopilotAnalysis(BaseModel):
    """AI copilot analysis result for an incident."""
    suggested_severity: Severity
    summary: str
    impact_assessment: str
    likely_areas: list[str] = Field(default_factory=list)
    runbook_suggestions: list[RunbookSuggestion] = Field(default_factory=list)
    immediate_actions: list[str] = Field(default_factory=list)
    status_update_draft: str = ""
    confidence_note: Optional[str] = None
