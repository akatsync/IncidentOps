"""AI-powered incident analysis and runbook suggestions."""
import json
import os
from typing import Optional

from openai import OpenAI
from pydantic import BaseModel

try:
    from backend.models import CopilotAnalysis, IncidentInput, RunbookSuggestion, Severity
except ImportError:
    from models import CopilotAnalysis, IncidentInput, RunbookSuggestion, Severity

# Optional: load from env
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")


def _build_prompt(incident: IncidentInput) -> str:
    title = incident.title
    desc = incident.description or "(no description)"
    service = incident.service or "unknown"
    source = incident.source or "manual"
    return f"""You are an SRE incident response copilot. Analyze this incident and respond with a JSON object only (no markdown, no code block wrapper).

Incident:
- Title: {title}
- Description: {desc}
- Service/Component: {service}
- Source: {source}

Respond with exactly this JSON structure (no other text):
{{
  "suggested_severity": "P1" | "P2" | "P3" | "P4",
  "summary": "1-2 sentence summary of what appears to be happening",
  "impact_assessment": "Who/what is affected and how",
  "likely_areas": ["area1", "area2"],
  "runbook_suggestions": [
    {{ "name": "Runbook name", "description": "Why this helps", "order": 1, "commands_or_steps": ["step1", "step2"] }}
  ],
  "immediate_actions": ["action1", "action2"],
  "status_update_draft": "One sentence status for stakeholders",
  "confidence_note": "Optional note on confidence or caveats"
}}

Use P1 for user-facing outages, P2 for degraded service, P3 for internal issues, P4 for low impact. Be concise."""


def analyze_incident(incident: IncidentInput) -> CopilotAnalysis:
    """Run AI analysis on an incident and return structured CopilotAnalysis."""
    if not OPENAI_API_KEY:
        return _fallback_analysis(incident)

    client = OpenAI(api_key=OPENAI_API_KEY)
    prompt = _build_prompt(incident)
    try:
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
        )
        text = resp.choices[0].message.content.strip()
        # Strip markdown code block if present
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        data = json.loads(text)
        return _parse_analysis(data)
    except Exception as e:
        return _fallback_analysis(incident, str(e))


def _parse_analysis(data: dict) -> CopilotAnalysis:
    runbooks = [
        RunbookSuggestion(
            name=r.get("name", ""),
            description=r.get("description", ""),
            order=r.get("order", 0),
            commands_or_steps=r.get("commands_or_steps", []),
        )
        for r in data.get("runbook_suggestions", [])
    ]
    return CopilotAnalysis(
        suggested_severity=Severity(data.get("suggested_severity", "P3")),
        summary=data.get("summary", ""),
        impact_assessment=data.get("impact_assessment", ""),
        likely_areas=data.get("likely_areas", []),
        runbook_suggestions=runbooks,
        immediate_actions=data.get("immediate_actions", []),
        status_update_draft=data.get("status_update_draft", ""),
        confidence_note=data.get("confidence_note"),
    )


def _fallback_analysis(incident: IncidentInput, error: Optional[str] = None) -> CopilotAnalysis:
    """When OpenAI is unavailable or errors, return a safe default."""
    note = f" (API unavailable: {error})" if error else " (Set OPENAI_API_KEY for AI analysis)"
    return CopilotAnalysis(
        suggested_severity=Severity.P3,
        summary=incident.title + ". " + (incident.description or "")[:200],
        impact_assessment="Impact unknown until triaged.",
        likely_areas=[incident.service or "general"],
        runbook_suggestions=[
            RunbookSuggestion(
                name="Generic triage",
                description="Check logs and metrics for the affected service.",
                order=1,
                commands_or_steps=["Check service health", "Review recent deploys", "Inspect error rates"],
            )
        ],
        immediate_actions=[
            "Confirm scope and severity",
            "Notify on-call if needed",
            "Check status page and dependencies",
        ],
        status_update_draft=f"Investigating: {incident.title}",
        confidence_note="Default response; no AI analysis." + note,
    )
