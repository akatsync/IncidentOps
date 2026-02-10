# How the system works internally

This document describes the internal design of the **AI Incident Autopilot** (SRE Copilot): data flow, components, and configuration.

## Overview

The autopilot sits between **Alertmanager** (or any alert source) and your **runbooks/scripts**. It:

1. **Receives alerts** via Alertmanager webhook or by polling the Alertmanager API.
2. **Identifies the impacted service** from alert labels (e.g. `job`, `service`, `instance`).
3. **Matches a runbook** for that alert (by `alertname` or label key/values).
4. **Runs actions** in order: HTTP health checks, scripts, restart commands.
5. **Sends Slack and/or Discord notifications** for firing, resolved, and optional per-action results.

So it acts as a **middleware** that turns alerts into automatic actions and notifications.

---

## Architecture

```
┌─────────────────┐     webhook POST      ┌──────────────────┐
│  Alertmanager   │ ───────────────────►  │  Autopilot       │
│  (Prometheus)   │                       │  (FastAPI app)   │
└─────────────────┘                       │                  │
        │                                 │  • alert_store   │
        │ (optional poll)                 │  • runbook match │
        └────────────────────────────────│  • executor     │
                                         │  • Slack/Discord│
                                         └────────┬───────┘
                                                  │
                    ┌─────────────────────────────┼─────────────────────────────┐
                    ▼                             ▼                             ▼
            ┌───────────────┐             ┌───────────────┐             ┌───────────────┐
            │  Run scripts  │             │  HTTP checks  │             │  Slack /      │
            │  (scripts/)   │             │  (health URL) │             │  Discord      │
            └───────────────┘             └───────────────┘             └───────────────┘
```

- **Alertmanager** sends a POST to `/webhooks/alertmanager` with a JSON body (version, status, alerts[]).
- **Autopilot** normalises each alert, stores it, matches a runbook, runs actions once per fingerprint, and notifies Slack and/or Discord (when configured).

---

## Components

### 1. Alert ingestion

- **Webhook**  
  `POST /webhooks/alertmanager`  
  Body: Alertmanager webhook format (`status`, `alerts[]` with `labels`, `annotations`, `fingerprint`, `startsAt`, `endsAt`).  
  For each alert we call `process_alert(am_alert, status)`.

- **Polling** (optional)  
  If `ALERTMANAGER_URL` is set, a background job (APScheduler) every 1 minute calls Alertmanager `GET /api/v2/alerts?active=true`, then processes each returned alert as firing.

### 2. Alert store (`alert_store.py`)

- In-memory dict keyed by **fingerprint** (from Alertmanager or derived from labels).
- Each stored alert has: fingerprint, alertname, labels, annotations, status (firing/resolved), service (from labels), `actions_run[]`, `slack_sent_at`, timestamps.
- **Firing**: we run runbook actions only if `actions_run` is empty (first time we see this fingerprint in this firing).
- **Resolved**: we only send Slack (no actions).

### 3. Runbook config (`runbook_config.py`)

- **Location**: `runbooks/` directory; all `*.yaml` / `*.yml` files are loaded and merged.
- **Format**: list of runbooks. Each runbook has:
  - `name`, optional `description`
  - `match_alertname` and/or `match_labels` (all must match)
  - `actions`: list of action dicts (see below)
- **Matching**: first runbook that matches the alert’s labels is used.

### 4. Action kinds (executor)

Each action is a dict with a `kind` and kind-specific fields:

| kind      | Purpose           | Typical fields                                      |
|----------|--------------------|-----------------------------------------------------|
| `script` | Run a script       | `path`, `args`, `timeout_seconds`                   |
| `http`   | GET health URL     | `url`, `expected_status`, `timeout_seconds`         |
| `restart`| Run restart script | `script`, `timeout_seconds`                         |
| `slack`  | Notify Slack       | optional `message_template` (otherwise built-in)   |

- **Script path**: relative to `scripts/` or absolute. Scripts receive env: `ALERT_FINGERPRINT`, `ALERT_NAME`, `ALERT_SERVICE`, `ALERT_LABEL_<key>`.
- **HTTP**: simple GET; success = status equals `expected_status`.
- **Restart**: same as script execution; use it for “restart service” scripts.
- **Slack**: firing/resolved messages are sent by the orchestrator; this action can be used for extra custom messages.

### 5. Executor (`executor.py`)

- **Scripts directory**: `scripts/` at repo root.
- Runs scripts with `subprocess`, with timeout and env vars set.
- Returns `(ActionOutcome.SUCCESS | FAILURE | SKIPPED, detail_string)`.
- **HTTP**: uses `httpx` GET; compares status code.
- Outcomes are appended to the stored alert’s `actions_run` and (if Slack is configured) a short message can be sent per action.

