"""iPad／筆電／手機：棋盤格子不超出棋盤、格子是正方形、整頁不會被撐寬"""
import sys, time
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
srv, tcp, web = start_server(db=":memory:", turn=60)
CHECK = """() => { scrollTo(0,0); const b = document.getElementById('bigBoard').getBoundingClientRect();
  const cs = [...document.querySelectorAll('#bigBoard .cell')].map(c => c.getBoundingClientRect());
  const last = cs[cs.length-1], first = cs[0];
  const th = [...document.querySelectorAll('#thumbs .board')].map(e => { const r = e.getBoundingClientRect(), p = e.parentElement.getBoundingClientRect();
     const c = [...e.querySelectorAll('.cell')].map(x => x.getBoundingClientRect()); return {inside: c[c.length-1].right <= r.right + 0.5 && r.right <= p.right + 0.5, sq: Math.abs(r.width - r.height) < 2}; });
  return {pageOverflow: document.documentElement.scrollWidth - innerWidth, cellsInside: last.right <= b.right + 0.5 && last.bottom <= b.bottom + 0.5,
          square: Math.abs(first.width - first.height) < 1.5, boardSquare: Math.abs(b.width - b.height) < 2, thumbs: th}; }"""
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for (w, h, lab) in [(1180, 820, "iPad 橫向"), (820, 1180, "iPad 直向"), (1366, 657, "筆電"), (390, 760, "手機")]:
        m = w < 900
        ctxs = [br.new_context(viewport={"width": w, "height": h}, locale="zh-TW", color_scheme="dark", is_mobile=m, has_touch=m) for _ in range(1)]
        A = ctxs[0].new_page()
        A.goto(f"http://127.0.0.1:{web}/"); A.fill("#nameIn", f"T{w}"); A.click("#btnLogin"); A.wait_for_selector("#lobby:not(.hidden)")
        A.click("#chk2v2"); A.click("#btnCreate"); A.wait_for_selector("#btnBot:not([disabled])")
        for _ in range(3):
            A.click("#btnBot"); time.sleep(1.2)
        A.wait_for_selector("#tools button:has-text('隨機佈陣')", timeout=15000); time.sleep(0.4)
        r = A.evaluate(CHECK)
        ok = r["pageOverflow"] <= 0 and r["cellsInside"] and r["square"] and r["boardSquare"] and all(t["inside"] and t["sq"] for t in r["thumbs"])
        print(("PASS" if ok else "FAIL"), lab, "佈陣", r)
        A.screenshot(path=f"/tmp/ipad_{w}x{h}.png")
        A.click("#tools button:has-text('隨機佈陣')"); A.click("#tools button:has-text('準備完成')"); A.wait_for_selector("#timer", timeout=15000); time.sleep(0.6)
        r = A.evaluate(CHECK)
        ok = r["pageOverflow"] <= 0 and r["cellsInside"] and r["square"] and all(t["inside"] and t["sq"] for t in r["thumbs"])
        print(("PASS" if ok else "FAIL"), lab, "交戰", {k: v for k, v in r.items() if k != "thumbs"}, "縮圖", len(r["thumbs"]))
        for c in ctxs: c.close()
    br.close()
