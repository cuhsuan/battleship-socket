"""海戰棋 機器人 Client

機器人是一個「真正的 Client」：它也用 TCP 連到 Server、送一樣的 JSON 指令，
所以 Server 對它和對真人一視同仁。自動佈陣、自動開火（先隨機搜尋，打中後沿周圍追擊）。

  python bot.py                          自動搜尋 Server 並快速配對
  python bot.py --host 192.168.1.20 --join 1234
  python bot.py --create 3               建立 3 人房
  python bot.py --watch 1234             觀戰（終端機文字轉播）
房主在遊戲畫面按「＋ 加入機器人」時，Server 會在背景直接呼叫 run_bot()。
"""
import argparse
import json
import random
import socket
import sys
import threading
import time

from protocol import (BOT_PREFIX, DEFAULT_PORT, FLEET, HEARTBEAT, SIZE, LineReader, discover, random_name,
                      random_fleet, send_msg)

SHIP_LEN = {n: L for n, L in FLEET.values()}            # 中文船名 → 長度（SHOT 擊沉時帶的是中文名）


def remaining_ships(sunk_lens):
    """還沒被擊沉的船長度清單"""
    lens = sorted((L for _, L in FLEET.values()), reverse=True)
    for L in sunk_lens:
        if L in lens:
            lens.remove(L)
    return lens


def radar_cells(x, y):
    return [(a, b) for a in (x - 1, x, x + 1) for b in (y - 1, y, y + 1) if 0 <= a < SIZE and 0 <= b < SIZE]


def heat_map(shots, remaining, radar=()):
    """機率密度：把每艘還沒沉的船所有可能的擺法都列出來，數每一格被蓋到幾次。
    蓋到已命中格的擺法加重計分，所以打中後會自然沿著直線追擊。"""
    state = {(x, y): v for x, y, v in shots}
    hits = {c for c, v in state.items() if v == "hit"}
    likely = set()
    for rx, ry, n in radar:                              # 雷達結果：0 格 = 那 9 格都沒船；有船 = 那附近加分
        for c in radar_cells(rx, ry):
            if n == 0:
                state.setdefault(c, "miss")
            else:
                likely.add(c)
    heat = [[0] * SIZE for _ in range(SIZE)]
    for L in remaining:
        for d in ("H", "V"):
            for x in range(SIZE - (L - 1 if d == "H" else 0)):
                for y in range(SIZE - (L - 1 if d == "V" else 0)):
                    cells = [(x + i, y) if d == "H" else (x, y + i) for i in range(L)]
                    if any(state.get(c) in ("miss", "sunk") for c in cells):
                        continue                        # 這個擺法碰到沒中或已沉的格子，不可能
                    w = (1 + 40 * sum(c in hits for c in cells)) * (1 + sum(c in likely for c in cells))
                    for c in cells:
                        if c not in state:
                            heat[c[0]][c[1]] += w
    return heat


def choose_target(shots, remaining=None, radar=()):
    heat = heat_map(shots, remaining or remaining_ships([]), radar)
    tried = {(x, y) for x, y, _ in shots}
    free = [(x, y) for x in range(SIZE) for y in range(SIZE) if (x, y) not in tried]
    return max(free, key=lambda c: (heat[c[0]][c[1]], random.random()))


