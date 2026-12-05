@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_demo.ps1
if errorlevel 1 (
  echo.
  echo The demo stopped with an error. This window will stay open.
  pause
)
