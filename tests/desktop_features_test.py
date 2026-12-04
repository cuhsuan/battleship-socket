"""原本桌面版才有的功能，在網頁介面上：封包監看、Server 日誌（主機本機）、砲彈飛行後才揭曉結果"""
import os, sys, time, random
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
    pages, errs = [], []
    for n in ("甲", "乙"):
        p = br.new_context(viewport={"width": 1280, "height": 900}, locale="zh-TW", color_scheme="dark").new_page()
        p.on("pageerror", lambda e: errs.append(str(e))); p.goto(f"http://127.0.0.1:{web}/")
        p.fill("#nameIn", n); p.click("#btnLogin"); p.wait_for_selector("#lobby:not(.hidden)"); pages.append(p)
    A, B = pages
    A.click("#btnPackets"); time.sleep(1.5)
    pk = A.inner_text("#pktLog"); sl = A.inner_text("#srvLog")
    check('→ {"cmd":"LOGIN"' in pk and "••••••" in pk and A.evaluate("!document.getElementById('pktLog').textContent.match(/token\":\"[0-9a-f]{8}/)"), "封包監看列出 LOGIN，憑證已遮住")
    check("[AUTH]" in sl, "主機本機看得到 Server 日誌")
    A.click("#btnCreate"); A.wait_for_selector("#waitPane:not(.hidden)")
    code = A.inner_text("#roomCode"); B.fill("#codeIn", code); B.click("#btnJoin")
    A.wait_for_selector("#btnStart:not([disabled])"); A.click("#btnStart")
    for p in pages: p.wait_for_selector("#tools button:has-text('隨機佈陣')"); p.click("#tools button:has-text('隨機佈陣')"); p.click("#tools button:has-text('準備完成')")
    A.wait_for_selector("#timer"); time.sleep(0.5)
    mover = next(p for p in pages if "輪到你" in p.inner_text("#banner"))
    check(mover.is_visible("#cannon"), "交戰時顯示自己的砲台")
    cell = mover.query_selector_all("#bigBoard .cell:not(.done)")[37]
    cell.click(); mover.click("#tools button.primary")
    time.sleep(0.2)
    check(mover.query_selector(".shell") is not None, "砲彈飛行中")
    check("done" not in (cell.get_attribute("class") or ""), "砲彈落地前不顯示結果")
    mover.screenshot(path="/tmp/shots/flight.png")
    time.sleep(0.6)
    check("done" in (cell.get_attribute("class") or ""), "落地後揭曉結果")
    check(any(x in A.inner_text("#srvLog") for x in ("[FIRE]",)), "Server 日誌出現開火紀錄")
    A.screenshot(path="/tmp/shots/drawer.png")
    check(not errs, f"沒有 JS 錯誤 {errs[:3]}")
    br.close()
print("FAILS", fails)
