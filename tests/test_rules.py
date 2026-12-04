"""一般／特殊模式、輪流攻擊、房主設定道具數量"""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import *

fails = 0
def check(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1

srv, tcp, web = start_server()

def setup(names, **settings):
    cs = [Client("127.0.0.1", web, n) for n in names]
    r = cs[0].cmd("CREATE", capacity=2); code = r["code"]
    if settings:
        res = cs[0].cmd("SETTINGS", **settings)
        assert res["ok"], res
    cs[1].cmd("JOIN", code=code)
    cs[0].wait(lambda s: s["phase"] == "PLACING")
    ships = {}
    for c in cs:
        from protocol import random_fleet
        f = random_fleet(); c.cmd("PLACE", ships=f)
    cs[0].wait(lambda s: s["phase"] == "BATTLE")
    for c in cs: c.drain()
    return cs

def mover(cs):
    for c in cs: c.drain()
    t = cs[0].state["turn"]
    return next(c for c in cs if c.name == t), next(c for c in cs if c.name != t)

def ship_cell(c_target):
    with srv.lock:
        p = srv.players[c_target.name]
        for s in p.ships.values():
            for cell in s["cells"]:
                if cell not in p.incoming:
                    return cell

def empty_cell(c_target):
    with srv.lock:
        p = srv.players[c_target.name]
        occ = {cell for s in p.ships.values() for cell in s["cells"]}
        return next((x, y) for y in range(10) for x in range(10) if (x, y) not in occ and (x, y) not in p.incoming)

# ---- 一般模式（預設）
cs = setup(["一般甲", "一般乙"])
st = cs[0].state
check(st["settings"] == {"rules": "normal", "chain": True, "items": {"radar": 0, "cross": 0}}, f"預設一般模式 {st['settings']}")
m, o = mover(cs)
check(m.cmd("RADAR", x=0, y=0)["code"] == "E_ITEM", "一般模式用雷達 → E_ITEM")
check(m.cmd("CROSS", x=0, y=0)["code"] == "E_ITEM", "一般模式用十字 → E_ITEM")
x, y = ship_cell(o)
r = m.cmd("FIRE", x=x, y=y)
check(r["ok"] and r["again"], "一般模式命中可以繼續攻擊")
check(m.cmd("SETTINGS", rules="special")["code"] in ("E_PHASE", "E_OWNER"), "開戰後不能改設定")
for c in cs: c.t.close()
time.sleep(0.3)

# ---- 特殊模式＋輪流攻擊＋道具 2/0
cs = [Client("127.0.0.1", web, n) for n in ["特甲", "特乙"]]
r = cs[0].cmd("CREATE", capacity=2); code = r["code"]
cs[1].cmd("JOIN", code=code)
check(cs[1].cmd("SETTINGS", rules="special")["code"] == "E_OWNER", "非房主不能改設定")
check(cs[0].cmd("SETTINGS", radar=9)["code"] == "E_SETTINGS", "道具數量超過上限 → E_SETTINGS")
check(cs[0].cmd("SETTINGS", rules="weird")["code"] == "E_SETTINGS", "不存在的模式 → E_SETTINGS")
res = cs[0].cmd("SETTINGS", rules="special", chain=False, radar=2, cross=0)
check(res["ok"] and res["settings"] == {"rules": "special", "chain": False, "items": {"radar": 2, "cross": 0}}, "設定特殊模式、輪流攻擊、雷達 2、十字 0")
cs[1].drain()
check(cs[1].state["settings"]["items"]["radar"] == 2, "其他玩家看得到房主的設定")
check(any(e.get("event") == "SETTINGS" for e in cs[1].events), "設定變更有廣播給房間")
cs[0].wait(lambda s: s["phase"] == "PLACING")
from protocol import random_fleet
for c in cs: c.cmd("PLACE", ships=random_fleet())
cs[0].wait(lambda s: s["phase"] == "BATTLE")
for c in cs: c.drain()
check(cs[0].state["me"]["items"] == {"radar": 2, "cross": 0}, f"開戰時依設定發道具 {cs[0].state['me']['items']}")
m, o = mover(cs)
x, y = ship_cell(o)
r = m.cmd("FIRE", x=x, y=y)
check(r["ok"] and r["result"] != "miss" and not r["again"], "輪流攻擊：命中也要換人")
m2, o2 = mover(cs)
check(m2.name == o.name, "回合交給對手")
check(m2.cmd("CROSS", x=5, y=5)["code"] == "E_ITEM", "十字設定 0 個 → E_ITEM")
check(m2.cmd("RADAR", x=5, y=5)["ok"], "雷達第 1 次")
m3, _ = mover(cs)
x, y = empty_cell(_)
m3.cmd("FIRE", x=x, y=y)
m4, _ = mover(cs)
check(m4.name == m2.name and m4.cmd("RADAR", x=2, y=2)["ok"], "雷達第 2 次")
m5, _ = mover(cs); x, y = empty_cell(_); m5.cmd("FIRE", x=x, y=y)
m6, _ = mover(cs)
check(m6.cmd("RADAR", x=7, y=7)["code"] == "E_ITEM", "雷達第 3 次 → 已用完")

# ---- 道具無限制（-1）
cs2 = [Client("127.0.0.1", web, n) for n in ["無甲", "無乙"]]
r = cs2[0].cmd("CREATE", capacity=2); code = r["code"]
cs2[1].cmd("JOIN", code=code)
check(cs2[0].cmd("SETTINGS", cross=-2)["code"] == "E_SETTINGS", "-2 不是合法數量 → E_SETTINGS")
res = cs2[0].cmd("SETTINGS", rules="special", chain=False, radar=-1, cross=-1)
check(res["ok"] and res["settings"]["items"] == {"radar": -1, "cross": -1}, "設定雷達、十字都無限制")
cs2[0].wait(lambda s: s["phase"] == "PLACING")
for c in cs2: c.cmd("PLACE", ships=random_fleet())
cs2[0].wait(lambda s: s["phase"] == "BATTLE")
used = 0
for _ in range(10):
    m, o = mover(cs2)
    with srv.lock:
        p = srv.players[o.name]
        x, y = next((x, y) for y in range(10) for x in range(10) if (x, y) not in p.incoming)
    r = m.cmd("RADAR" if used % 2 == 0 else "CROSS", x=x, y=y)
    if not r["ok"]:
        break
    used += 1
for c in cs2: c.drain()
check(used == 10, f"無限制道具連用 10 次都成功（{used}）")
check(cs2[0].state["me"]["items"] == {"radar": -1, "cross": -1}, "用過之後仍是無限制")
print("FAILS", fails)
