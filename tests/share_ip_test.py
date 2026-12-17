"""主機有多張網卡時，分享視窗列出所有 IP，點了會換 QR Code 與網址；只有一個 IP 時不顯示"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
import server
from playwright.sync_api import sync_playwright
fails = 0
def check(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1
srv, tcp, web = start_server()
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for ips in (["192.168.43.20", "172.20.80.1"], ["192.168.43.20"]):
        server.local_ips = lambda ips=ips: list(ips)
        p = br.new_context(viewport={"width": 1280, "height": 900}, locale="zh-TW").new_page()
        errs = []; p.on("pageerror", lambda e: errs.append(str(e)))
        p.goto(f"http://127.0.0.1:{web}/"); time.sleep(0.5)
        p.fill("#nameIn", f"分享{len(ips)}"); p.click("#btnLogin"); p.wait_for_selector("#lobby:not(.hidden)")
        p.click("#btnShare"); time.sleep(0.3)
        url = p.input_value("#shareUrl")
        check(url == f"http://192.168.43.20:{web}/", f"{len(ips)} 個 IP：預設用第一個 {url}")
        chips = p.query_selector_all("#ipPick button")
        if len(ips) > 1:
            check(len(chips) == 2 and p.is_visible("#ipPick"), "列出 2 個 IP 讓主機選")
            qr1 = p.evaluate("document.getElementById('qrCanvas').toDataURL()")
            chips[1].click(); time.sleep(0.2)
            check(p.input_value("#shareUrl") == f"http://172.20.80.1:{web}/", "點第二個 IP，網址跟著換")
            check(p.evaluate("document.getElementById('qrCanvas').toDataURL()") != qr1, "QR Code 也跟著換")
            p.click("#btnShareClose"); p.click("#btnShare"); time.sleep(0.2)
            check(p.input_value("#shareUrl") == f"http://172.20.80.1:{web}/", "關掉再開，記得剛才選的 IP")
        else:
            check(not p.is_visible("#ipPick"), "只有 1 個 IP 時不顯示選擇")
        check(not errs, f"沒有 JS 錯誤 {errs}")
        p.context.close()
    br.close()
print("ALL PASS" if not fails else f"{fails} FAIL"); sys.exit(1 if fails else 0)
