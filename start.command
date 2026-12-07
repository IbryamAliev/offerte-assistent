#!/bin/bash
# Double-click to start Offerte-assistent. Close the window to stop it.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "First start: installing, this takes a minute..."
  python3 -m venv .venv && .venv/bin/pip install --quiet -r requirements.txt || { echo "Installing failed."; read -r; exit 1; }
fi
if curl -s --max-time 2 http://localhost:8400/ | grep -q "<title>Offerte-assistent"; then
  echo "Offerte-assistent is already running."
  open "http://localhost:8400"
  exit 0
fi
(sleep 2 && open "http://localhost:8400") &
echo "Offerte-assistent runs at http://localhost:8400 (close this window to stop)"
exec .venv/bin/python -m app.server
