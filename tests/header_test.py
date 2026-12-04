"""各種寬度下標題列不會把整頁撐寬、標題不會被擠成直排"""
import sys, time
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
srv, tcp, web = start_server(db=":memory:", turn=60)
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for w in (1280, 1000, 900, 750, 600, 390, 320):
        p = br.new_context(viewport={"width": w, "height": 800}, locale="zh-TW").new_page()
        p.goto(f"http://127.0.0.1:{web}/"); p.fill("#nameIn", f"H{w}"); p.click("#btnLogin"); p.wait_for_selector("#lobby:not(.hidden)")
        p.click("#btnCreate"); p.wait_for_selector("#waitPane:not(.hidden)"); time.sleep(0.3)
        r = p.evaluate("""() => { const l = document.querySelector('header .logo').getBoundingClientRect();
            return {over: document.documentElement.scrollWidth - innerWidth, logoH: Math.round(l.height), hdr: Math.round(document.querySelector('header').getBoundingClientRect().height)} }""")
        ok = r["over"] <= 0 and r["logoH"] < 40
        print("PASS" if ok else "FAIL", w, r)
        if w == 750: p.screenshot(path="/tmp/h750.png", clip={"x": 0, "y": 0, "width": 750, "height": 300})
        p.context.close()
    br.close()
