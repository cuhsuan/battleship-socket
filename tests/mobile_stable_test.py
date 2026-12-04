"""手機：對戰中輪替、選格子、網址列伸縮（視窗高度小幅變動）時，棋盤大小保持不變"""
import os, sys, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
srv, tcp, web = start_server(db=":memory:", turn=60)
fails = 0
def check(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for (w, h, special) in [(390, 760, True), (390, 760, False), (430, 860, True), (820, 1100, True)]:
        ctx = br.new_context(viewport={"width": w, "height": h}, locale="zh-TW", is_mobile=True, has_touch=True)
        A = ctx.new_page()
        A.goto(f"http://127.0.0.1:{web}/"); A.fill("#nameIn", f"M{w}{int(special)}"); A.click("#btnLogin"); A.wait_for_selector("#lobby:not(.hidden)")
        A.click("#btnCreate"); A.wait_for_selector("#waitPane:not(.hidden)")
        if special:
            A.click("#segRules button:has-text('特殊模式')"); time.sleep(0.3)
        A.click("#btnBot"); A.wait_for_selector("#btnStart:not([disabled])", timeout=10000); A.click("#btnStart")
        A.wait_for_selector("#tools button:has-text('隨機佈陣')"); A.click("#tools button:has-text('隨機佈陣')"); A.click("#tools button:has-text('準備完成')")
        A.wait_for_selector("#timer", timeout=10000)
        widths = set()
        wid = lambda: round(A.evaluate("document.getElementById('boardWrap').getBoundingClientRect().width"))
        for step in range(40):
            time.sleep(0.25)
            widths.add(wid())
            if "輪到你" in A.inner_text("#banner"):
                cells = A.query_selector_all("#bigBoard .cell:not(.done)")
                random.choice(cells).click(timeout=2000); widths.add(wid())
                A.click("#tools button.primary", timeout=2000); widths.add(wid())
            if step == 15:   # 模擬手機網址列收起／展開：高度變動 70px
                A.set_viewport_size({"width": w, "height": h - 70}); time.sleep(0.3); widths.add(wid())
                A.set_viewport_size({"width": w, "height": h}); time.sleep(0.3); widths.add(wid())
        check(len(widths) == 1, f"{w}×{h}{' 特殊模式' if special else ''}：棋盤寬度 {sorted(widths)}")
        check(max(widths) <= w, f"{w}×{h}：棋盤不比螢幕寬")
        check(A.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{w}×{h}：整頁沒有被撐寬")
        ok_fire = A.evaluate("""() => { scrollTo(0,0); const b = document.querySelector('#tools button.primary').getBoundingClientRect(); return b.bottom <= innerHeight; }""")
        check(ok_fire, f"{w}×{h}：開火按鈕不用捲動")
        if w == 390 and special: A.screenshot(path="/tmp/mobile_stable.png")
        ctx.close()
    br.close()
print("FAILS", fails)
