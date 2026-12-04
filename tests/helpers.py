"""測試用的小工具：最簡 WebSocket 客戶端與 TCP 客戶端，直接講遊戲協定"""
import base64, json, os, socket, struct, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class WS:
    def __init__(self, host, port):
        self.s = socket.create_connection((host, port))
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(1024)
        head, self.buf = buf.split(b"\r\n\r\n", 1)
        assert b"101" in head.split(b"\r\n")[0], head
        self.msgs, self.lock = [], threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()

    def need(self, n):
        while len(self.buf) < n:
            c = self.s.recv(65536)
            if not c:
                raise OSError("closed")
            self.buf += c
        o, self.buf = self.buf[:n], self.buf[n:]
        return o

    def loop(self):
        try:
            while True:
                b1, b2 = self.need(2)
                ln = b2 & 0x7F
                if ln == 126:
                    ln = struct.unpack("!H", self.need(2))[0]
                elif ln == 127:
                    ln = struct.unpack("!Q", self.need(8))[0]
                data = self.need(ln)
                if b1 & 0x0F == 1:
                    with self.lock:
                        self.msgs.append(json.loads(data.decode()))
        except OSError:
            pass

    def send(self, obj):
        p = json.dumps(obj, ensure_ascii=False).encode()
        key = os.urandom(4)
        n = len(p)
        head = bytes([0x81])
        head += bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack("!H", n)
        self.s.sendall(head + key + bytes(c ^ key[i % 4] for i, c in enumerate(p)))

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class Client:
    """包一層：送指令、等回應、記下最新 STATE 與事件"""
    def __init__(self, host, port, name, token=None, transport="ws"):
        self.name = name
        self.t = WS(host, port) if transport == "ws" else None
        self.state = None
        self.events = []
        self.seen = 0
        r = self.cmd("LOGIN", name=name, **({"token": token} if token else {}))
        self.login = r
        self.token = r.get("token")

    def drain(self):
        with self.t.lock:
            new, self.t.msgs = self.t.msgs, []
        for m in new:
            if m.get("event") == "STATE":
                self.state = m
            elif m.get("event"):
                self.events.append(m)
        return new

    def cmd(self, cmd, timeout=3, **kw):
        self.drain()
        self.t.send({"cmd": cmd, **kw})
        end = time.time() + timeout
        out = []
        while time.time() < end:
            for m in self.drain() or []:
                out.append(m)
                if "ok" in m and m.get("cmd") == cmd:
                    time.sleep(0.05)
                    self.drain()
                    return m
            time.sleep(0.02)
        raise TimeoutError(f"{self.name} {cmd} 沒有回應")

    def wait(self, pred, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            self.drain()
            if self.state and pred(self.state):
                return self.state
            time.sleep(0.03)
        raise TimeoutError(f"{self.name} 等待狀態逾時；phase={self.state and self.state.get('phase')}")


def start_server(db=":memory:", turn=30, grace=3):
    from server import Server, setup_logging
    import logging
    logging.getLogger("battleship").handlers.clear()
    logging.getLogger("battleship").addHandler(logging.NullHandler())
    srv = Server(turn, grace, db_path=db)
    import random
    for _ in range(50):
        port = random.randint(20000, 40000)
        try:
            srv.start("127.0.0.1", port, port + 1)
            time.sleep(0.2)
            return srv, port, port + 1
        except OSError:
            continue
    raise RuntimeError("no port")


def place_random(c):
    from protocol import random_fleet
    return c.cmd("PLACE", ships=random_fleet())
