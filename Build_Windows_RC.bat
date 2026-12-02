@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul || goto fail
py -3.12 -m venv .build-venv || goto fail
".build-venv\Scripts\python.exe" -m pip install -r packaging\requirements-build.txt || goto fail
".build-venv\Scripts\python.exe" packaging\build_rc.py || goto fail
echo Build complete. See dist-rc.
pause
exit /b 0
:fail
echo Build failed. Install 64-bit Python 3.12 with Tcl/Tk and the Python launcher, and check the output above.
pause
exit /b 1
