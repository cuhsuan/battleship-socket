"""英文介面＋淺色主題：完整打一局，檢查畫面上沒有殘留中文；再切回中文、深色"""
import os, sys, time, re, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright

OUT = "/tmp/shots"; os.makedirs(OUT, exist_ok=True)
srv, tcp, web = start_server(db=":memory:", turn=60)
URL = f"http://127.0.0.1:{web}/"
CJK = re.compile(r"[一-鿿]")
fails = 0
def check(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1
def cjk_left(p):
    txt = p.evaluate("""() => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let out = [];
      while (w.nextNode()) { const n = w.currentNode, e = n.parentElement;
        if (!e || e.closest('.hidden') || !e.offsetParent && getComputedStyle(e).position !== 'fixed') continue;
        if (n.textContent.trim()) out.push(n.textContent.trim()); } return out; }""")
    return [t for t in txt if CJK.search(t) and t not in ("中文",)]

with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    pages, errs = [], []
    for i in range(2):
        ctx = br.new_context(viewport={"width": 1280, "height": 860})
        ctx.add_init_script("if(!localStorage.getItem('bs_lang')){localStorage.setItem('bs_lang','en');localStorage.setItem('bs_theme','light')}")
        p = ctx.new_page(); p.on("pageerror", lambda e: errs.append(str(e))); p.goto(URL); pages.append(p)
    A, B = pages
    check(A.evaluate("document.documentElement.dataset.theme") == "light", "淺色主題已套用")
    check(A.inner_text("#btnLogin") == "Enter" and A.inner_text("#btnLang") == "中文", "登入畫面是英文")
    check(not cjk_left(A), f"登入畫面沒有中文 {cjk_left(A)}")
    A.screenshot(path=f"{OUT}/en_login.png")
    A.fill("#nameIn", "Alice"); A.click("#btnLogin"); B.fill("#nameIn", "Bob"); B.click("#btnLogin")
    A.wait_for_selector("#lobby:not(.hidden)"); B.wait_for_selector("#lobby:not(.hidden)")
    check(not cjk_left(A), f"大廳沒有中文 {cjk_left(A)}")
    A.click("#btnCreate"); A.wait_for_selector("#waitPane:not(.hidden)")
    code = A.inner_text("#roomCode")
    B.fill("#codeIn", code); B.click("#btnJoin")
    A.wait_for_selector("#btnStart:not([disabled])")
    A.click("#segRules button:has-text('Special')"); A.wait_for_selector("#specialRows:not(.hidden)"); time.sleep(0.4)
    check(not cjk_left(A), f"等待／設定畫面沒有中文 {cjk_left(A)}")
    A.screenshot(path=f"{OUT}/en_wait.png")
    A.click("#btnStart")
    for p in pages: p.wait_for_selector("#tools button:has-text('Random')"); p.click("#tools button:has-text('Random')")
    check(not cjk_left(A), f"佈陣畫面沒有中文 {cjk_left(A)}")
    for p in pages: p.click("#tools button:has-text('Ready')")
    A.wait_for_selector("#timer"); time.sleep(0.4)
    for step in range(500):
        time.sleep(0.1)
        if any("Game over" in p.inner_text("#banner") or "You win" in p.inner_text("#banner") for p in pages): break
        for p in pages:
            if "Your turn" in p.inner_text("#banner"):
                cells = p.query_selector_all("#bigBoard .cell:not(.done)")
                if cells:
                    try:
                        random.choice(cells).click(timeout=2000); p.click("#tools button.primary", timeout=2000)
                    except Exception: pass
        if step == 20:
            A.screenshot(path=f"{OUT}/en_battle.png"); left = cjk_left(A)
            check(not left, f"交戰畫面沒有中文 {left[:5]}")
    time.sleep(1.5)
    check(any("VICTORY" in p.inner_text("#winTitle") for p in pages), "英文獲勝彈窗")
    for p in pages:
        if p.is_visible("#winBox"): p.click("#winClose")
    left = cjk_left(A) + cjk_left(B)
    check(not left, f"結束畫面（含戰況紀錄）沒有中文 {left[:5]}")
    A.screenshot(path=f"{OUT}/en_over.png")
    # 切回中文＋深色
    A.click("#btnLang"); A.click("#btnTheme"); time.sleep(0.3)
    check(A.inner_text("#btnLeave") == "離開房間" and A.evaluate("document.documentElement.dataset.theme") == "dark", "切回中文與深色")
    A.screenshot(path=f"{OUT}/zh_over_dark.png")
    A.reload(); A.wait_for_selector("#btnLang")
    check(A.inner_text("#btnLang") == "EN" and A.evaluate("document.documentElement.dataset.theme") == "dark", "重新整理後保留選擇")
    check(not errs, f"沒有 JS 錯誤 {errs[:3]}")
    br.close()
print("FAILS", fails)
