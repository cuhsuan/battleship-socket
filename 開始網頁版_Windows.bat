@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 海戰棋 網頁版 Server（關閉這個視窗就會停止）
where py >nul 2>nul
if %errorlevel%==0 (py start_web.py) else (python start_web.py)
if errorlevel 1 (
  echo.
  echo 啟動失敗：請先安裝 Python 3（python.org，安裝時勾選 Add Python to PATH）
  pause
)
