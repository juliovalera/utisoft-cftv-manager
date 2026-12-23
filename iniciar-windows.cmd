@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Execute primeiro instalar-windows.cmd
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m app.windows abrir
