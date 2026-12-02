@echo off
setlocal
cd /d "%~dp0"
set "NVF_EXPERIMENTAL_NATIVE=1"
set "NVF_SOFTWARE="
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 launcher_check.py
  if errorlevel 1 goto :failed
  py -3 diagnostic_launcher.py --procdump
) else (
  python launcher_check.py
  if errorlevel 1 goto :failed
  python diagnostic_launcher.py --procdump
)
if errorlevel 1 (
  echo Application did not exit normally. See the diagnostics folder printed above.
  pause
  exit /b 1
)

exit /b 0
:failed
echo Startup prerequisites are not met. See the message above.
pause
exit /b 1
