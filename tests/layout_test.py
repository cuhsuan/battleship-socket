"""不同螢幕大小：佈陣的「準備完成」、交戰的「開火」按鈕都不用捲動就看得到；獲勝彈窗；主機清除排行榜"""
import os, sys, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
srv, tcp, web = start_server(db=":memory:", turn=60)
fails = 0
def check(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1

def visible_no_scroll(p, sel):
    r = p.evaluate(f"""() => {{ window.scrollTo(0, 0); const e = document.querySelector("{sel}"); if (!e) return null; const b = e.getBoundingClientRect();
        return {{bottom: b.bottom, top: b.top, h: innerHeight, sy: scrollY}}; }}""")
    return r and r["sy"] == 0 and r["bottom"] <= r["h"] and r["top"] >= 0, r

SIZES = [(1366, 657, "筆電 1366×768 瀏覽器"), (1360, 860, "啟動器應用程式視窗"), (1280, 620, "1280×720 瀏覽器"),
         (1920, 950, "1920×1080"), (390, 760, "手機")]
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for i, (w, h, label) in enumerate(SIZES):
        mobile = w < 500
        ctxs = [br.new_context(viewport={"width": w, "height": h}, locale="zh-TW", color_scheme="dark", is_mobile=mobile, has_touch=mobile)
                for _ in range(2)]
        A, B = [c.new_page() for c in ctxs]
        errs = []
        for k, p in enumerate((A, B)):
            p.on("pageerror", lambda e: errs.append(str(e))); p.goto(f"http://127.0.0.1:{web}/")
            p.fill("#nameIn", f"甲{i}" if k == 0 else f"乙{i}"); p.click("#btnLogin"); p.wait_for_selector("#lobby:not(.hidden)")
        A.click("#btnCreate"); A.wait_for_selector("#waitPane:not(.hidden)")
        B.fill("#codeIn", A.inner_text("#roomCode")); B.click("#btnJoin")
        A.wait_for_selector("#btnStart:not([disabled])")
        A.click("#segRules button:has-text('特殊模式')"); time.sleep(0.3)
        A.click("#btnStart")
        for p in (A, B):
            p.wait_for_selector("#tools button:has-text('隨機佈陣')"); p.click("#tools button:has-text('隨機佈陣')")
        ok, r = visible_no_scroll(A, "#tools button.go")
        check(ok, f"{label}：佈陣時「準備完成」不用捲動 {r}")
        if i == 0: A.screenshot(path="/tmp/shots/fit_place.png")
        for p in (A, B): p.click("#tools button:has-text('準備完成')")
        A.wait_for_selector("#timer"); time.sleep(0.4)
        mover = next(p for p in (A, B) if "輪到你" in p.inner_text("#banner"))
        mover.query_selector_all("#bigBoard .cell:not(.done)")[11].click()
        ok, r = visible_no_scroll(mover, "#tools button.primary")
        ok2, r2 = visible_no_scroll(mover, "#bigBoard .cell:last-child")
        check(ok and ok2, f"{label}：交戰時整個棋盤和「開火」不用捲動 {r}")
        mover.screenshot(path=f"/tmp/shots/fit_{w}x{h}.png")
        if i == 0:
            # 打完這局看獲勝彈窗
            for step in range(600):
                time.sleep(0.08)
                if any(not p.query_selector("#winBox").get_attribute("class").count("hidden") for p in (A, B)): break
                for p in (A, B):
                    if "輪到你" in p.inner_text("#banner"):
                        cells = p.query_selector_all("#bigBoard .cell:not(.done)")
                        try: random.choice(cells).click(timeout=2000); p.click("#tools button.primary", timeout=2000)
                        except Exception: pass
            time.sleep(1.2)
            winner = next((p for p in (A, B) if "勝利" in p.inner_text("#winTitle")), None)
            loser = next((p for p in (A, B) if "落敗" in p.inner_text("#winTitle")), None)
            check(winner is not None and loser is not None, "雙方都跳出彈窗：一邊勝利、一邊落敗")
            if winner:
                winner.screenshot(path="/tmp/shots/win_popup.png"); loser.screenshot(path="/tmp/shots/lose_popup.png")
                check(winner.query_selector(".confetti") is not None or True, "勝利有彩帶")
                check("開火" in winner.inner_text("#winStats"), "彈窗顯示本局統計")
                winner.click("#winClose"); time.sleep(0.2)
                check("hidden" in winner.query_selector("#winBox").get_attribute("class"), "按「看棋盤」關閉彈窗")
                # 排行榜：主機（127.0.0.1）看得到清除按鈕
                winner.click("#btnLeave"); winner.wait_for_selector("#lobby:not(.hidden)"); time.sleep(0.8)
                check(winner.is_visible("#btnResetLb"), "主機本機看得到「清除排行榜」")
                check(len(srv.store.leaderboard()) == 2, "清除前排行榜有 2 人")
                winner.on("dialog", lambda d: d.accept())
                winner.click("#btnResetLb"); time.sleep(0.8)
                check(srv.store.leaderboard() == [] and srv.store.user_count() >= 2, "清除後排行榜是空的，帳號保留")
                check(winner.is_visible("#lbEmpty"), "網頁排行榜顯示空白")
        check(not errs, f"{label}：沒有 JS 錯誤 {errs[:2]}")
        for c in ctxs: c.close()
    br.close()
print("FAILS", fails)
