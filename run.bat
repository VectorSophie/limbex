@echo off
rem Double-click me. First run sets everything up (a few minutes), later runs start straight away.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. Install it with:   winget install Python.Python.3.12
  echo or from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^), then run this again.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe (
  echo Setting up, one time only...
  py -3 -m venv .venv || goto :fail
  .venv\Scripts\python.exe -m pip install --quiet --upgrade pip
  .venv\Scripts\python.exe -m pip install --quiet -e . || goto :fail
)
.venv\Scripts\python.exe -m limbex %*
pause
exit /b 0
:fail
echo Setup failed - see the message above. Delete the .venv folder and try again.
pause
exit /b 1
