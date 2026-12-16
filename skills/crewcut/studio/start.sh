#!/bin/sh
# Starts CrewCut Studio in the background (if it is not already running) and prints its URL.
# A thin wrapper: the work is done by `python3 tools/crew.py open`. Extra arguments pass through.
# Usage: sh start.sh [--port N] [--home DIR]
set -e
studio="$(cd "$(dirname "$0")" && pwd)"
crew="$(dirname "$studio")/tools/crew.py"
if command -v python3 >/dev/null 2>&1; then py=python3
elif command -v python >/dev/null 2>&1; then py=python
else echo "Python 3.10 or newer is needed (python3 on PATH)."; exit 1
fi
exec "$py" "$crew" open "$@"
