"""Execute runbook actions: scripts, HTTP checks, restart."""
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

import httpx

try:
    from backend.alert_models import ActionOutcome, StoredAlert
except ImportError:
    from alert_models import ActionOutcome, StoredAlert


def get_scripts_dir() -> Path:
    root = Path(__file__).resolve().parent.parent
    return root / "scripts"


def run_script(
    path: str,
    args: list[str],
    timeout_seconds: int = 60,
    env_extra: Optional[dict[str, str]] = None,
) -> tuple[ActionOutcome, str, int]:
    """
    Run a script. Returns (outcome, stdout_or_stderr_text, exit_code).
    path: relative to scripts/ or absolute.
    """
    scripts_dir = get_scripts_dir()
    if os.path.isabs(path):
        script_path = Path(path)
    else:
        script_path = scripts_dir / path
    if not script_path.exists():
        return ActionOutcome.FAILURE, f"Script not found: {script_path}", -1
    if not os.access(script_path, os.X_OK) and script_path.suffix in (".sh", ".bash", ""):
        # Try via shell
        cmd: list[str] = [str(script_path)] + args
        shell = sys.platform != "win32"
    else:
        cmd = [str(script_path)] + args
        shell = False
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            cwd=str(scripts_dir),
            env=env,
            shell=shell,
        )
        out = (result.stdout or "").strip() or (result.stderr or "").strip()
        if result.returncode == 0:
            return ActionOutcome.SUCCESS, out, result.returncode
        return ActionOutcome.FAILURE, out or f"exit code {result.returncode}", result.returncode
    except subprocess.TimeoutExpired:
        return ActionOutcome.FAILURE, f"Timeout after {timeout_seconds}s", -1
    except Exception as e:
        return ActionOutcome.FAILURE, str(e), -1


def http_check(url: str, expected_status: int = 200, timeout_seconds: int = 10) -> tuple[ActionOutcome, str]:
    """GET url; success if status == expected_status."""
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            r = client.get(url)
            if r.status_code == expected_status:
                return ActionOutcome.SUCCESS, f"HTTP {r.status_code}"
            return ActionOutcome.FAILURE, f"HTTP {r.status_code} (expected {expected_status})"
    except Exception as e:
        return ActionOutcome.FAILURE, str(e)


def run_action(
    action: dict[str, Any],
    alert: StoredAlert,
    scripts_dir: Optional[Path] = None,
) -> tuple[ActionOutcome, str]:
    """
    Run one action from a runbook. action is the raw dict from YAML.
    Returns (outcome, detail_message).
    """
    kind = action.get("kind") or "script"
    env_extra = {
        "ALERT_FINGERPRINT": alert.fingerprint,
        "ALERT_NAME": alert.alertname,
        "ALERT_SERVICE": alert.service or "",
    }
    for k, v in (alert.labels or {}).items():
        env_extra[f"ALERT_LABEL_{k}"] = str(v)

    if kind == "script":
        path = action.get("path") or ""
        args = action.get("args") or []
        timeout = action.get("timeout_seconds", 60)
        outcome, msg, _ = run_script(path, args, timeout, env_extra)
        return outcome, msg

    if kind == "http":
        url = action.get("url") or ""
        expected = action.get("expected_status", 200)
        timeout = action.get("timeout_seconds", 10)
        return http_check(url, expected, timeout)

    if kind == "restart":
        script = action.get("script") or ""
        timeout = action.get("timeout_seconds", 120)
        outcome, msg, _ = run_script(script, [], timeout, env_extra)
        return outcome, msg

    if kind == "slack":
        # Handled by orchestrator with slack notifier; here we just acknowledge
        return ActionOutcome.SUCCESS, "slack (handled separately)"

    return ActionOutcome.SKIPPED, f"Unknown action kind: {kind}"
