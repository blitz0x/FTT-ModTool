@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python release_check.py %*
) else (
  py -3 release_check.py %*
)
set "RESULT=%ERRORLEVEL%"
echo Release check exit code: %RESULT%
pause
exit /b %RESULT%
