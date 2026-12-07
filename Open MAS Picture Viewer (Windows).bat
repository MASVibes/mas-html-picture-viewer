@echo off
REM MAS HTML Picture Viewer — Windows Double-Click Launcher
REM Created by MAS (Nov 2026)
REM Copyright (c) 2026 MAS. All Rights Reserved.
setlocal

set "APP_DIR=%~dp0"
set "PORT=8789"
set "URL=http://127.0.0.1:%PORT%/"

REM Check if Python is installed (py or python)
set "PY_CMD="
where py >nul 2>&1 && set "PY_CMD=py -3"
if not defined PY_CMD (
  where python >nul 2>&1 && set "PY_CMD=python"
)

if defined PY_CMD (
  REM Start local cross-platform server in background if not already running
  powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 '%URL%api/status' | Out-Null; exit 0 } catch { exit 1 }"
  if errorlevel 1 (
    start "" /B %PY_CMD% "%APP_DIR%mas_viewer_server.py"
    timeout /t 1 /nobreak >nul
  )
  start "" "%URL%"
) else (
  REM Zero-install fallback: open standalone HTML directly in default browser
  start "" "%APP_DIR%MAS_HTML_Picture_Viewer.html"
)
endlocal
