@echo off
title Ballistic Lab — Setup Wizard

:: Request admin rights via UAC
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

:: Switch console to UTF-8 so tick marks and arrows display correctly
chcp 65001 >nul

:: Run the Python wizard — cmd /k keeps window open so you can read errors
cd /d "%~dp0"
cmd /k "chcp 65001 >nul & python setup.py & echo. & echo ============================== & echo Done.  Type EXIT to close. & echo =============================="
