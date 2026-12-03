@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 goto fail
chcp 65001 >nul
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" launcher.py
  if errorlevel 1 goto fail
  exit /b 0
)
python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
  python launcher.py
  if errorlevel 1 goto fail
  exit /b 0
)
py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
  py -3 launcher.py
  if errorlevel 1 goto fail
  exit /b 0
)
echo Python 3.10 veya uzeri bulunamadi.
:fail
pause
exit /b 1
