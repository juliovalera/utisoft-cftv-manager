@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where py.exe >nul 2>&1
if errorlevel 1 (
  python -m app.install
) else (
  py -3 -m app.install
)
if errorlevel 1 (
  echo Instalacao incompleta. Confira Python 3.11 ou superior, pip e a internet.
  pause
  exit /b 1
)
pause
