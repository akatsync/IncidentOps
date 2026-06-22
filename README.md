# IncidentOps

> [!WARNING]
> This project is currently under development.


A **middleware** that turns **Prometheus/Alertmanager** alerts into automatic actions and Slack notifications: receive alerts, find the impacted service, match a runbook, run scripts or HTTP checks (e.g. health, restart), and notify Slack. It also includes a **manual copilot** (paste an incident, get AI triage and runbook suggestions).

## What it does

### Autopilot (Alertmanager → actions → Slack)

- **Auto-fetch alerts** – Receives webhooks from Alertmanager, or optionally polls the Alertmanager API.
- **Find impacted service** – Derives service from alert labels (`job`, `service`, `instance`).
- **Runbook-based actions** – Matches alerts to runbooks (YAML) and runs in order:
  - **HTTP check** – GET a health/ready URL; fail if status ≠ expected.
  - **Script** – Run a script from `scripts/` (env: `ALERT_*`, `ALERT_LABEL_*`).
  - **Restart** – Run a “restart” script (e.g. restart a service).
- **Slack & Discord** – Sends firing and resolved notifications to Slack and/or Discord webhooks; optionally per-action results.
- **Run once per firing** – Actions run only the first time an alert fires (by fingerprint); repeated webhooks do not re-run.

### Manual copilot (UI)

- Paste an incident → AI suggests severity, impact, runbooks, immediate actions, status draft.
- List incidents and re-run analysis.

---

## Quick start (local)

```bash
cd c:\Users\Neeraj\Documents\new_start
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
set PYTHONPATH=%CD%      # Windows; or export PYTHONPATH=$(pwd) on Linux/Mac
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

- **UI**: http://127.0.0.1:8000  
- **API docs**: http://127.0.0.1:8000/docs  

Optional: copy `.env.example` to `.env` and set:

- `OPENAI_API_KEY` – for manual “Analyze with AI” in the UI.
- `SLACK_WEBHOOK_URL` – for Slack notifications; `DISCORD_WEBHOOK_URL` – for Discord (one or both).
- `ALERTMANAGER_URL` – for polling Alertmanager (e.g. `http://localhost:9093`).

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
   Restart mock-service with `FAIL=1` so it returns 503 and sets `mock_up 0`:

   ```bash
   docker compose -f docker-compose.test.yml up -d --force-recreate mock-service
   docker exec -e FAIL=1 <mock-service-container> ...  # or add a second service with FAIL=1 in compose
   ```

   Or add to `docker-compose.test.yml` a second service that runs the same image with `FAIL=1`. After the rule’s `for` duration, Alertmanager will fire and the autopilot will run the runbook (HTTP check + script).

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

Use and modify as you like.
