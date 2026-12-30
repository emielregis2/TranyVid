@echo off
setlocal
cd /d "%~dp0"
echo TranyVid - instalacja lokalna
where py >nul 2>nul || (echo Brak launchera Python py.exe & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 (echo Nie udalo sie utworzyc venv & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (echo Nie udalo sie zainstalowac zaleznosci & pause & exit /b 1)
where ffmpeg >nul 2>nul || echo Brak FFmpeg: winget install Gyan.FFmpeg
where ffprobe >nul 2>nul || echo Brak FFprobe: winget install Gyan.FFmpeg
where aria2c >nul 2>nul || echo Opcjonalnie: winget install aria2.aria2
echo.
echo W Chrome wejdz do chrome://extensions, wlacz tryb programisty
echo i wybierz "Zaladuj rozpakowane": "%~dp0chrome_extension"
echo Po zaladowaniu rozszerzenia uruchom JEDNORAZOWO register_native.bat.
echo Potem wystarczy kliknac ikone TranyVid w Chrome; start.bat jest opcjonalny.
pause
