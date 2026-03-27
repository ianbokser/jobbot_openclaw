#!/usr/bin/env bash
set -euo pipefail
python3 /jobbot/app/jobbot.py init-app
exec bash /jobbot/scripts/run-web.sh
