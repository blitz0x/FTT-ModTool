@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python release_baseline.py %*
) else (
  py -3 release_baseline.py %*
)
set "RESULT=%ERRORLEVEL%"
echo.
echo Baseline exit code: %RESULT%
pause
exit /b %RESULT%
