@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>&1
if errorlevel 1 goto fail
git rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 goto fail
git diff --quiet
if errorlevel 1 goto dirty
git diff --cached --quiet
if errorlevel 1 goto dirty
git pull --ff-only origin main
if errorlevel 1 goto fail
echo Guncelleme tamamlandi. BASLAT.bat ile baslatin.
pause
exit /b 0
:dirty
echo Yerel degisiklikler var. Dosyalariniz korunuyor; guncelleme durduruldu.
pause
exit /b 1
:fail
echo Git kurulumu, depo erisimi ve internet baglantisini kontrol edin.
pause
exit /b 1
