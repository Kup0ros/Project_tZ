@echo off
chcp 65001 >nul
setlocal
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
echo 1. Моди
echo 2. Базова гра
choice /c 12 /n /m "Оберіть 1 або 2: "
if errorlevel 2 (set "mode=game") else (set "mode=mods")
py -3.9 "%~dp0app.py" --mode %mode%
pause
