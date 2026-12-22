"""海戰棋 網頁版閘道（只用 Python 內建模組）

同一個 Port 同時提供：
  GET /                 網頁遊戲（web/index.html）
  GET /ws               WebSocket：瀏覽器用它連進 Server，一則 WebSocket 文字訊息 = 一則 JSON 指令
  GET /api/leaderboard  排行榜 JSON（從 SQLite 統計）
  GET /health           健康檢查（雲端平台用）

網頁與桌面版共用 server.py 裡同一套遊戲邏輯：瀏覽器送出的 JSON 和桌面版 TCP 送出的完全一樣，
差別只在傳輸層——TCP 靠「換行」切訊息，WebSocket 本身就有訊息邊界（frame）。
WebSocket 協定（RFC 6455）：先用 HTTP 的 Upgrade 握手，之後在同一條 TCP 連線上改傳 frame。
"""
import base64
import collections
import hashlib
import json
import logging
import os
import socket
import struct
import threading
import time

log = logging.getLogger("battleship")

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"      # RFC 6455 規定的固定字串，用來算握手回應
MAX_MSG = 64 * 1024
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".ico": "image/x-icon", ".json": "application/json; charset=utf-8", ".txt": "text/plain; charset=utf-8"}


class WebConn:
    """和 server.Conn 介面相同（send／kill／alive／tag／last_seen），遊戲邏輯分不出差別"""

    def __init__(self, sock, addr):
        self.sock, self.addr = sock, addr
        self.player = None
        self.local = False
        self.alive = True
        self.lock = threading.Lock()
        self.last_seen = time.time()
        self.buf = b""

    @property
    def tag(self):
        return f"[web]{self.addr[0]}:{self.addr[1]} ({self.player.name if self.player else '未登入'})"

    def kill(self):
        self.alive = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def probe(self):
        """送 WebSocket ping frame。瀏覽器內建的 WebSocket 會自動回 pong（ping／pong 是 RFC 6455 的控制訊框，屬於應用層），不經過網頁的 JavaScript，
        所以就算分頁在背景、計時器被瀏覽器降速，連線也能證明自己還活著。"""
        if not self.alive:
            return
        try:
            with self.lock:
                self.sock.sendall(frame(0x9, b"hb"))
        except OSError:
            self.alive = False

    def send(self, msg):
        if not self.alive:
            return
        try:
            with self.lock:
                self.sock.sendall(frame(0x1, json.dumps(msg, ensure_ascii=False).encode()))
        except OSError:
            self.alive = False

    # ---- 讀 frame
    def recv_exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise OSError("連線關閉")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read_frame(self):
        b1, b2 = self.recv_exact(2)
        fin, op = b1 & 0x80, b1 & 0x0F
        masked, ln = b2 & 0x80, b2 & 0x7F
        if ln == 126:
            ln = struct.unpack("!H", self.recv_exact(2))[0]
        elif ln == 127:
            ln = struct.unpack("!Q", self.recv_exact(8))[0]
        if ln > MAX_MSG:
            raise OSError("訊息過大")
        key = self.recv_exact(4) if masked else b""
        data = self.recv_exact(ln)
        if masked:                                   # 瀏覽器送出的 frame 一定有遮罩，要用 4 位元組金鑰 XOR 還原
            data = bytes(c ^ key[i % 4] for i, c in enumerate(data))
        return fin, op, data

    def read_messages(self):
        """回傳 [一則文字訊息]；對方關閉回傳 None。處理 ping／pong／分段訊息。"""
        parts, first_op = b"", None
        while True:
            try:
                fin, op, data = self.read_frame()
            except OSError:
                return None
            if op == 0x8:                            # close
                try:
                    with self.lock:
                        self.sock.sendall(frame(0x8, data[:2]))
                except OSError:
                    pass
                return None
            if op == 0x9:                            # ping → 回 pong
                try:
                    with self.lock:
                        self.sock.sendall(frame(0xA, data))
                except OSError:
                    return None
                return []                            # 算一次活動（serve_conn 會更新 last_seen）
            if op == 0xA:                            # pong：瀏覽器自動回的，證明連線還活著
                return []
            if op in (0x1, 0x2):
                first_op, parts = op, data
            elif op == 0x0:                          # continuation
                parts += data
            if len(parts) > MAX_MSG:
                return None
            if fin:
                return [parts.decode("utf-8", errors="replace")]


