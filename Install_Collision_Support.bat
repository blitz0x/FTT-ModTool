@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m pip install scipy
) else (
  python -m pip install scipy
)
if errorlevel 1 echo Installation failed. See output above.
pause
