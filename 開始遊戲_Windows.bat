@echo off
chcp 65001 >nul
cd /d "%~dp0"
where pyw >nul 2>nul
if %errorlevel%==0 (
  start "" pyw launcher.py
  exit /b
)
where py >nul 2>nul
if %errorlevel%==0 (py launcher.py) else (python launcher.py)
if errorlevel 1 (
  echo.
  echo 啟動失敗：請先安裝 Python 3（python.org，安裝時勾選 Add Python to PATH）
  pause
)
