@echo off
title Ballistic Lab — Setup Wizard

:: Request admin rights via UAC
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

:: Run the Python wizard — cmd /k keeps window open so you can read errors
cd /d "%~dp0"
cmd /k "python setup.py & echo. & echo ============================== & echo Done.  Type EXIT to close. & echo =============================="
