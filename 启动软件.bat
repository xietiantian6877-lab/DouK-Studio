@echo off
cd /d "%~dp0"
if not exist "%~dp0DouK-Studio.exe" goto backup
start "" "%~dp0DouK-Studio.exe"
exit /b 0
:backup
py -3.13 -B -X utf8 "%~dp0studio\bootstrap.py"
if errorlevel 1 pause
