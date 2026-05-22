@echo off
title Ballistic Lab Setup Wizard

REM Request admin rights via UAC
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

REM Switch console to UTF-8 so tick marks display correctly
chcp 65001 >nul

REM Run the Python wizard (cmd /k keeps window open so you can read errors)
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
cmd /k "chcp 65001 >nul & set PYTHONIOENCODING=utf-8 & python setup.py & echo. & echo ============================== & echo Done.  Type EXIT to close. & echo =============================="
