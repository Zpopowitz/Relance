#!/usr/bin/env bash
# Relance demo launcher. From the repo root: bash scripts/run_demo.sh
# On Windows the matching script is scripts/run_demo.ps1.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

hint_python() {
  echo ""
  echo "Python 3.11 or newer was not found on PATH."
  echo "Install it from https://www.python.org/downloads/ and open a new terminal."
  echo "On Windows you can also run: winget install -e --id Python.Python.3.12"
  echo "On Debian/Ubuntu: sudo apt install python3 python3-venv python3-pip"
}

hint_node() {
  echo ""
  echo "Node.js and npm were not found on PATH."
  echo "Install the current LTS from https://nodejs.org/ and open a new terminal."
  echo "On Windows you can also run: winget install -e --id OpenJS.NodeJS.LTS"
}

python_ok() {
  "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1
}

PYTHON=""
if command -v python3 >/dev/null 2>&1 && python_ok python3; then
  PYTHON="python3"
elif command -v python >/dev/null 2>&1 && python_ok python; then
  PYTHON="python"
elif command -v py >/dev/null 2>&1 && py -3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
  PYTHON="py -3"
fi
if [[ -z "$PYTHON" ]]; then
  hint_python
  exit 1
fi

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  hint_node
  exit 1
fi

echo "Relance demo"
echo "Repo: $ROOT"
echo "Python: $PYTHON"
echo "Node:   $(node --version)    npm: $(npm --version)"

if [[ ! -d "$ROOT/data/grokathon" ]]; then
  echo "data/grokathon is missing. Fetching the public schools files."
  if ! bash "$ROOT/scripts/fetch_data.sh"; then
    echo "Could not fetch data/grokathon. The dashboard still uses the files already in output/."
  fi
fi

# shellcheck disable=SC2086
if [[ ! -x "$ROOT/.venv/bin/python" && ! -x "$ROOT/.venv/Scripts/python.exe" ]]; then
  echo "Creating .venv"
  # shellcheck disable=SC2086
  if ! $PYTHON -m venv "$ROOT/.venv"; then
    echo "Could not create .venv. On Debian/Ubuntu install python3-venv:"
    echo "  sudo apt install python3-venv"
    exit 1
  fi
fi
if [[ -x "$ROOT/.venv/bin/python" ]]; then
  VENV_PY="$ROOT/.venv/bin/python"
else
  VENV_PY="$ROOT/.venv/Scripts/python.exe"
fi
if ! "$VENV_PY" -m pip --version >/dev/null 2>&1; then
  "$VENV_PY" -m ensurepip --upgrade >/dev/null 2>&1 || {
    rm -rf "$ROOT/.venv"
    # shellcheck disable=SC2086
    $PYTHON -m venv "$ROOT/.venv"
    if [[ -x "$ROOT/.venv/bin/python" ]]; then
      VENV_PY="$ROOT/.venv/bin/python"
    else
      VENV_PY="$ROOT/.venv/Scripts/python.exe"
    fi
  }
fi
"$VENV_PY" -m pip install --upgrade pip

load_env() {
  local file="$1"
  [[ -f "$file" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    [[ "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || continue
    local key="${BASH_REMATCH[1]}"
    local value="${BASH_REMATCH[2]}"
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"
    value="${value%\"}"
    value="${value#\"}"
    value="${value%\'}"
    value="${value#\'}"
    export "$key=$value"
  done < "$file"
}

start_assistant() {
  local cmd=()
  if [[ -f "$ROOT/agent/run.py" ]]; then
    cmd=("$VENV_PY" "$ROOT/agent/run.py")
  elif [[ -f "$ROOT/agent/server.py" ]]; then
    cmd=("$VENV_PY" -m uvicorn agent.server:app --host 127.0.0.1 --port 8787)
  elif [[ -f "$ROOT/agent/app.py" ]]; then
    cmd=("$VENV_PY" -m uvicorn agent.app:app --host 127.0.0.1 --port 8787)
  elif [[ -f "$ROOT/agent/main.py" ]]; then
    cmd=("$VENV_PY" "$ROOT/agent/main.py")
  else
    echo "agent/requirements.txt is present, but no run.py, server.py, app.py, or main.py was found."
    return 0
  fi
  export PORT=8787
  export ASSISTANT_PORT=8787
  if [[ ! -f "$ROOT/agent/.env" && -f "$ROOT/agent/.env.example" ]]; then
    cp "$ROOT/agent/.env.example" "$ROOT/agent/.env"
    echo "Copied agent/.env.example to agent/.env. Add XAI_API_KEY there if you have one. The assistant runs offline without a key."
  fi
  if [[ -f "$ROOT/agent/.env" ]]; then
    echo "Reading agent/.env (values are not printed)."
    load_env "$ROOT/agent/.env"
  else
    echo "agent/.env was not found. The assistant will start without XAI_API_KEY."
  fi
  local log="$ROOT/.demo-assistant.log"
  echo "Assistant log: $log"
  nohup "${cmd[@]}" > "$log" 2>&1 &
  echo "Assistant pid $! on http://127.0.0.1:8787"
  if command -v gnome-terminal >/dev/null 2>&1; then
    gnome-terminal --title="Relance assistant :8787" -- bash -lc "tail -f '$log'" || true
  elif command -v xterm >/dev/null 2>&1; then
    xterm -title "Relance assistant :8787" -e tail -f "$log" >/dev/null 2>&1 &
  fi
}

if [[ ! -f "$ROOT/agent/requirements.txt" ]]; then
  echo ""
  echo "agent/requirements.txt was not found, so the assistant on port 8787 was not started."
  echo "The dashboard will still open. Add the agent folder and run this script again to start the assistant."
else
  echo "Installing agent requirements"
  "$VENV_PY" -m pip install -r "$ROOT/agent/requirements.txt"
  start_assistant
fi

cd "$ROOT/web"
if [[ ! -d node_modules ]]; then
  echo "Installing web dependencies (npm ci)"
  npm ci
else
  echo "web/node_modules is already present. Skipping npm ci."
fi
echo "Starting the dashboard. The browser opens at http://localhost:5173 once it answers."
(
  ready=0
  for _ in $(seq 1 90); do
    # shellcheck disable=SC2086
    if $PYTHON -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:5173/", timeout=2).read(64)' >/dev/null 2>&1; then
      ready=1
      break
    fi
    sleep 1
  done
  if [[ "$ready" -eq 1 ]]; then
    echo "Dashboard is up at http://localhost:5173"
  else
    echo "Dashboard did not answer on port 5173 yet. Opening the browser anyway."
  fi
  if command -v cmd.exe >/dev/null 2>&1; then
    cmd.exe /c start "" "http://localhost:5173" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "http://localhost:5173" >/dev/null 2>&1 || true
  elif command -v open >/dev/null 2>&1; then
    open "http://localhost:5173" >/dev/null 2>&1 || true
  else
    echo "Open http://localhost:5173 in a browser."
  fi
) &
npm run dev
