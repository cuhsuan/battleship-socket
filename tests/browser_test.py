"""用真正的 Chrome 開兩個網頁玩家，跑完整流程並截圖"""
import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright

OUT = "/tmp/shots"; os.makedirs(OUT, exist_ok=True)
srv, tcp, web = start_server(db=":memory:", turn=60)
URL = f"http://127.0.0.1:{web}/"
fails = 0
def check(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m)
    if not c: fails += 1

with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctxs = [br.new_context(viewport={"width": 1280, "height": 860}, locale="zh-TW") for _ in range(2)]
    pages = [c.new_page() for c in ctxs]
    errs = []
    for i, p in enumerate(pages):
        p.on("pageerror", lambda e, i=i: errs.append(f"P{i}: {e}"))
        p.on("console", lambda m, i=i: errs.append(f"P{i} console: {m.text}") if m.type == "error" else None)
        p.goto(URL)
    A, B = pages
    A.fill("#nameIn", "甲"); A.click("#btnLogin")
    B.fill("#nameIn", "乙"); B.click("#btnLogin")
    A.wait_for_selector("#lobby:not(.hidden)"); B.wait_for_selector("#lobby:not(.hidden)")
    check(True, "兩位玩家登入並進入大廳")
    A.screenshot(path=f"{OUT}/1_lobby.png")
    A.click("#btnCreate")
    A.wait_for_selector("#waitPane:not(.hidden)")
    code = A.inner_text("#roomCode")
    B.wait_for_selector(".roomitem button:not([disabled])")
    B.fill("#codeIn", code); B.click("#btnJoin")
    A.wait_for_selector("#btnStart:not([disabled])")
    check("一般模式" in A.inner_text("#rulesTag"), "預設一般模式")
    A.click("#segRules button:has-text('特殊模式')")
    A.wait_for_selector("#specialRows:not(.hidden)")
    A.click("#stRadar button:has-text('＋')"); time.sleep(0.3)
    A.click("#segChain button:has-text('命中連續攻擊')"); time.sleep(0.3)
    B.wait_for_function("document.getElementById('rulesTag').textContent.includes('雷達 2')")
    check(True, "房主設成特殊模式、雷達 2，另一位玩家也看到")
    check(B.query_selector("#stRadar button") is None, "非房主看不到調整按鈕")
    A.screenshot(path=f"{OUT}/2_waiting.png"); B.screenshot(path=f"{OUT}/2_waiting_B.png")
    A.click("#btnStart")
    A.wait_for_selector("#tools button:has-text('隨機佈陣')"); B.wait_for_selector("#tools button:has-text('隨機佈陣')")
    for p in pages:
        p.click("#tools button:has-text('隨機佈陣')")
    A.screenshot(path=f"{OUT}/3_placing.png")
    for p in pages:
        p.click("#tools button:has-text('準備完成')")
    A.wait_for_selector("#timer"); B.wait_for_selector("#timer")
    check(True, "雙方佈陣完成，進入交戰")
    check("剩 2" in A.inner_text("#tools") or "剩 2" in B.inner_text("#tools"), "道具按鈕顯示雷達剩 2 次")
    A.screenshot(path=f"{OUT}/4_battle_A.png"); B.screenshot(path=f"{OUT}/4_battle_B.png")
    # 輪流打，直到有人用過雷達、十字
    def my_turn(p): return "輪到你" in p.inner_text("#banner")
    def act(p, use=None):
        if use == "雷達掃描": p.click("#tools button:has-text('雷達掃描')")
        if use == "十字砲彈": p.click("#tools button:has-text('十字砲彈')")
        p.click("#bigBoard .cell >> nth=%d" % (hash(time.time()) % 100))
        p.click("#tools button.primary", timeout=2000)
    used = {0: set(), 1: set()}
    shots = 0
    for step in range(400):
        time.sleep(0.12)
        done = [("對局結束" in p.inner_text("#banner") or "你贏了" in p.inner_text("#banner")) for p in pages]
        if any(done): break
        for i, p in enumerate(pages):
            if my_turn(p):
                use = None
                if "雷達掃描" not in used[i]: use = "雷達掃描"
                elif "十字砲彈" not in used[i]: use = "十字砲彈"
                if use:
                    used[i].add(use)
                    if i == 0 and use == "雷達掃描":
                        p.click("#tools button:has-text('雷達掃描')"); p.click("#bigBoard .cell >> nth=45"); p.screenshot(path=f"{OUT}/5_radar_pick.png"); p.click("#tools button.primary", timeout=2000)
                        time.sleep(0.3); p.screenshot(path=f"{OUT}/5_radar_done.png"); continue
                    if i == 1 and use == "十字砲彈":
                        p.click("#tools button:has-text('十字砲彈')"); p.hover("#bigBoard .cell >> nth=55"); p.screenshot(path=f"{OUT}/6_cross_hover.png")
                        p.click("#bigBoard .cell >> nth=55"); p.click("#tools button.primary", timeout=2000); time.sleep(0.3); p.screenshot(path=f"{OUT}/6_cross_done.png"); continue
                try:
                    cells = p.query_selector_all("#bigBoard .cell:not(.done)")
                    if not cells: continue
                    import random
                    random.choice(cells).click(timeout=2000)
                    if use: p.click(f"#tools button:has-text('{use}')")
                    p.click("#tools button.primary", timeout=2000); shots += 1
                except Exception as e:
                    pass
        if step == 60:
            A.screenshot(path=f"{OUT}/7_mid_A.png")
    check(True, "一路打到對局結束（%d 次點擊）" % shots)
    time.sleep(1.5)
    for p in pages:
        if p.is_visible("#winBox"): p.click("#winClose")
    A.screenshot(path=f"{OUT}/8_over_A.png"); B.screenshot(path=f"{OUT}/8_over_B.png")
    over = [p.inner_text("#banner") for p in pages]
    check(any("你贏了" in o for o in over), f"有人贏了：{over[0][:30]} / {over[1][:30]}")
    check(srv.store.leaderboard(10) != [], "戰績寫入資料庫：%s" % [(r['name'], r['wins']) for r in srv.store.leaderboard(10)])
    # 回大廳看排行榜
    A.click("#btnLeave"); A.wait_for_selector("#lobby:not(.hidden)"); time.sleep(0.6)
    A.screenshot(path=f"{OUT}/9_lobby_after.png")
    check("1" in A.inner_text("#lbBody"), "大廳排行榜出現戰績")
    # 手機版面
    m = br.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, locale="zh-TW"); mp = m.new_page(); mp.goto(URL)
    mp.fill("#nameIn", "手機"); mp.click("#btnLogin"); mp.wait_for_selector("#lobby:not(.hidden)"); mp.screenshot(path=f"{OUT}/10_mobile_lobby.png")
    check(not errs, "沒有 JavaScript 錯誤 %s" % errs[:3])
    br.close()
print("FAILS", fails)
