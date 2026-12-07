#!/bin/bash
# MAS HTML Picture Viewer — macOS Double-Click Launcher
# Copyright (c) 2026 MAS. All Rights Reserved.
# Starts the lightweight local RAW/HEIC/EXIF server (if not running) and opens the viewer in your browser.

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
PORT="${MAS_VIEWER_PORT:-8789}"
URL="http://127.0.0.1:${PORT}/"

# Optional: pass a folder or standalone picture path as first argument
if [ -n "$1" ]; then
  ENCODED=$(/usr/bin/python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1")
  URL="http://127.0.0.1:${PORT}/?path=${ENCODED}"
fi

# Start server in background if not already listening
if ! /usr/bin/curl -sf "http://127.0.0.1:${PORT}/api/status" >/dev/null 2>&1; then
  nohup /usr/bin/python3 "${APP_DIR}/mas_viewer_server.py" >/tmp/mas_picture_viewer.log 2>&1 &
  for _ in $(seq 1 30); do
    if /usr/bin/curl -sf "http://127.0.0.1:${PORT}/api/status" >/dev/null 2>&1; then
      break
    fi
    sleep 0.15
  done
fi

/usr/bin/open "${URL}"
echo "MAS HTML Picture Viewer opened at ${URL}"
