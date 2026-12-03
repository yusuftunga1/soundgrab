@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 goto directory_error
where ffmpeg >nul 2>&1
if errorlevel 1 goto ffmpeg_error
if exist ".venv\Scripts\python.exe" goto dependencies
set "PYTHON="
python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PYTHON=python"
if not defined PYTHON (
  py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
  if not errorlevel 1 set "PYTHON=py -3"
)
if not defined PYTHON goto python_error
%PYTHON% -m venv .venv
if errorlevel 1 goto environment_error

:dependencies
".venv\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 goto environment_error
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto dependencies_error
echo SoundGrab: http://127.0.0.1:5000
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto server_error
exit /b 0

:directory_error
echo SoundGrab klasoru acilamadi.
goto fail
:ffmpeg_error
echo FFmpeg PATH icinde bulunamadi. Kurulum: winget install Gyan.FFmpeg
goto fail
:python_error
echo Python 3.10 veya uzeri bulunamadi.
goto fail
:environment_error
echo SoundGrab Python ortami .venv olusturulamadi veya acilamadi.
goto fail
:dependencies_error
echo Python bagimliliklari kurulamadi. Yukaridaki pip hatasini kontrol edin.
goto fail
:server_error
echo SoundGrab sunucusu baslatilamadi. Yukaridaki hatayi kontrol edin.
:fail
if /i not "%~1"=="--no-pause" pause
exit /b 1
