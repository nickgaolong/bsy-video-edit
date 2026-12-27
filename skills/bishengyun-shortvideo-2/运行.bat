@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PY=python"
if exist "%USERPROFILE%\.workbuddy\binaries\python\versions\3.13.12\python.exe" set "PY=%USERPROFILE%\.workbuddy\binaries\python\versions\3.13.12\python.exe"
if exist "D:\BSY-Video-Runtime-3.0\cv\cv2" set "PYTHONPATH=D:\BSY-Video-Runtime-3.0\cv;%PYTHONPATH%"
if "%~1"=="" (
  "%PY%" scripts\studio.py --help
  pause
  exit /b 0
)
if /i "%~1"=="check" (
  "%PY%" scripts\check_skill.py --integration
) else (
  "%PY%" scripts\studio.py %*
)
exit /b %errorlevel%

