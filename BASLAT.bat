@echo off
setlocal
cd /d "%~dp0"
set "PYTHON="
python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PYTHON=python"
if not defined PYTHON (
  py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
  if not errorlevel 1 set "PYTHON=py -3"
)
if not defined PYTHON goto fail
if not exist ".venv\Scripts\python.exe" (
  %PYTHON% -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo FFmpeg gerekli: winget install Gyan.FFmpeg
  goto fail
)
echo SoundGrab: http://127.0.0.1:5000
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Python 3.10+, FFmpeg ve bagimliliklari kontrol edin.
pause
exit /b 1
