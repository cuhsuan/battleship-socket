# 海戰棋 Server（只用 Python 標準函式庫，不需要 pip install）
FROM python:3.13-slim
WORKDIR /app
COPY protocol.py server.py web.py db.py bot.py ./
COPY web ./web
RUN mkdir -p /data
ENV PYTHONUNBUFFERED=1 \
    BATTLESHIP_DB=/data/battleship.db
# 網頁版（HTTP＋WebSocket）預設 8080；雲端平台會用環境變數 PORT 指定，Server 會自動讀取
# 9100 是桌面舊版的 TCP；雲端平台通常只開放一個 HTTP Port，舊版請在區網使用
EXPOSE 8080 9100
CMD ["python", "server.py", "--host", "0.0.0.0", "--log", "/data/server.log"]
