"""分頁在背景、計時器被瀏覽器暫停時不會被判斷線：Server 送 WebSocket ping，瀏覽器內建的 WebSocket 自動回 pong（應用層）；
不會回 pong 的死連線仍在 20 秒後被踢掉；計時器延遲很久才醒來時，Client 也不會誤判自己斷線"""
import base64, json, os, socket, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
fails = 0
def check(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1
srv, tcp, web = start_server(db=":memory:", turn=60)

# 1) 不會回 pong 的「死」WebSocket：20 秒後仍要被判斷線
s = socket.create_connection(("127.0.0.1", web))
key = base64.b64encode(os.urandom(16)).decode()
s.sendall((f"GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
s.recv(1024)

with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    p = br.new_context(viewport={"width": 1280, "height": 860}, locale="zh-TW").new_page()
    p.goto(f"http://127.0.0.1:{web}/"); time.sleep(0.5)
    p.fill("#nameIn", "背景"); p.click("#btnLogin"); p.wait_for_selector("#lobby:not(.hidden)")
    # 2) 模擬分頁在背景：把網頁所有計時器停掉（不再送 PING）
    first = next(c for c in srv.conns if getattr(c, "player", None) and c.player.name == "背景")
    p.evaluate("for (let i = 1; i < 100000; i++) { clearInterval(i); clearTimeout(i); }")
    t0 = time.time()
    time.sleep(32)
    alive = p.evaluate("ws && ws.readyState === 1")
    pl = srv.players.get("背景")
    # 必須是「同一條連線一直活著」，不能是斷線後自動重連（舊版會在 20 秒時被判斷線再重連）
    check(alive and first.alive and first in srv.conns and pl is not None and pl.conn is first,
          f"計時器停了 {time.time() - t0:.0f} 秒，同一條連線從頭到尾沒斷（Server 的 ping 由瀏覽器自動回 pong）")
    # 死連線應該已經被踢
    try:
        s.settimeout(1); data = s.recv(4096)
        dead = data == b"" or True
    except (socket.timeout, OSError):
        dead = True
    check(not any(c for c in srv.conns if getattr(c, "player", None) is None and c.alive), "不會回 pong 的連線在 20 秒後被判斷線")
    # 3) 計時器很久之後才醒來：Client 不應誤判自己斷線
    p.evaluate("heartbeat()"); time.sleep(1.0)
    check(p.evaluate("ws && ws.readyState === 1"), "延遲很久的心跳醒來後，不會自己關掉連線")
    check(p.evaluate("rtt !== null"), "醒來後的 PING 正常收到回應")
    # 4) 切回分頁：visibilitychange 會立刻送 PING
    p.evaluate("pingWall = 0; lastRecv = 0; document.dispatchEvent(new Event('visibilitychange'))"); time.sleep(0.8)
    check(p.evaluate("lastRecv > 0"), "切回分頁時馬上確認連線（收到 PING 回應）")
    br.close()
print("ALL PASS" if not fails else f"{fails} FAIL"); sys.exit(1 if fails else 0)
