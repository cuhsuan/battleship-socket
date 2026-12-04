@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 海戰棋 Server：桌面版 TCP 9100、網頁版 http://本機IP:8080
echo 手機連同一個 Wi-Fi，用瀏覽器開上面的網址就能加入
python server.py --web-port 8080
pause