def choose_cross(shots, remaining=None, radar=()):
    """十字砲彈：挑「中心＋上下左右」五格加起來機率最高的中心"""
    heat = heat_map(shots, remaining or remaining_ships([]), radar)
    tried = {(x, y) for x, y, _ in shots}

    def score(c):
        x, y = c
        return sum(heat[a][b] for a, b in ((x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                   if 0 <= a < SIZE and 0 <= b < SIZE)
    free = [(x, y) for x in range(SIZE) for y in range(SIZE) if (x, y) not in tried]
    return max(free, key=lambda c: (score(c), random.random()))


def choose_radar(shots, remaining=None, radar=()):
    """雷達：掃「還沒打過、機率最高」的 3×3 區域，掃過的中心不重複"""
    heat = heat_map(shots, remaining or remaining_ships([]), radar)
    tried = {(x, y) for x, y, _ in shots}
    done = {(x, y) for x, y, _ in radar}

    def score(c):
        return sum(heat[a][b] for a, b in radar_cells(*c) if (a, b) not in tried)
    cand = [(x, y) for x in range(1, SIZE - 1) for y in range(1, SIZE - 1) if (x, y) not in done]
    return max(cand, key=lambda c: (score(c), random.random()))


def run_bot(host, port, name, join="", create=0, watch="", delay=1.2, rematch=False,
            quiet=False, auto_leave=False):
    say = (lambda *a: None) if quiet else print
    try:
        sock = socket.create_connection((host, port), timeout=5)
    except OSError as e:
        say("連線失敗：", e)
        return
    sock.settimeout(None)
    lock = threading.Lock()

    def send(msg):
        with lock:
            send_msg(sock, msg)

    def pinger():
        while True:
            time.sleep(HEARTBEAT)
            try:
                send({"cmd": "PING"})
            except OSError:
                return
    threading.Thread(target=pinger, daemon=True).start()

    reader = LineReader(sock)
    send({"cmd": "LOGIN", "name": name})
    joined = False
    fired_turn = None
    sunk = {}                                            # 目標玩家 → 已被擊沉的船長度
    radars = {}                                          # 目標玩家 → [(x, y, 掃到幾格)]
    last_radar = False
    try:
        while True:
            lines = reader.read_lines()
            if lines is None:
                say("Server 關閉連線")
                return
            for line in lines:
                m = json.loads(line)
                ev = m.get("event")
                if m.get("cmd") == "LOGIN" and not m.get("ok"):
                    say("登入失敗：", m.get("msg"))
                    return
                if ev == "LOBBY":
                    if joined:
                        if auto_leave:
                            return                     # 已經離開房間，機器人結束
                        continue
                    if m.get("matching"):
                        continue
                    joined = True
                    if watch:
                        send({"cmd": "JOIN", "code": watch, "spectate": True})
                    elif join:
                        send({"cmd": "JOIN", "code": join})
                    elif create:
                        send({"cmd": "CREATE", "capacity": create})
                    else:
                        send({"cmd": "MATCH"})
                elif ev == "SHOT":
                    tag = {"miss": "未命中", "hit": "命中", "sunk": f"擊沉 {m.get('ship')}"}[m["result"]]
                    say(f"  {m['by']} → {m['target']} {m['at']}：{tag}")
                    if m["result"] == "sunk" and m.get("ship") in SHIP_LEN:
                        sunk.setdefault(m["target"], []).append(SHIP_LEN[m["ship"]])
                    if m["result"] == "sunk" and random.random() < 0.6:
                        if m["by"] == name:
                            send({"cmd": "EMOTE", "kind": random.choice(["cool", "tongue", "laugh"])})
                        elif m["target"] == name:
                            send({"cmd": "EMOTE", "kind": random.choice(["cry", "angry"])})
                elif ev in ("BATTLE_START", "GAME_OVER", "LEFT", "OFFLINE", "TIMEOUT", "REMATCH", "ELIMINATED"):
                    say(f"[{ev}] {m.get('msg') or m.get('winner', '')} {m.get('reason', '')}")
                    if ev == "GAME_OVER":
                        if m.get("winner") == name:
                            send({"cmd": "EMOTE", "kind": "gg"})
                        if rematch:
                            time.sleep(1.5)
                            send({"cmd": "REMATCH"})
                elif ev == "RADAR":
                    radars.setdefault(m["target"], []).append((m["x"], m["y"], m["count"]))
                elif ev == "CHAT":
                    say(f"  💬 {m['from']}：{m['text']}")
                elif ev == "STATE":
                    if m.get("role") != "player":
                        continue
                    humans = [b for b in m["boards"] if not b["name"].startswith(BOT_PREFIX) and not b["left"]]
                    if auto_leave and not humans:
                        send({"cmd": "LEAVE"})              # 房裡沒有真人了，機器人自己離開
                        continue
                    if m["phase"] == "PLACING" and not m["me"]["ready"]:
                        time.sleep(0.4)
                        send({"cmd": "PLACE", "ships": random_fleet()})
                    elif m["phase"] == "BATTLE" and m.get("turn") == name and not m.get("paused"):
                        key = m.get("turn_no")
                        if fired_turn != key:
                            fired_turn = key
                            time.sleep(delay * random.uniform(0.7, 1.3))
                            tgt = next((b for b in m["boards"] if b["name"] == m.get("turn_target")), None)
                            if tgt is None:
                                continue
                            shots = tgt["incoming"]
                            rem = remaining_ships(sunk.get(tgt["name"], []))
                            items = (m.get("me") or {}).get("items") or {}
                            fire_n, cross_n = items.get("fire", -1), items.get("cross", 0)
                            radar_n = items.get("radar", 0)
                            hunting = any(v == "hit" for _, _, v in shots)        # 有打中還沒沉的船
                            rd = radars.get(tgt["name"], [])
                            # 雷達：還在找船、上一回合沒用過雷達時才用（用雷達會用掉這一回合）
                            if radar_n != 0 and not hunting and not last_radar:
                                last_radar = True
                                x, y = choose_radar(shots, rem, rd)
                                send({"cmd": "RADAR", "target": tgt["name"], "x": x, "y": y})
                                continue
                            last_radar = False
                            # 十字砲彈：單發用完一定用；無限就每次用；有限就留在「還在找船」時用
                            use_cross = cross_n != 0 and (fire_n == 0 or cross_n == -1 or not hunting)
                            x, y = choose_cross(shots, rem, rd) if use_cross else choose_target(shots, rem, rd)
                            send({"cmd": "CROSS" if use_cross else "FIRE", "target": tgt["name"], "x": x, "y": y})
                    elif m["phase"] == "OVER" and rematch and name not in m.get("rematch", []) and m.get("winner"):
                        pass
                    elif m["phase"] == "WAITING":
                        say(f"[{name}] 在房間 {m['code']} 等待其他玩家")
                elif m.get("ok") is False and m.get("cmd") in ("FIRE", "CROSS", "RADAR"):
                    fired_turn = None                       # 開火被拒（例如剛好暫停）：下次收到狀態再試一次
                    say("錯誤：", m.get("code"), m.get("msg"))
                elif m.get("ok") is False and m.get("code") != "E_COOLDOWN":
                    say("錯誤：", m.get("code"), m.get("msg"))
    except (OSError, ValueError):
        return
    finally:
        try:
            sock.close()
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="auto", help="Server IP；auto = 用 UDP 廣播自動尋找")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--name", default="")
    ap.add_argument("--join", default="")
    ap.add_argument("--create", type=int, default=0, help="建立 N 人房間（2~4）")
    ap.add_argument("--watch", default="", help="以觀戰者身分進入房間")
    ap.add_argument("--delay", type=float, default=1.2, help="每次開火前思考秒數")
    ap.add_argument("--rematch", action="store_true")
    a = ap.parse_args()
    if a.host == "auto":
        found = discover()
        if not found:
            print("區網內找不到 Server，請用 --host 指定 IP")
            sys.exit(1)
        a.host, a.port = found[0]["ip"], found[0]["port"]
        print(f"自動找到 Server：{found[0]['name']} {a.host}:{a.port}")
    name = a.name or BOT_PREFIX + random_name()[-2:] + str(random.randint(1, 99))
    print(f"[{name}] 連線到 {a.host}:{a.port}")
    run_bot(a.host, a.port, name, a.join, a.create, a.watch, a.delay, a.rematch)


if __name__ == "__main__":
    main()
