@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Execute primeiro instalar-windows.cmd
  pause
  exit /b 1
)
echo Assim que o servidor iniciar, abra http://127.0.0.1:8787/ neste computador.
".venv\Scripts\python.exe" -m app.main
if errorlevel 1 (
  pause
  exit /b 1
)
