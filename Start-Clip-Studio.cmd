@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.ps1 before starting Clip Studio.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" studio.py --open
if errorlevel 1 pause
