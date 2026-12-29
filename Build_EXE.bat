@echo off
setlocal
cd /d "%~dp0"
call :package > build.log 2>&1
if errorlevel 1 (
    start "" notepad.exe "%~dp0build.log"
    exit /b 1
)
exit /b 0

:package
python -c "import sys; assert sys.version_info[:2] == (3,12) and sys.maxsize > 2**32, 'Use 64-bit Python 3.12'" || exit /b 1
python -m venv .build-env || exit /b 1
set "PY=.build-env\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt PyInstaller==6.22.3 pyinstaller-hooks-contrib==2026.11 || exit /b 1
"%PY%" -m pip check || exit /b 1
"%PY%" -m PyInstaller --clean --noconfirm HuntAccountManager-2.1.1.spec || exit /b 1
"%PY%" package_check.py || exit /b 1
