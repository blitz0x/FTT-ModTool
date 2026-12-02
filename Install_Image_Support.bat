@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m pip install --upgrade Pillow numpy
) else (
  python -m pip install --upgrade Pillow numpy
)
if errorlevel 1 echo Installation failed. See the output above.
pause
