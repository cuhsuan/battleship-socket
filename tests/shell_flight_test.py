"""砲彈從砲管尖端射出、落在目標格中央（iPad、捲動、封包面板、手機）；viewport 禁止縮放"""
import sys, time
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
srv, tcp, web = start_server(db=":memory:", turn=90)
SAMPLER = """(idx) => new Promise(res => {
  const samples = []; const cell = document.querySelectorAll('#bigBoard .cell')[idx];
  const stop = performance.now() + 900;
  const tick = () => { const s = document.querySelector('#boardWrap .shell');
    if (s) { const r = s.getBoundingClientRect(); samples.push([r.left + r.width/2, r.top + r.height/2]); }
    if (performance.now() < stop) requestAnimationFrame(tick);
    else { const c = cell.getBoundingClientRect(), b = document.getElementById('barrel').getBoundingClientRect();
      res({n: samples.length, first: samples[0], last: samples[samples.length-1], cell: [c.left + c.width/2, c.top + c.height/2],
           barrelTop: [b.left + b.width/2, b.top]}); } };
  requestAnimationFrame(tick); })"""
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    cases = [("iPad 橫向", 1180, 820, False, False), ("iPad 直向＋捲動", 820, 1180, True, False), ("筆電＋封包面板", 1366, 760, False, True), ("手機", 390, 760, True, False)]
    for lab, w, h, scroll, drawer in cases:
        m = w < 900
        A = br.new_context(viewport={"width": w, "height": h}, locale="zh-TW", is_mobile=m, has_touch=m).new_page()
        A.goto(f"http://127.0.0.1:{web}/"); A.fill("#nameIn", f"S{w}"); A.click("#btnLogin"); A.wait_for_selector("#lobby:not(.hidden)")
        A.click("#btnCreate"); A.wait_for_selector("#btnBot:not([disabled])"); A.click("#btnBot")
        A.wait_for_selector("#btnStart:not([disabled])", timeout=10000); A.click("#btnStart")
        A.wait_for_selector("#tools button:has-text('隨機佈陣')"); A.click("#tools button:has-text('隨機佈陣')"); A.click("#tools button:has-text('準備完成')")
        A.wait_for_selector("#timer", timeout=10000)
        for _ in range(60):
            if "輪到你" in A.inner_text("#banner"): break
            time.sleep(0.3)
        if drawer: A.click("#btnPackets"); time.sleep(0.3)
        if scroll: A.evaluate("scrollTo(0, 120)")
        idx = 7  # G1
        A.evaluate(f"document.querySelectorAll('#bigBoard .cell')[{idx}].click()")
        A.evaluate("([src, idx]) => { window.__p = (eval(src))(idx); }", [SAMPLER, idx])
        A.evaluate("document.querySelector('#tools button.primary').click()")
        r = A.evaluate("window.__p")
        if not r["n"]:
            print("FAIL", lab, "沒有看到砲彈", r); A.context.close(); continue
        de = ((r["last"][0] - r["cell"][0]) ** 2 + (r["last"][1] - r["cell"][1]) ** 2) ** .5
        ds = ((r["first"][0] - r["barrelTop"][0]) ** 2 + (r["first"][1] - r["barrelTop"][1]) ** 2) ** .5
        print("PASS" if de < 10 and ds < 16 else "FAIL", f"{lab}：起點離砲管尖端 {ds:.1f}px，終點離目標格中心 {de:.1f}px（{r['n']} 格畫面）")
        if lab.startswith("iPad 橫"):
            A.evaluate(f"document.querySelectorAll('#bigBoard .cell')[{idx+30}].click()")
        meta = A.evaluate("document.querySelector('meta[name=viewport]').content")
        if lab == "手機": print("PASS" if "user-scalable=no" in meta else "FAIL", "viewport 禁止縮放：", meta)
        A.context.close()
    br.close()
