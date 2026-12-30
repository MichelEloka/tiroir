@echo off
rem Double-cliquez pour ouvrir Tiroir.
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  echo Tiroir n'est pas encore installe : lancez Installer-dev.cmd.
  pause
  exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0lancer.py"
