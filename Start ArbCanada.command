#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
source .venv/bin/activate
python -m pip install -r requirements.txt
if [ ! -f .env ]; then
  echo 'Copy .env.example to .env and configure your keys first.'
  exit 1
fi
(sleep 2; open http://127.0.0.1:8000) &
exec python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
