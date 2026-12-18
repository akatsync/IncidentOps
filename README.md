# IncidentOps

[![CI](https://github.com/akatsync/IncidentOps/actions/workflows/ci.yml/badge.svg)](https://github.com/akatsync/IncidentOps/actions/workflows/ci.yml)

IncidentOps sits between **Prometheus Alertmanager** and your on-call channel. It receives alerts, works out which service is affected, matches a YAML runbook, runs the runbook's checks and remediation scripts, and posts the results to **Slack** and/or **Discord**. It also has a small web UI where you can paste an incident and get an AI-assisted triage draft.

```mermaid
flowchart LR
    P[Prometheus] -->|alert rules| AM[Alertmanager]
    AM -->|webhook or 1-min poll| IO[IncidentOps<br/>FastAPI]
    IO --> M{Runbook match<br/>alertname / labels}
    M --> H[HTTP health check]
    M --> S[Diagnostic script]
    M --> R[Restart script]
    IO -->|firing / resolved / action results| N[Slack / Discord]
```

## Features

- **Alert intake**: Alertmanager webhook receiver, or optional polling of the Alertmanager API.
- **Service detection**: derives the impacted service from `job`, `service` or `instance` labels.
- **Runbooks as YAML**: match on `alertname` and/or labels, then run ordered actions: `http` checks, `script`, `restart`.
- **Runs once per firing**: actions are keyed on the alert fingerprint, so repeated webhooks don't re-run remediation.
- **Notifications**: firing, resolved and per-action results to Slack and/or Discord webhooks.
- **Manual copilot**: paste an incident in the UI and get a suggested severity, impact, runbooks and a status-page draft (needs `OPENAI_API_KEY`).
- **Full local test stack**: Prometheus + Alertmanager + a mock service you can break on purpose.

## Quick start

### Full stack with Docker (recommended)

```bash
docker compose -f docker-compose.test.yml up --build
```

| Service | URL |
|---|---|
| IncidentOps UI | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| Prometheus | http://localhost:9090 |
| Alertmanager | http://localhost:9093 |

See [Docker test environment](#docker-test-environment) for how to trigger a `ServiceDown` alert end to end.

### Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # optional: Slack/Discord/OpenAI/Alertmanager settings
export PYTHONPATH=$(pwd)
uvicorn backend.main:app --reload --port 8000
```

Send a sample alert:

```bash
python tests/send_test_webhook.py
curl -s localhost:8000/api/alerts
```

### Tests

```bash
pip install pytest
PYTHONPATH=$(pwd) pytest -q
```

### Configuration

All optional, set in `.env`:

| Variable | Purpose |
|---|---|
| `SLACK_WEBHOOK_URL` | Slack incoming webhook for notifications |
| `DISCORD_WEBHOOK_URL` | Discord channel webhook for notifications |
| `ALERTMANAGER_URL` | Enables polling Alertmanager every minute |
| `OPENAI_API_KEY` | Enables "Analyze with AI" in the UI |

---

## Alertmanager setup

Point Alertmanager at the autopilot so it receives alerts.

1. **Webhook (recommended)**  
   In `alertmanager.yml`:

   ```yaml
   receivers:
     - name: autopilot
       webhook_configs:
         - url: "http://YOUR_HOST:8000/webhooks/alertmanager"
           send_resolved: true
   ```

   Replace `YOUR_HOST` with the host Alertmanager can reach (e.g. in Docker: `http://autopilot:8000/webhooks/alertmanager`).

2. **Polling**  
   Set `ALERTMANAGER_URL=http://alertmanager:9093`. The app will poll every 1 minute for active alerts.

---

## Runbooks

Runbooks live in **`runbooks/`** as YAML. Each runbook has:

- **Match**: `match_alertname` and/or `match_labels` (all must match).
- **Actions**: list of steps: `script`, `http`, `restart`, or `slack`.

Example:

```yaml
runbooks:
  - name: ServiceDown
    match_alertname: ServiceDown
    actions:
      - name: health_check
        kind: http
        url: "http://my-svc:8080/health"
        expected_status: 200
      - name: restart
        kind: restart
        script: restart_my_service.sh
        timeout_seconds: 60
```

See **`runbooks/example.yaml`** and **`runbooks/docker-test.yaml`** for more.

---

## Scripts

Scripts go in **`scripts/`**. They receive env vars:

- `ALERT_FINGERPRINT`, `ALERT_NAME`, `ALERT_SERVICE`
- `ALERT_LABEL_<key>` for each label

Use them for diagnostics, restarts, or calling other tools. The autopilot runs them with a timeout; success = exit 0.

---

## Slack and Discord

- **Slack:** Set **`SLACK_WEBHOOK_URL`** (or **`SLACK_WEBHOOK`**) to your [Slack Incoming Webhook](https://api.slack.com/messaging/webhooks) URL.
- **Discord:** Set **`DISCORD_WEBHOOK_URL`** (or **`DISCORD_WEBHOOK`**) to your [Discord Channel Webhook](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks) URL.

You can set one or both. The app will send to every configured channel:

- One message when an alert **fires** (and optionally another after actions).
- One message when an alert **resolves**.

---

## Docker test environment

A full test stack runs Prometheus, Alertmanager, a **mock service**, and the autopilot so you can verify the pipeline.

1. **Start**  
   From the repo root:

   ```bash
   docker compose -f docker-compose.test.yml up --build
   ```

2. **What runs**  
   - **mock-service** (port 8080): `/health`, `/ready`, `/metrics` (`mock_up` 1 or 0).  
   - **Prometheus** (9090): scrapes mock-service; rule `ServiceDown` when `mock_up == 0`.  
   - **Alertmanager** (9093): sends webhooks to autopilot.  
   - **autopilot** (8000): receives webhooks, runs runbooks from `runbooks/` (e.g. `docker-test.yaml`).

3. **Trigger an alert**  
   Recreate the mock service in failure mode, so it returns 503 and sets `mock_up 0`:

   ```bash
   FAIL=1 docker compose -f docker-compose.test.yml up -d mock-service
   ```

   After the rule's `for` duration, Alertmanager fires `ServiceDown` and IncidentOps runs the matching runbook (HTTP check + script). Bring it back with `docker compose -f docker-compose.test.yml up -d mock-service` and you'll get the resolved notification.

4. **Check**  
   - Autopilot: http://localhost:8000  
   - Alerts seen: http://localhost:8000/api/alerts  
   - Prometheus: http://localhost:9090  

This confirms: alert → webhook → runbook match → actions (HTTP + script) and (if configured) Slack.

**Test webhook without Docker** (with autopilot running locally):

```bash
python tests/send_test_webhook.py
```

This sends a sample `ServiceDown` firing payload to `http://127.0.0.1:8000/webhooks/alertmanager`. Check `GET /api/alerts` to see the stored alert and any runbook actions run.

---

## How it works internally

See **[docs/INTERNALS.md](docs/INTERNALS.md)** for:

- Architecture and data flow  
- Alert store, runbook matching, action kinds  
- Executor and Slack behaviour  
- Config and security notes  

---

## API overview

| Method | Path | Description |
|--------|------|-------------|
| POST | `/webhooks/alertmanager` | Alertmanager webhook receiver |
| GET  | `/api/alerts` | List all stored alerts |
| GET  | `/api/alerts/firing` | List currently firing alerts |
| POST | `/api/alerts/poll` | Manually trigger Alertmanager poll (if `ALERTMANAGER_URL` set) |
| POST | `/api/analyze` | Analyze incident payload (manual copilot) |
| POST | `/api/incidents` | Create incident |
| GET  | `/api/incidents` | List incidents |
| POST | `/api/incidents/{id}/analyze` | Run AI analysis for incident |
| GET  | `/health` | Liveness |

---

## Extending

- **More actions** – Add new `kind`s in `runbook_config.py` and `executor.py`.
- **Persistence** – Replace the in-memory alert store in `alert_store.py` with a DB.
- **Other alert sources** – Add another webhook route, map payload to `AMAlert`, and call `process_webhook_payload` or `process_alert`.

## License

MIT. Use and modify as you like.
