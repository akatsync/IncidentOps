#!/usr/bin/env bash
# Example restart script for mock service (used in Docker test).
# In production, replace with your real restart command (systemctl, docker restart, etc.).
set -e
echo "Restarting mock service (no-op in test)"
# docker restart mock-service 2>/dev/null || true
# systemctl restart myapp || true
exit 0
