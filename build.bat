@echo off
setlocal

echo ============================================
echo   Sunso Mobile Auto Virus Detection - Builder
echo ============================================
echo.

rem Try to find a REAL working Python. On many Windows machines, "python" on PATH
rem is actually a fake stub that opens the Microsoft Store instead of running.
rem The "py" launcher (installed by python.org) is more reliable, so try it first.

set "PYCMD="

py -3 --version >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=py -3"
    goto :found_python
)

python --version >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=python"
    goto :found_python
)

echo [ERROR] Python not found or not working correctly.
echo.
echo This is usually caused by the Windows "Microsoft Store" fake Python shortcut.
echo Please fix it with ONE of the options below, then run this file again:
echo.
echo   OPTION A (recommended): Install real Python
echo     1. Go to https://www.python.org/downloads/
echo     2. Download and run the installer
echo     3. IMPORTANT: check the box "Add Python to PATH" before clicking Install
echo.
echo   OPTION B: Turn off the fake Store shortcut
echo     1. Open Windows Settings
echo     2. Go to Apps ^> Advanced app settings ^> App execution aliases
echo     3. Turn OFF the switches for "python.exe" and "python3.exe"
echo     4. Then install real Python using Option A above
echo.
pause
exit /b 1

:found_python
echo Using Python command: %PYCMD%
echo.

echo [1/3] Installing required libraries...
%PYCMD% -m pip install --upgrade pip >nul
%PYCMD% -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install libraries. Check your internet connection and try again.
    pause
    exit /b 1
)

echo.
echo [2/3] Building the .exe file with PyInstaller...
%PYCMD% -m PyInstaller --noconfirm --onefile --windowed --name "SunsoMobileAutoVirusDetection" --icon "assets\app_icon.ico" --add-data "assets;assets" main.py

if errorlevel 1 (
    echo [ERROR] Build failed. See the error message above.
    pause
    exit /b 1
)

echo.
echo [3/3] Done!
echo Your program is ready at: dist\SunsoMobileAutoVirusDetection.exe
echo.
pause
