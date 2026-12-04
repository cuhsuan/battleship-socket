import time
from helpers import *
from protocol import SIZE

def play(clients, check, use_items=True, limit=1500):
    """每位玩家輪到時：第一次用雷達，第二次用十字，其餘一格一格打；回傳事件統計"""
    seen = {"radar": 0, "cross": 0, "shots": 0}
    used = {c.name: set() for c in clients}
    tried = {c.name: {} for c in clients}
    for _ in range(limit):
        for c in clients:
            c.drain()
        st = clients[0].state
        if st["phase"] == "OVER":
            return st, seen
        turn = st.get("turn")
        c = next(x for x in clients if x.name == turn) if turn else None
        if not c or not c.state or c.state.get("turn") != c.name:
            time.sleep(0.02); continue
        tgt = c.state["my_target"]
        board = next(b for b in c.state["boards"] if b["name"] == tgt)
        done = {(x, y) for x, y, _ in board["incoming"]}
        free = [(x, y) for y in range(SIZE) for x in range(SIZE) if (x, y) not in done]
        x, y = free[0] if len(done) % 2 == 0 else free[len(free) // 2]
        if use_items and "radar" not in used[c.name]:
            used[c.name].add("radar")
            r = c.cmd("RADAR", target=tgt, x=x, y=y); check(r["ok"], f"{c.name} 雷達回報 {r.get('count')}") if seen["radar"] == 0 else None
            seen["radar"] += 1
        elif use_items and "cross" not in used[c.name]:
            used[c.name].add("cross")
            r = c.cmd("CROSS", target=tgt, x=x, y=y)
            if not r["ok"]:
                r = c.cmd("FIRE", target=tgt, x=x, y=y)
            else:
                seen["cross"] += 1
        else:
            r = c.cmd("FIRE", target=tgt, x=x, y=y)
            if not r["ok"]:
                # 例如重複格，換下一格
                tried[c.name][(x, y)] = 1
                r = c.cmd("FIRE", target=tgt, x=free[-1][0], y=free[-1][1])
        for cc in clients: cc.drain()
    raise RuntimeError("打不完")

