@echo off
setlocal

echo ============================================================
echo  Ballistic Lab  ^|  Build Script
echo ============================================================
echo.

:: ── 1. Locate PyInstaller ──────────────────────────────────────────────────
:: Try common locations; install if missing
set PYINST=
for %%P in (
    "pyinstaller.exe"
    "%LOCALAPPDATA%\Python\pythoncore-3.14-64\Scripts\pyinstaller.exe"
    "%LOCALAPPDATA%\Python\pythoncore-3.13-64\Scripts\pyinstaller.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\Scripts\pyinstaller.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\Scripts\pyinstaller.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\Scripts\pyinstaller.exe"
) do (
    if exist %%P set PYINST=%%P
)

if "%PYINST%"=="" (
    echo [*] PyInstaller not found — installing via pip...
    python -m pip install pyinstaller
    for %%P in (pyinstaller.exe) do set PYINST=%%P
)
echo [*] Using: %PYINST%

:: ── 2. Clean previous build ────────────────────────────────────────────────
echo [*] Cleaning old build artefacts...
if exist build  rmdir /s /q build
if exist dist   rmdir /s /q dist

:: ── 3. Run PyInstaller ─────────────────────────────────────────────────────
echo [*] Running PyInstaller...
%PYINST% ballistic_lab.spec
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] PyInstaller failed. See output above.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  Build complete!
echo  Executable folder:  dist\BallisticLab\
echo  Entry point:        dist\BallisticLab\BallisticLab.exe
echo ============================================================
echo.

:: ── 4. Optional: launch Inno Setup to create installer ─────────────────────
set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
    echo [*] Inno Setup found — building installer...
    %ISCC% installer\setup.iss
    if %errorlevel% equ 0 (
        echo [*] Installer created:  installer\Output\BallisticLab_Setup.exe
    ) else (
        echo [WARN] Inno Setup compile failed — distributable folder still works.
    )
) else (
    echo [INFO] Inno Setup not found — skipping installer creation.
    echo        To build an installer, download Inno Setup 6 from:
    echo        https://jrsoftware.org/isdl.php
    echo        Then re-run this script.
)

echo.
pause
