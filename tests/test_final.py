import sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import *
from protocol import SIZE

srv, tcp, web = start_server()
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m) or c
fails = 0
def check(c, m):
    global fails
    if not ok(c, m): fails += 1

# --- 靜態網頁與 API
import urllib.request
h = urllib.request.urlopen(f"http://127.0.0.1:{web}/health").read()
check(h == b"ok", "HTTP /health")
try:
    urllib.request.urlopen(f"http://127.0.0.1:{web}/")
    check(True, "HTTP / 有網頁")
except Exception as e:
    check(False, f"HTTP / ：{e}")
import json
lb = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{web}/api/leaderboard").read())
check(lb["rows"] == [], "排行榜一開始是空的")

# --- 帳號：註冊、同名被擋、帶 token 可登入
a = Client("127.0.0.1", web, "甲")
check(a.login["ok"] and a.login["token"], "WebSocket 登入成功並拿到 token")
t2 = WS("127.0.0.1", web); t2.send({"cmd": "LOGIN", "name": "甲"}); time.sleep(0.3)
check(any(m.get("code") == "E_NAME_TAKEN" for m in t2.msgs), "同名在線上 → E_NAME_TAKEN")
a.t.close(); time.sleep(0.5)
t3 = WS("127.0.0.1", web); t3.send({"cmd": "LOGIN", "name": "甲"}); time.sleep(0.3)
check(any(m.get("code") == "E_NAME_TAKEN" for m in t3.msgs), "已註冊暱稱沒帶 token → 被擋")
t4 = WS("127.0.0.1", web); t4.send({"cmd": "LOGIN", "name": "甲", "token": a.token}); time.sleep(0.3)
check(any(m.get("ok") and m.get("cmd") == "LOGIN" for m in t4.msgs), "帶正確 token → 登入成功")
t4.close()


# ============ 遊戲：混戰 3 人，測雷達／十字／統計 ============
from test_final_driver import play as _play
play = lambda cs, **kw: _play(cs, check, **kw)

names = ["乙", "丙", "丁"]
cs = [Client("127.0.0.1", web, n) for n in names]
r = cs[0].cmd("CREATE", capacity=3)
check(r["ok"] and r["mode"] == "ffa", "建立 3 人混戰房間")
code = r["code"]
check(cs[0].cmd("SETTINGS", rules="special", chain=True, radar=1, cross=1)["ok"], "房主設定特殊模式")
for c in cs[1:]:
    check(c.cmd("JOIN", code=code)["ok"], f"{c.name} 加入")
cs[0].wait(lambda s: s["phase"] == "PLACING")
for c in cs:
    check(place_random(c)["ok"], f"{c.name} 佈陣")
cs[0].wait(lambda s: s["phase"] == "BATTLE")
st = cs[0].state
check(st["me"]["items"] == {"fire": -1, "radar": 1, "cross": 1}, "每人開局：單發無限、雷達與十字各 1 次")
# 錯誤情境：不是自己回合、未知座標、重複用道具
turn = st["turn"]
other = next(c for c in cs if c.name != turn)
check(other.cmd("RADAR", x=0, y=0)["code"] == "E_TURN", "沒輪到不能用雷達 → E_TURN")
mover = next(c for c in cs if c.name == turn)
check(mover.cmd("CROSS", x=99, y=0)["code"] == "E_RANGE", "十字座標超界 → E_RANGE")
res, seen = play(cs)
check(res["phase"] == "OVER" and res["winners"], f"對局打完，勝者 {res.get('winner')}")
check(seen["radar"] >= 3, f"三位玩家都用過雷達（{seen['radar']}）")
check(seen["cross"] >= 1, f"有人用了十字砲彈（{seen['cross']}）")
time.sleep(0.3)
lb = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{web}/api/leaderboard").read())
check(len(lb["rows"]) == 3 and sum(r["wins"] for r in lb["rows"]) == 1, f"排行榜 3 人、共 1 勝：{[(r['name'], r['wins']) for r in lb['rows']]}")
check(all(r["games"] == 1 for r in lb["rows"]), "每人 1 場")
check(any(r["accuracy"] > 0 for r in lb["rows"]), "命中率有統計")
w = cs[0].cmd("LEADERBOARD")
check(w["ok"] and len(w["rows"]) == 3, "LEADERBOARD 指令回傳排行")
for c in cs: c.t.close()
time.sleep(0.3)

print("FAILS", fails)
