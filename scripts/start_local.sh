#!/bin/bash
# Starts all 4 services locally (no Docker) for manual testing: the 3 MCP
# services + the gateway. Reuses whatever Redis and Ollama are already
# running on this machine (does not manage those — start them yourself
# first if they aren't already up).
#
# Usage:
#   ./scripts/start_local.sh                          # uses llama3:latest
#   OLLAMA_MODEL=llama3.1:8b ./scripts/start_local.sh  # override the model
#
# Logs:  logs/<service>.log
# PIDs:  logs/<service>.pid  (read by stop_local.sh)
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/logs"
mkdir -p "$LOG_DIR"

# gpt-oss:20b-cloud is the only tool-calling-capable model available on this
# machine: local models either lack native tool support (llama3, llama2,
# phi3) or need more RAM than this machine has (qwen3-coder needs 17.7GB).
# It's cloud-proxied through ollama.com rather than fully local — override
# with OLLAMA_MODEL=llama3.1:8b (or similar) if you'd rather stay local and
# accept the slower CPU/ReAct-fallback path.
REDIS_URL="${REDIS_URL:-redis://localhost:6379/0}"
OLLAMA_MODEL="${OLLAMA_MODEL:-gpt-oss:20b-cloud}"
OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-http://localhost:11434}"

port_in_use() {
  python3 -c "
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(0.3)
sys.exit(0 if s.connect_ex(('127.0.0.1', $1)) == 0 else 1)
"
}

# args: name dir port [EXTRA_ENV=val ...]
start_service() {
  local name="$1" dir="$2" port="$3"
  shift 3
  local pidfile="$LOG_DIR/$name.pid"
  local logfile="$LOG_DIR/$name.log"

  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
    echo "  $name already running (pid $(cat "$pidfile")) — skipping"
    return
  fi
  rm -f "$pidfile"

  if port_in_use "$port"; then
    echo "  Port $port is already in use by something this script didn't start — skipping $name."
    echo "    Run 'lsof -i :$port' to see what's using it, or './scripts/stop_local.sh' if it's a stale run."
    return
  fi

  # cd on its own statement (not chained with && inside the backgrounded
  # job) — backgrounding a "cmd1 && cmd2 &" compound forces bash to fork an
  # extra intermediate subshell, so $! ends up one PID off from the actual
  # long-running process. Backgrounding a single simple command instead
  # means $! is exactly that process (env/nohup/uvicorn all exec-chain into
  # the same PID, no further forking).
  (
    cd "$dir" || exit 1
    env "$@" nohup .venv/bin/uvicorn app.main:app --port "$port" --log-config "$ROOT_DIR/logging_config.json" >"$logfile" 2>&1 &
    echo $! > "$pidfile"
  )
  echo "  Started $name (port $port, pid $(cat "$pidfile")) -> logs/$name.log"
}

echo "Starting MCP services..."
start_service mcp-accounts "$ROOT_DIR/mcp-accounts" 8001
start_service mcp-transactions "$ROOT_DIR/mcp-transactions" 8002
start_service mcp-services "$ROOT_DIR/mcp-services" 8003

echo "Starting gateway..."
start_service gateway "$ROOT_DIR/gateway" 8000 \
  REDIS_URL="$REDIS_URL" \
  MCP_ACCOUNTS_URL="http://localhost:8001" \
  MCP_TRANSACTIONS_URL="http://localhost:8002" \
  MCP_SERVICES_URL="http://localhost:8003" \
  OLLAMA_MODEL="$OLLAMA_MODEL" \
  OLLAMA_BASE_URL="$OLLAMA_BASE_URL" \
  AUDIT_LOG_PATH="$LOG_DIR/audit.jsonl"

echo
echo "Waiting for gateway to come up..."
ready=false
for _ in $(seq 1 20); do
  if curl -sf localhost:8000/api/health >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 1
done

echo
if [ "$ready" = true ]; then
  echo "Health check:"
  curl -s localhost:8000/api/health | python3 -m json.tool
  echo
  echo "Chat UI: http://localhost:8000"
else
  echo "Gateway isn't responding yet — check logs/gateway.log for errors:"
  tail -20 "$LOG_DIR/gateway.log" 2>/dev/null
fi
echo "Logs:    tail -f logs/<service>.log"
echo "Stop:    ./scripts/stop_local.sh"