### 6. Slack (`slack_notifier.py`) and Discord (`discord_notifier.py`)

- **Slack:** Uses **Slack Incoming Webhook** URL from `SLACK_WEBHOOK_URL` or `SLACK_WEBHOOK`.
- **Discord:** Uses **Discord Channel Webhook** URL from `DISCORD_WEBHOOK_URL` or `DISCORD_WEBHOOK`.

You can set one or both. For each configured channel, the app sends:

- One message when an alert **fires** (and optionally another after actions with results).
- One message when an alert **resolves**.
- Optionally one short message per action result.

### 7. Orchestrator (`orchestrator.py`)

- **process_alert(am_alert, status)**  
  - Upserts the alert into the store (firing/resolved).  
  - If **resolved**: send Slack, return.  
  - If **firing**: send Slack once, then if a runbook matches and `actions_run` is empty, run each action in order, record results, then (if Slack configured) send the updated alert with action results.

- **process_webhook_payload(alerts, status)**  
  Just calls `process_alert` for each alert in the webhook.

---

## Configuration (environment)

| Variable              | Purpose |
|-----------------------|--------|
| `OPENAI_API_KEY`      | Optional; for manual “Analyze with AI” in the UI. |
| `ALERTMANAGER_URL`    | Optional; base URL for polling (e.g. `http://alertmanager:9093`). Enables 1‑minute poll. |
| `SLACK_WEBHOOK_URL`   | Optional; Slack Incoming Webhook for notifications. |
| `SLACK_WEBHOOK`       | Alias for Slack webhook. |
| `DISCORD_WEBHOOK_URL` | Optional; Discord Channel Webhook for notifications. |
| `DISCORD_WEBHOOK`     | Alias for Discord webhook. |

---

## Runbook YAML example

```yaml
runbooks:
  - name: ServiceDown
    match_alertname: ServiceDown
    actions:
      - name: health_check
        kind: http
        url: "http://my-service:8080/health"
        expected_status: 200
      - name: restart
        kind: restart
        script: restart_my_service.sh
        timeout_seconds: 60
```

- **Match**: alert with `alertname: ServiceDown`.
- **Actions**: first HTTP check, then restart script from `scripts/restart_my_service.sh`.

---

## Testing with Docker

The **Docker test environment** (`docker-compose.test.yml`) runs:

- **mock-service**: HTTP server with `/health`, `/ready`, `/metrics`. `mock_up` is 1 when healthy, 0 when `FAIL=1`.
- **Prometheus**: scrapes mock-service, evaluates rules (e.g. `ServiceDown` when `mock_up == 0`).
- **Alertmanager**: receives alerts from Prometheus, sends webhooks to autopilot.
- **autopilot**: your app; receives webhooks, loads runbooks from `runbooks/` (e.g. `docker-test.yaml` with `http://mock-service:8080/health`), runs scripts from `scripts/`.

To test:

1. `docker compose -f docker-compose.test.yml up --build`
2. Wait for Prometheus to scrape and (while mock is healthy) no alert.
3. Set mock to unhealthy: e.g. restart mock-service with `FAIL=1` (or add a similar service in compose with `FAIL=1`).
4. After the rule’s `for` duration, Alertmanager fires and sends webhook → autopilot runs runbook and (if configured) Slack.

This validates: alert flow → runbook match → HTTP check and script execution → (optional) Slack.

---

## API summary

| Method | Path | Description |
|--------|------|-------------|
| POST | `/webhooks/alertmanager` | Alertmanager webhook receiver. |
| GET  | `/api/alerts` | List all stored alerts. |
| GET  | `/api/alerts/firing` | List currently firing alerts. |
| POST | `/api/alerts/poll` | Manually trigger Alertmanager poll (if `ALERTMANAGER_URL` set). |
| GET  | `/health` | Liveness. |

The existing incident/copilot APIs (e.g. `/api/incidents`, `/api/analyze`) remain for manual use and AI analysis.

---

## Security and production notes

- **Scripts**: run with the same user as the app; keep scripts in `scripts/` and restrict write access.
- **Secrets**: use env or a secret manager for `SLACK_WEBHOOK_URL`, `DISCORD_WEBHOOK_URL`, and `OPENAI_API_KEY`; do not commit them.
- **Persistence**: alert store is in-memory; for production, replace with a DB (e.g. SQLite/Postgres) in `alert_store.py`.
- **Idempotency**: actions run only once per fingerprint per firing; repeated webhooks do not re-run actions.
