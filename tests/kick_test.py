"""房主踢人：等待／佈陣／結束可踢，交戰中不行；被踢的人回大廳且不能再加入；機器人、觀戰者也能踢；網頁按鈕"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import *
from protocol import random_fleet
from playwright.sync_api import sync_playwright
fails = 0
def check(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1
srv, tcp, web = start_server(db=":memory:", turn=60)

A, B, C, D = [Client("127.0.0.1", web, n) for n in ("房主", "乙", "丙", "觀眾")]
code = A.cmd("CREATE", capacity=4)["code"]
B.cmd("JOIN", code=code); C.cmd("JOIN", code=code); D.cmd("JOIN", code=code, spectate=True)
check(B.cmd("KICK", name="丙")["code"] == "E_OWNER", "不是房主不能踢人")
check(A.cmd("KICK", name="房主")["code"] == "E_KICK", "不能踢自己")
check(A.cmd("KICK", name="不存在")["code"] == "E_KICK", "踢不存在的人 → E_KICK")
r = A.cmd("KICK", name="乙")
check(r["ok"], "等待中把乙踢出")
time.sleep(0.3); B.drain()
check(any(e.get("event") == "KICKED" for e in B.events), "乙收到 KICKED 通知")
check(srv.players["乙"].room is None, "乙回到大廳（Server 上已不在房間）")
check(B.cmd("JOIN", code=code)["code"] == "E_KICKED", "乙不能再加入（E_KICKED）")
check(B.cmd("JOIN", code=code, spectate=True)["code"] == "E_KICKED", "乙也不能用觀戰身分進來")
check(A.cmd("KICK", name="觀眾")["ok"], "觀戰者也能踢")
A.drain()
check([b["name"] for b in A.state["boards"]] == ["房主", "丙"] and A.state["spectators"] == [], f"房間剩下 {[b['name'] for b in A.state['boards']]}")
# 機器人
A.cmd("ADD_BOT"); time.sleep(1.5); A.drain()
bot = next(b["name"] for b in A.state["boards"] if b["bot"])
check(A.cmd("KICK", name=bot)["ok"], f"踢出機器人 {bot}")
time.sleep(1.0)
check(bot not in srv.players, "機器人被踢後自己斷線離開")
# 佈陣中踢人：剩 2 人以上維持佈陣；交戰中不能踢
A.cmd("ADD_BOT"); time.sleep(1.5)
A.cmd("START"); A.wait(lambda s: s["phase"] == "PLACING")
A.drain(); bot2 = next(b["name"] for b in A.state["boards"] if b["bot"])
check(A.cmd("KICK", name=bot2)["ok"], "佈陣中可以踢人")
A.wait(lambda s: s["phase"] in ("PLACING", "WAITING"))
check(A.state["phase"] == "PLACING" and len(A.state["boards"]) == 2, f"還有 2 人，維持佈陣（{A.state['phase']}）")
C.cmd("PLACE", ships=random_fleet()); A.cmd("PLACE", ships=random_fleet())
A.wait(lambda s: s["phase"] == "BATTLE")
check(A.cmd("KICK", name="丙")["code"] == "E_PHASE", "交戰中不能踢人（E_PHASE）")
for c in (A, B, C, D): c.t.close()
time.sleep(0.5)

# ---- 網頁：房主按「踢出」，對方回到大廳並看到提示
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    P = [br.new_context(viewport={"width": 1280, "height": 860}, locale="zh-TW").new_page() for _ in range(2)]
    errs = []
    for i, p in enumerate(P):
        p.on("pageerror", lambda e: errs.append(str(e)))
        p.goto(f"http://127.0.0.1:{web}/"); p.fill("#nameIn", ["頁房主", "頁乙"][i]); p.click("#btnLogin"); p.wait_for_selector("#lobby:not(.hidden)")
    H, G = P
    H.click("#btnCreate"); H.wait_for_selector("#waitPane:not(.hidden)")
    G.fill("#codeIn", H.inner_text("#roomCode")); G.click("#btnJoin"); G.wait_for_selector("#room:not(.hidden)")
    H.wait_for_selector("#plist .kick")
    check(H.query_selector_all("#plist .kick").__len__() == 1, "房主看到 1 個「踢出」（不會出現在自己旁邊）")
    check(G.query_selector("#plist .kick") is None, "非房主看不到「踢出」")
    H.screenshot(path="/tmp/kick_owner.png")
    H.on("dialog", lambda d: d.accept())
    H.click("#plist .kick"); G.wait_for_selector("#lobby:not(.hidden)", timeout=5000)
    time.sleep(0.3)
    check("移出房間" in G.inner_text("#toast"), "被踢的人看到提示：" + G.inner_text("#toast"))
    G.screenshot(path="/tmp/kick_target.png")
    check(not errs, f"沒有 JS 錯誤 {errs[:2]}")
    br.close()
print("FAILS", fails)
