#!/usr/bin/env bash
set -euo pipefail
app_root=$(cd "$(dirname "$0")" && pwd)
cd "$app_root"
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -r backend-standalone/reader-requirements.lock
fi
if [[ ! -d frontend-react/node_modules ]]; then
  (cd frontend-react && npm ci)
fi
(cd frontend-react && npm run build)
port=${STORY_PORT:-8000}
for _ in $(seq 1 20); do
  health=$(curl -fsS "http://127.0.0.1:${port}/api/v1/health" 2>/dev/null || true)
  if [[ -n "$health" ]]; then
    if [[ "$health" == *'"api_version":12'* && "$health" == *'"ready":true'* ]]; then
      printf 'Story Alternator is already running at http://127.0.0.1:%s/home\n' "$port"
      exit 0
    fi
    replaced=false
    for pid in $(pgrep -f '[r]eader_service.py' || true); do
      cwd=$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)
      command_line=$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)
      if [[ "$cwd" == "$app_root" && "$command_line" == *'backend-standalone/reader_service.py'* ]]; then
        printf 'Replacing the older Story Alternator service (PID %s).\n' "$pid"
        kill -TERM "$pid"
        for attempt in $(seq 1 20); do
          if ! kill -0 "$pid" 2>/dev/null; then break; fi
          sleep 0.25
        done
        if kill -0 "$pid" 2>/dev/null; then
          printf 'The older worker did not exit after shutdown; stopping that process to release its library lock.\n'
          kill -KILL "$pid"
        fi
        replaced=true
      fi
    done
    if [[ "$replaced" == true ]]; then
      sleep 0.25
      if ! curl -fsS "http://127.0.0.1:${port}/api/v1/health" >/dev/null 2>&1; then break; fi
    fi
    printf 'Port %s has an older or different service; checking the next port.\n' "$port"
    port=$((port + 1))
  elif ss -ltn "sport = :${port}" | tail -n +2 | grep -q .; then
    printf 'Port %s is occupied; checking the next port.\n' "$port"
    port=$((port + 1))
  else
    break
  fi
done
export STORY_PORT=$port
printf 'Starting Story Alternator at http://127.0.0.1:%s/home\n' "$STORY_PORT"
exec .venv/bin/python backend-standalone/reader_service.py
