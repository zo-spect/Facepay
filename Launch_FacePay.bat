@echo off
title FacePay - Biometric Activation Gateway
cd /d "%~dp0"
echo ======================================================
echo   FacePay Biometric Activation Gateway
echo   Address: http://127.0.0.1:8400/activate
echo   Modes:   Palm . Face . Gesture
echo ======================================================
echo.
start "" /min cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8400/activate"
python run.py
pause
