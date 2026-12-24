@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Hunt Account Manager v1.2.1 - Build

set "PYTHON_EXE="
for /f "delims=" %%P in ('where python.exe 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
if not defined PYTHON_EXE for /f "delims=" %%P in ('where python3.exe 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
if not defined PYTHON_EXE goto failed

if not exist HuntAccountManager_icon.ico.b64 goto missingicon
powershell -NoProfile -ExecutionPolicy Bypass -Command "$b64=(Get-Content 'HuntAccountManager_icon.ico.b64' -Raw).Trim(); [IO.File]::WriteAllBytes('HuntAccountManager.ico',[Convert]::FromBase64String($b64))"
if errorlevel 1 goto failed
if not exist HuntAccountManager.ico goto missingicon

"%PYTHON_EXE%" --version
if errorlevel 1 goto failed
"%PYTHON_EXE%" -m pip install --upgrade pip pyinstaller Pillow
if errorlevel 1 goto failed
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist HuntAccountManager-v1.2.1.spec del /q HuntAccountManager-v1.2.1.spec
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean --onefile --windowed --name HuntAccountManager-v1.2.1 --icon=HuntAccountManager.ico --collect-all PIL --hidden-import=PIL.ImageTk HuntAccountManager.py
if errorlevel 1 goto failed
echo.
echo BUILD SUCCESSFUL: dist\HuntAccountManager-v1.2.1.exe
exit /b 0

:missingicon
echo.
echo BUILD FAILED: HuntAccountManager_icon.ico.b64 is missing or invalid.
pause
exit /b 1

:failed
echo.
echo BUILD FAILED. Fix the error above and try again.
pause
exit /b 1
