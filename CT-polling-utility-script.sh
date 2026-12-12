#!/usr/bin/env bash
#
# CT-polling-utility-script
# -------------------------
# Watches Certificate Transparency logs (via crt.sh) until a hostname's
# TLS certificate appears. Useful for measuring the "tunnel birth -> public"
# timeline: the moment a hostname lands in CT logs is the moment the whole
# world (scanners, crawlers, integrity pipelines) can discover it.
#
# Usage:
#   ./CT-polling-utility-script.sh <hostname> [interval_seconds] [max_minutes]
#
# Example:
#   ./CT-polling-utility-script.sh my-site.trycloudflare.com 60 360
#
# Exits 0 when the cert is found (prints issuer + not_before), 1 on timeout.
#
set -euo pipefail

HOST="${1:-}"
INTERVAL="${2:-60}"
MAX_MIN="${3:-360}"

if [[ -z "$HOST" ]]; then
  echo "usage: $0 <hostname> [interval_seconds] [max_minutes]" >&2
  echo "example: $0 my-site.trycloudflare.com 60 360" >&2
  exit 2
fi

TRIES=$(( MAX_MIN * 60 / INTERVAL ))
(( TRIES < 1 )) && TRIES=1

echo "watching CT logs for ${HOST} — every ${INTERVAL}s, up to ${MAX_MIN} min (${TRIES} tries)"

for ((i=1; i<=TRIES; i++)); do
  RESP="$(curl -s --max-time 20 "https://crt.sh/?q=${HOST}&output=json" 2>/dev/null || true)"
  COUNT="$(printf '%s' "$RESP" | python3 -c '
import json, sys
try:
    print(len(json.load(sys.stdin)))
except Exception:
    print("ERR")' 2>/dev/null)"
  TS="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "${TS} try ${i}/${TRIES}: certs=${COUNT}"
  if [[ "$COUNT" =~ ^[0-9]+$ ]] && (( COUNT > 0 )); then
    echo "FOUND after ~$(( i * INTERVAL / 60 )) min"
    printf '%s' "$RESP" | python3 -c '
import json, sys
r = json.load(sys.stdin)[0]
print("issuer:    ", r.get("issuer_name", "")[:70])
print("not_before:", r.get("not_before"))
print("name:      ", r.get("name_value"))'
    exit 0
  fi
  sleep "$INTERVAL"
done

echo "NOT FOUND after ${MAX_MIN} min of polling"
exit 1
