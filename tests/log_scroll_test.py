"""底部面板（封包監看、Server 日誌）內容很多時，面板高度固定、可以用滾輪往下捲"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
srv, tcp, web = start_server(db=":memory:", turn=60)
fails = 0
def check(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for w, h in ((1366, 768), (1280, 900), (1024, 700)):
        p = br.new_context(viewport={"width": w, "height": h}, locale="zh-TW").new_page()
        p.goto(f"http://127.0.0.1:{web}/")
        p.fill("#nameIn", f"捲{w}"); p.click("#btnLogin"); p.wait_for_selector("#lobby:not(.hidden)")
        p.click("#btnPackets"); time.sleep(1.2)
        # 產生大量日誌與封包：反覆要排行榜
        for i in range(60):
            p.evaluate("send({cmd:'LEADERBOARD'})")
        time.sleep(2.5)
        for pane in ("#srvLog", "#pktLog"):
            g = p.evaluate(f"""(() => {{ const el = document.querySelector('{pane}'), d = document.getElementById('drawer');
                const r = el.getBoundingClientRect(), dr = d.getBoundingClientRect();
                return {{sh: el.scrollHeight, ch: el.clientHeight, bottom: r.bottom, dbottom: dr.bottom, top: el.scrollTop}}; }})()""")
            check(g["sh"] > g["ch"] and g["bottom"] <= g["dbottom"] + 1,
                  f"{w}x{h} {pane}：內容 {g['sh']}px > 可視 {g['ch']}px，框沒有超出面板")
            box = p.query_selector(pane).bounding_box()
            p.evaluate(f"document.querySelector('{pane}').scrollTop = 0")
            p.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            p.mouse.wheel(0, 400); time.sleep(0.3)
            t = p.evaluate(f"document.querySelector('{pane}').scrollTop")
            check(t > 0, f"{w}x{h} {pane}：滾輪往下捲動（scrollTop={t}）")
        p.context.close()
    br.close()
print("ALL PASS" if not fails else f"{fails} FAIL"); sys.exit(1 if fails else 0)
