@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Hunt Account Manager v1.1.9 - Build

set "PYTHON_EXE="
for /f "delims=" %%P in ('where python.exe 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
if not defined PYTHON_EXE for /f "delims=" %%P in ('where python3.exe 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%P"
if not defined PYTHON_EXE goto failed
"%PYTHON_EXE%" --version
if errorlevel 1 goto failed
"%PYTHON_EXE%" -m pip install --upgrade pip pyinstaller Pillow
if errorlevel 1 goto failed
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist HuntAccountManager-v1.1.9.spec del /q HuntAccountManager-v1.1.9.spec
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean --onefile --windowed --name HuntAccountManager-v1.1.9 HuntAccountManager.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo BUILD FAILED. Fix the error above and try again.
pause
exit /b 1
