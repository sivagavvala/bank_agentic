#!/bin/bash
# Stops everything start_local.sh started, using the PIDs it recorded.
# Does not touch Redis or Ollama (start_local.sh doesn't manage those).
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/logs"

# Gateway first (stop the thing calling out before the things it calls).
for name in gateway mcp-accounts mcp-transactions mcp-services; do
  pidfile="$LOG_DIR/$name.pid"
  if [ ! -f "$pidfile" ]; then
    echo "$name: not running (no pidfile)"
    continue
  fi

  pid="$(cat "$pidfile")"
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null
    for _ in $(seq 1 10); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.3
    done
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid" 2>/dev/null
      echo "$name: force-killed (pid $pid)"
    else
      echo "$name: stopped (pid $pid)"
    fi
  else
    echo "$name: pidfile stale (pid $pid wasn't running)"
  fi
  rm -f "$pidfile"
done
