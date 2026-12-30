@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Najpierw uruchom install.bat. & pause & exit /b 1)
".venv\Scripts\python.exe" native_host\register.py --prompt
if errorlevel 1 (echo Rejestracja nie powiodla sie. & pause & exit /b 1)
echo Gotowe. Odswiez rozszerzenie na chrome://extensions i kliknij ikone TranyVid.
pause
