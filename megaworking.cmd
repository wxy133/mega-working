@echo off
if not exist "%~dp0runtime\python.exe" goto system
if "%~1"=="" goto desktop
"%~dp0runtime\python.exe" -B "%~dp0handoff.py" %*
exit /b

:desktop
"%~dp0runtime\python.exe" -B "%~dp0handoff.py" ui --port 0
if errorlevel 1 pause
exit /b

:system
python "%~dp0handoff.py" %*