def proxied(headers):
    """經過反向代理或通道（雲端平台、Cloudflare Tunnel）的請求：雖然來源是 127.0.0.1，也不算主機本人"""
    return any(h in headers for h in ("x-forwarded-for", "cf-connecting-ip", "x-real-ip", "forwarded"))


def frame(op, payload):
    """組一個 server→client 的 frame（伺服器送出的 frame 不加遮罩）"""
    head = bytes([0x80 | op])
    n = len(payload)
    if n < 126:
        head += bytes([n])
    elif n < 65536:
        head += bytes([126]) + struct.pack("!H", n)
    else:
        head += bytes([127]) + struct.pack("!Q", n)
    return head + payload


class LogBuffer(logging.Handler):
    """把 Server 日誌留最近 500 行，給主機的網頁「Server 日誌」面板讀"""
    def __init__(self):
        super().__init__()
        self.lines = collections.deque(maxlen=500)
        self.seq = 0
        self.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))

    def emit(self, record):
        try:
            self.seq += 1
            self.lines.append((self.seq, self.format(record)))
        except Exception:
            pass


class WebServer:
    def __init__(self, server, host, port):
        self.server = server
        self.logbuf = LogBuffer()
        log.addHandler(self.logbuf)
        if log.getEffectiveLevel() > logging.INFO:
            log.setLevel(logging.INFO)
        self.host, self.port = host, port
        self.root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
        self.sock = None
        self.lan, self.lan_lock = {}, threading.Lock()   # 雲端協尋：{(對外IP, 主機id): 主機資訊}

    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((self.host, self.port))
        s.listen(64)
        self.sock = s
        log.info("[WEB ] 網頁版：http://<主機位址>:%d/（HTTP＋WebSocket，同一個 Port）", self.port)
        threading.Thread(target=self.accept_loop, daemon=True).start()

    def accept_loop(self):
        while True:
            try:
                c, addr = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(c, addr), daemon=True).start()

    # ------------------------------------------------------------ HTTP
    def read_request(self, c):
        c.settimeout(10)
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = c.recv(4096)
            if not chunk:
                return None
            data += chunk
            if len(data) > 16384:
                return None
        head, rest = data.split(b"\r\n\r\n", 1)
        lines = head.decode("latin-1").split("\r\n")
        try:
            method, path, _ = lines[0].split(" ", 2)
        except ValueError:
            return None
        headers = {}
        for ln in lines[1:]:
            if ":" in ln:
                k, v = ln.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        return method, path, headers, rest

    def respond(self, c, status, body, ctype="text/plain; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode()
        head = (f"HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\nContent-Length: {len(body)}\r\n"
                f"Cache-Control: no-cache\r\nConnection: close\r\n\r\n").encode()
        c.sendall(head + body)

    def handle(self, c, addr):
        try:
            req = self.read_request(c)
            if not req:
                return
            method, full, headers, rest = req
            path, _, rawq = full.partition("?")
            if path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
                return self.websocket(c, addr, headers, rest)
            if path == "/api/lan":
                return self.lan_registry(c, addr, method, headers, rest)
            if method != "GET":
                return self.respond(c, "405 Method Not Allowed", "只支援 GET")
            if path == "/health":
                return self.respond(c, "200 OK", "ok")
            if path == "/api/log":
                # 只給主機本人看（從本機 127.0.0.1 連進來、且不是經過反向代理）
                if addr[0] not in ("127.0.0.1", "::1") or proxied(headers):
                    return self.respond(c, "403 Forbidden", "只有主機本機可以看 Server 日誌")
                q = dict(kv.split("=", 1) for kv in rawq.split("&") if "=" in kv)
                try:
                    since = int(q.get("since", 0))
                except ValueError:
                    since = 0
                rows = [[n, t] for n, t in list(self.logbuf.lines) if n > since]
                return self.respond(c, "200 OK", json.dumps({"lines": rows, "seq": self.logbuf.seq}, ensure_ascii=False), TYPES[".json"])
            if path == "/api/info":
                from server import local_ips              # 分享按鈕用：主機在區網裡的 IP（從本機開網頁時，網址裡只有 127.0.0.1）
                local = addr[0] in ("127.0.0.1", "::1") and not proxied(headers)
                body = json.dumps({"ips": local_ips(), "web_port": self.port, "name": self.server.name,
                                   "tcp_port": self.server.port, "is_host": local}, ensure_ascii=False)
                return self.respond(c, "200 OK", body, TYPES[".json"])
            if path == "/api/leaderboard":
                body = json.dumps({"rows": self.server.store.leaderboard(20),
                                   "recent": self.server.store.recent(8)}, ensure_ascii=False)
                return self.respond(c, "200 OK", body, TYPES[".json"])
            self.static(c, path)
        except OSError:
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

    # ------------------------------------------------------------ 雲端協尋（不靠 UDP 廣播找區網主機）
    def lan_registry(self, c, addr, method, headers, rest):
        """手機熱點、學校 Wi-Fi 常常擋廣播。主機定時 POST 自己的區網 IP 來；
        同一個熱點／路由器後面的人，連到雲端的「對外 IP」一樣，GET 就拿得到同一個對外 IP 的主機清單。
        只存在記憶體、60 秒沒更新就消失；只回給同一個對外 IP 的人。"""
        pub = (headers.get("x-forwarded-for", "").split(",")[0].strip() or addr[0])
        now = time.time()
        reg = self.lan
        with self.lan_lock:
            for k in [k for k, v in reg.items() if now - v["t"] > 60]:
                del reg[k]
            if method == "POST":
                try:
                    n = min(int(headers.get("content-length", "0")), 4096)
                except ValueError:
                    n = 0
                body = rest
                c.settimeout(5)
                while len(body) < n:
                    chunk = c.recv(n - len(body))
                    if not chunk:
                        break
                    body += chunk
                try:
                    d = json.loads(body[:n].decode())
                    ips = [str(i)[:15] for i in d.get("ips", [])][:6]
                    entry = {"ips": ips, "web_port": int(d.get("web_port", 8080)), "name": str(d.get("name", ""))[:24],
                             "players": int(d.get("players", 0)), "rooms": int(d.get("rooms", 0)), "t": now}
                    hid = str(d.get("id", ""))[:32]
                except (ValueError, TypeError, AttributeError):
                    return self.respond(c, "400 Bad Request", "格式錯誤")
                if not hid or not ips:
                    return self.respond(c, "400 Bad Request", "缺少 id 或 ips")
                mine = [k for k in reg if k[0] == pub]
                if (pub, hid) not in reg and len(mine) >= 8:
                    return self.respond(c, "429 Too Many Requests", "這個網路登記的主機太多了")
                reg[(pub, hid)] = entry
                return self.respond(c, "200 OK", json.dumps({"ok": True}), TYPES[".json"])
            if method == "GET":
                hosts = [dict(v, age=int(now - v["t"])) for k, v in reg.items() if k[0] == pub]
                for h in hosts:
                    h.pop("t", None)
                return self.respond(c, "200 OK", json.dumps({"hosts": hosts}, ensure_ascii=False), TYPES[".json"])
        return self.respond(c, "405 Method Not Allowed", "只支援 GET／POST")

    def static(self, c, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        full = os.path.normpath(os.path.join(self.root, rel))
        ext = os.path.splitext(full)[1].lower()
        if not full.startswith(self.root + os.sep) or ext not in TYPES or not os.path.isfile(full):
            return self.respond(c, "404 Not Found", "找不到頁面")
        with open(full, "rb") as f:
            self.respond(c, "200 OK", f.read(), TYPES[ext])

    # ------------------------------------------------------------ WebSocket
    def websocket(self, c, addr, headers, rest):
        key = headers.get("sec-websocket-key")
        if not key:
            return self.respond(c, "400 Bad Request", "缺少 Sec-WebSocket-Key")
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        c.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        c.settimeout(None)
        fwd = (headers.get("x-forwarded-for", "").split(",")[0].strip()      # 雲端平台／通道的反向代理會帶真實來源 IP
               or headers.get("cf-connecting-ip", "").strip())
        conn = WebConn(c, (fwd or addr[0], addr[1]))
        conn.local = addr[0] in ("127.0.0.1", "::1") and not proxied(headers)     # 經過反向代理的連線一律不算本機
        conn.buf = rest
        log.info("[CONN] %s:%d 已連線（WebSocket 握手完成）", conn.addr[0], conn.addr[1])
        self.server.serve_conn(conn, conn.read_messages)
