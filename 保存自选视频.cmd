@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set "runtime=%~dp0tools\desktop\bin\runtime\python.exe"
if not exist "%runtime%" set "runtime=%~dp0tools\.venv\Scripts\python.exe"
"%runtime%" "%~dp0tools\save_media.py"
pause
