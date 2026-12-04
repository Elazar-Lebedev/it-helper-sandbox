#!/bin/bash
# IT Helper Sandbox: macOS launcher (Apple Silicon and Intel). Untested on a real Mac.
cd "$(dirname "$0")" || exit 1
PY=""
for c in python3.12 python3.13 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10+ not found. Install Python 3.12 from https://www.python.org/downloads/macos/"
  echo "or run: brew install python@3.12     (see README-MAC.md)"
  read -r -p "Press Enter to close" _; exit 1
fi
if [ ! -d .venv ]; then
  echo "First start: setting up, this takes 1-2 minutes (internet needed once)..."
  "$PY" -m venv .venv && .venv/bin/python -m pip install -r requirements.txt || { echo "Setup failed."; read -r -p "Press Enter to close" _; exit 1; }
fi
echo "Starting. Your browser will open. Press Ctrl+C or close this window to stop."
( sleep 3; open "http://localhost:8000/sandbox" ) &
.venv/bin/python -m uvicorn app.main:app --port 8000
