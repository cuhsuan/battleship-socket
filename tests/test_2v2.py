import sys, os, time, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import *
from test_final_driver import play

fails = 0
def check(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m)
    if not c: fails += 1

db = os.path.join(tempfile.mkdtemp(), "t.db")
srv, tcp, web = start_server(db=db)
cs = [Client("127.0.0.1", web, n) for n in ["子", "丑", "寅", "卯"]]
r = cs[0].cmd("CREATE", mode="2v2", capacity=2)
check(r["ok"] and r["mode"] == "2v2", "建立 2v2 房間（capacity 參數被忽略，固定 4 人）")
code = r["code"]
cs[0].cmd("SETTINGS", rules="special")
check(cs[0].cmd("START")["code"] == "E_NOT_ENOUGH", "只有 1 人時房主不能開始")
for c in cs[1:]:
    check(c.cmd("JOIN", code=code)["ok"], f"{c.name} 加入")
cs[0].wait(lambda s: s["phase"] == "PLACING")
teams = {b["name"]: b["team"] for b in cs[0].state["boards"]}
check(sorted(teams.values()) == [0, 0, 1, 1], f"分成兩隊各 2 人：{teams}")
for c in cs:
    place_random(c)
cs[0].wait(lambda s: s["phase"] == "BATTLE")
cyc = cs[0].state["cycle"]
check(all(teams[cyc[i]] != teams[cyc[(i + 1) % 4]] for i in range(4)), f"抽籤圈兩隊交錯：{cyc}")
for c in cs:
    c.drain()
    check(teams[c.state["my_target"]] != teams[c.name], f"{c.name} 的目標是對手隊伍的 {c.state['my_target']}")
res, seen = play(cs, check=check)
w = set(res["winners"])
check(res["phase"] == "OVER" and len(w) == 2 and len({teams[n] for n in w}) == 1, f"勝方是同一隊的兩人：{w}")
time.sleep(0.3)
lb = srv.store.leaderboard(10)
check(sum(r["wins"] for r in lb) == 2 and len(lb) == 4, f"資料庫：4 人、2 勝 {[(r['name'], r['wins']) for r in lb]}")
# 再來一局：重新分隊
for c in cs: c.cmd("REMATCH")
cs[0].wait(lambda s: s["phase"] == "PLACING")
check(True, "全員同意後重新佈陣")

# ---- Server 重啟後資料還在
for c in cs: c.t.close()
srv.store.db.close()
import db as dbmod
st2 = dbmod.Store(db)
check(len(st2.leaderboard(10)) == 4 and st2.user_count() == 4, "重新開啟資料庫：帳號與戰績都還在")
print("FAILS", fails)
