@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Hunt Account Manager v1.2.7 - Start

set "PYTHON_EXE="
for /f "delims=" %%P in ('where python.exe 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
if not defined PYTHON_EXE for /f "delims=" %%P in ('where python3.exe 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
if not defined PYTHON_EXE goto no_python

"%PYTHON_EXE%" --version
if errorlevel 1 goto failed
"%PYTHON_EXE%" -m pip --version
if errorlevel 1 goto failed
"%PYTHON_EXE%" -m pip install -r requirements.txt
if errorlevel 1 goto failed

rem Launch the GUI detached without a console window; startup errors are logged by the app.
for %%I in ("%PYTHON_EXE%") do set "PYTHONW_EXE=%%~dpnIw.exe"
if exist "%PYTHONW_EXE%" (
  start "" "%PYTHONW_EXE%" "%~dp0HuntAccountManager.py"
  exit /b 0
)
rem Fallback for unusual Python installs: start normally in a separate process.
start "Hunt Account Manager" "%PYTHON_EXE%" "%~dp0HuntAccountManager.py"
exit /b 0

:no_python
echo Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/windows/ and enable Add Python to PATH.
goto failed
:failed
echo.
echo START FAILED. Details: %%LOCALAPPDATA%%\HuntAccountManager\logs\startup_error.log
pause
exit /b 1
