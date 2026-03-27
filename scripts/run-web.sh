#!/usr/bin/env bash
set -euo pipefail
export JOBBOT_HOST="${JOBBOT_HOST:-0.0.0.0}"
export JOBBOT_PORT="${JOBBOT_PORT:-8790}"
cd /jobbot/app
exec python3 /jobbot/app/web.py
