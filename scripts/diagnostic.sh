#!/usr/bin/env bash
# Example diagnostic script. Receives alert context via env: ALERT_FINGERPRINT, ALERT_NAME, ALERT_SERVICE, ALERT_LABEL_*
set -e
echo "Diagnostic for alert: $ALERT_NAME (service=$ALERT_SERVICE)"
echo "Labels: instance=$ALERT_LABEL_instance job=$ALERT_LABEL_job"
exit 0
