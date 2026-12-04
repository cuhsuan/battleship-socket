# 海戰棋 Server（只用 Python 標準函式庫，不需要 pip install）
FROM python:3.13-slim
WORKDIR /app
COPY protocol.py server.py web.py db.py bot.py ./
COPY web ./web
ENV PYTHONUNBUFFERED=1 \
    BATTLESHIP_DB=/data/battleship.db
VOLUME /data
# 8080：網頁版（HTTP＋WebSocket）；9100：桌面版 TCP（雲端平台通常只開放一個 HTTP Port，桌面版請在區網使用）
EXPOSE 8080 9100
CMD ["python", "server.py", "--host", "0.0.0.0", "--log", "/data/server.log"]
