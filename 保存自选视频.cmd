@echo off
chcp 65001 >nul
set PYTHONUTF8=1
"%~dp0tools\.venv\Scripts\python.exe" "%~dp0tools\save_media.py"
pause
