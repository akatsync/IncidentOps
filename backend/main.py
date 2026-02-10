"""FastAPI app for AI Incident Autopilot (SRE Copilot)."""
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Support running as "python -m backend.main" or "uvicorn backend.main:app" from repo root
try:
    from backend.copilot import analyze_incident
    from backend.models import (
        CopilotAnalysis,
        Incident,
        IncidentInput,
        IncidentStatus,
    )
    from backend.alert_models import AMAlert, AMWebhookPayload, StoredAlert
    from backend.alert_store import list_all, list_firing
    from backend.alertmanager_client import fetch_firing_alerts, get_alertmanager_url
    from backend.orchestrator import process_alert, process_webhook_payload
except ImportError:
    from copilot import analyze_incident
    from models import (
        CopilotAnalysis,
        Incident,
        IncidentInput,
        IncidentStatus,
    )
    from alert_models import AMAlert, AMWebhookPayload, StoredAlert
    from alert_store import list_all, list_firing
    from alertmanager_client import fetch_firing_alerts, get_alertmanager_url
    from orchestrator import process_alert, process_webhook_payload

# In-memory store; replace with DB for production
incidents_store: dict[str, Incident] = {}

# Optional: background poller for Alertmanager
_scheduler = None


def _poll_alertmanager():
    url = get_alertmanager_url()
    if not url:
        return
    for am_alert in fetch_firing_alerts(url):
        process_alert(am_alert, "firing")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler
    if get_alertmanager_url():
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            _scheduler = BackgroundScheduler()
            _scheduler.add_job(_poll_alertmanager, "interval", minutes=1, id="alertmanager_poll")
            _scheduler.start()
        except Exception:
            pass
    yield
    if _scheduler:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:
            pass


app = FastAPI(
    title="AI Incident Autopilot",
    description="SRE Copilot for automated incident response and runbook suggestions",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Serve frontend (when running from repo root)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="frontend")

    @app.get("/")
    def index():
        return FileResponse(FRONTEND_DIR / "index.html")
else:
    @app.get("/")
    def index():
        return {"message": "API only. Mount frontend at / or use frontend/ separately."}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/incidents", response_model=Incident)
def create_incident(payload: IncidentInput) -> Incident:
    """Create a new incident (e.g. from manual form or webhook)."""
    incident_id = str(uuid.uuid4())[:8]
    now = datetime.utcnow()
    incident = Incident(
        id=incident_id,
        title=payload.title,
        description=payload.description,
        source=payload.source,
        service=payload.service,
        status=IncidentStatus.NEW,
        created_at=now,
        updated_at=now,
        raw_payload=payload.raw_payload,
    )
    incidents_store[incident_id] = incident
    return incident


@app.get("/api/incidents", response_model=list[Incident])
def list_incidents():
    """List all incidents (newest first)."""
    return sorted(incidents_store.values(), key=lambda x: x.updated_at, reverse=True)


@app.get("/api/incidents/{incident_id}", response_model=Incident)
def get_incident(incident_id: str) -> Incident:
    if incident_id not in incidents_store:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incidents_store[incident_id]


@app.post("/api/incidents/{incident_id}/analyze", response_model=CopilotAnalysis)
def analyze_incident_endpoint(incident_id: str) -> CopilotAnalysis:
    """Run AI copilot analysis for an incident."""
    if incident_id not in incidents_store:
        raise HTTPException(status_code=404, detail="Incident not found")
    incident = incidents_store[incident_id]
    input_payload = IncidentInput(
        title=incident.title,
        description=incident.description,
        source=incident.source,
        service=incident.service,
        raw_payload=incident.raw_payload,
    )
    analysis = analyze_incident(input_payload)
    # Optionally persist suggested severity on incident
    incident.severity = analysis.suggested_severity
    incident.status = IncidentStatus.TRIAGING
    incident.updated_at = datetime.utcnow()
    return analysis


@app.post("/api/analyze", response_model=CopilotAnalysis)
def analyze_raw(payload: IncidentInput) -> CopilotAnalysis:
    """Analyze an incident payload without creating/storing it (e.g. paste & analyze)."""
    return analyze_incident(payload)


# --- Alertmanager & autopilot ---

@app.post("/webhooks/alertmanager")
def webhook_alertmanager(payload: AMWebhookPayload):
    """
    Alertmanager webhook receiver. Configure Alertmanager to POST here.
    On firing: match runbook, run actions (scripts/HTTP/restart), send Slack.
    On resolved: send Slack.
    """
    if not payload.alerts:
        return {"status": "ok", "processed": 0}
    status = getattr(payload, "status", "firing") or "firing"
    results = process_webhook_payload(payload.alerts, status)
    return {"status": "ok", "processed": len(results), "fingerprints": [r.fingerprint for r in results]}


@app.get("/api/alerts", response_model=list[StoredAlert])
def list_alerts():
    """List all alerts the autopilot has seen (firing and resolved)."""
    return list_all()


@app.get("/api/alerts/firing", response_model=list[StoredAlert])
def list_alerts_firing():
    """List currently firing alerts."""
    return list_firing()


@app.post("/api/alerts/poll")
def trigger_poll():
    """Manually trigger a poll of Alertmanager (if ALERTMANAGER_URL is set)."""
    _poll_alertmanager()
    return {"status": "ok", "message": "Poll completed"}
