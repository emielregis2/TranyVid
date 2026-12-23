@echo off
setlocal
cd /d "%~dp0"
wscript.exe //B "%~dp0start_background.vbs"
exit /b
