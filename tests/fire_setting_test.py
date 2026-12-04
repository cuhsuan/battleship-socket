"""特殊模式單發可設 0、單發與十字至少一個無限；單發用完預設十字砲彈"""
import sys, time
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
srv, tcp, web = start_server(db=":memory:", turn=60)
fails = 0
def check(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    A = br.new_context(viewport={"width": 1280, "height": 860}, locale="zh-TW", color_scheme="dark").new_page()
    errs = []; A.on("pageerror", lambda e: errs.append(str(e)))
    A.goto(f"http://127.0.0.1:{web}/"); A.fill("#nameIn", "房主"); A.click("#btnLogin"); A.wait_for_selector("#lobby:not(.hidden)")
    A.click("#btnCreate"); A.wait_for_selector("#waitPane:not(.hidden)")
    A.click("#segRules button:has-text('特殊模式')"); A.wait_for_selector("#specialRows:not(.hidden)"); time.sleep(0.3)
    check(A.inner_text("#stFire b") == "∞", "單發預設 ∞")
    check(A.is_disabled("#stFire button:has-text('−')"), "十字不是無限時，單發的 − 按不下去")
    for _ in range(3): A.click("#stCross button:has-text('＋')"); time.sleep(0.3)
    check(A.inner_text("#stCross b") == "∞", "十字調到 ∞")
    for _ in range(4): A.click("#stFire button:has-text('−')"); time.sleep(0.3)
    check(A.inner_text("#stFire b") == "0", "單發可以調到 0")
    check(A.is_disabled("#stCross button:has-text('−')"), "單發不是無限時，十字的 − 按不下去")
    check("單發 0" in A.inner_text("#rulesTag"), "標籤：" + A.inner_text("#rulesTag"))
    A.screenshot(path="/tmp/fire0_set.png", clip={"x": 0, "y": 60, "width": 900, "height": 340})
    A.click("#btnBot"); A.wait_for_selector("#btnStart:not([disabled])", timeout=10000); A.click("#btnStart")
    A.wait_for_selector("#tools button:has-text('隨機佈陣')"); A.click("#tools button:has-text('隨機佈陣')"); A.click("#tools button:has-text('準備完成')")
    A.wait_for_selector("#timer", timeout=10000)
    for _ in range(60):
        if "輪到你" in A.inner_text("#banner"): break
        time.sleep(0.3)
    t = A.inner_text("#tools")
    check("單發砲擊（剩 0）" in t and A.is_disabled("#tools button:has-text('單發砲擊')"), "單發按鈕顯示剩 0、不能按")
    check("十字砲彈（無限）" in t and "on" in (A.get_attribute("#tools button:has-text('十字砲彈')", "class") or ""), "預設選十字砲彈")
    A.query_selector_all("#bigBoard .cell:not(.done)")[44].click(); A.click("#tools button.primary"); time.sleep(1.2)
    log = A.inner_text("#log")
    check("發射十字砲彈" in log, "按開火就發射十字砲彈")
    A.screenshot(path="/tmp/fire0_battle.png")
    check(not errs, f"沒有 JS 錯誤 {errs[:2]}")
    br.close()
print("FAILS", fails)
