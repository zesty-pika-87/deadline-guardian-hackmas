#!/bin/sh
# Deadline Guardian launcher (Sprite service / local).
# Optional env: GITHUB_GATEWAY_URL, GITHUB_REPO, PORT (default 8080), HOST.
exec python3 "$(dirname "$0")/app.py" --serve --port "${PORT:-8080}"
