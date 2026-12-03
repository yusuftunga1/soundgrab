@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 goto checkout_error
where git >nul 2>&1
if errorlevel 1 goto git_error
if not exist ".git" goto checkout_error
git symbolic-ref --quiet HEAD | findstr /x /l /c:"refs/heads/main" >nul
if errorlevel 1 goto branch_error
git diff --quiet
if errorlevel 1 goto dirty
git diff --cached --quiet
if errorlevel 1 goto dirty
git pull --ff-only origin main
if errorlevel 1 goto pull_error
echo Guncelleme tamamlandi. BASLAT.bat ile baslatin.
if /i not "%~1"=="--no-pause" pause
exit /b 0
:dirty
echo Yerel degisiklikler var. Dosyalariniz korunuyor; guncelleme durduruldu.
goto fail
:git_error
echo Git bulunamadi. Git for Windows kurulumunu kontrol edin.
goto fail
:checkout_error
echo SoundGrab Git klasoru bulunamadi. GUNCELLE.bat dosyasini klonlanan klasorden calistirin.
goto fail
:branch_error
echo Guncelleme icin SoundGrab deposunun main dalinda olmalisiniz.
goto fail
:pull_error
echo Guncelleme alinamadi. Yukaridaki Git hatasini kontrol edin.
:fail
if /i not "%~1"=="--no-pause" pause
exit /b 1
