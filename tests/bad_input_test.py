"""錯誤資料不會斷線：Infinity／NaN／超大數字、船 id 型別混雜、各種欄位型別錯誤都回錯誤碼；
日誌不會印出 token"""
import io, json, logging, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import *
from protocol import random_fleet
fails = 0
def check(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1

srv, tcp, web = start_server(db=":memory:", turn=60)
buf = io.StringIO()
lg = logging.getLogger("battleship")
lg.addHandler(logging.StreamHandler(buf)); lg.setLevel(logging.INFO)

A, B = Client("127.0.0.1", web, "甲"), Client("127.0.0.1", web, "乙")

def raw(c, text, cmd):
    """送一段原始文字（json.dumps 做不出來的 Infinity 等），等回應"""
    p = text.encode()
    key = os.urandom(4); n = len(p)
    head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big"))
    c.t.s.sendall(head + key + bytes(x ^ key[i % 4] for i, x in enumerate(p)))
    end = time.time() + 3
    while time.time() < end:
        for m in c.drain():
            if "ok" in m:
                return m
        time.sleep(0.02)
    return None

code = A.cmd("CREATE", capacity=2)["code"]
B.cmd("JOIN", code=code)
check(raw(A, '{"cmd":"CREATE","capacity":Infinity}', "CREATE")["code"] == "E_BAD_REQUEST", "capacity=Infinity → E_BAD_REQUEST")
check(raw(A, '{"cmd":"CREATE","capacity":1e999}', "CREATE")["ok"] is False, "capacity=1e999 → 錯誤碼")
check(A.cmd("CREATE", capacity=[1])["ok"] is False, "capacity 是陣列 → 錯誤碼")
A.cmd("START"); A.wait(lambda s: s["phase"] == "PLACING")
bad = random_fleet(); bad[0]["id"] = 1
check(A.cmd("PLACE", ships=bad)["code"] == "E_PLACE", "船 id 混了數字 → E_PLACE")
check(A.cmd("PLACE", ships=[1, 2, 3, 4, 5])["ok"] is False, "ships 裡不是物件 → 錯誤碼")
bad = json.dumps({"cmd": "PLACE", "ships": random_fleet()}).replace('"x": ', '"x": 1e999', 1)
bad = bad.replace('1e999', '1e999, "_": ', 1)
check(raw(A, bad, "PLACE")["code"] == "E_PLACE", "船座標 1e999 → E_PLACE")
A.cmd("PLACE", ships=random_fleet()); B.cmd("PLACE", ships=random_fleet())
A.wait(lambda s: s["phase"] == "BATTLE")
me = A if A.state["turn"] == "甲" else B
check(raw(me, '{"cmd":"FIRE","x":Infinity,"y":0}', "FIRE")["code"] == "E_BAD_REQUEST", "FIRE x=Infinity → E_BAD_REQUEST")
check(raw(me, '{"cmd":"FIRE","x":NaN,"y":0}', "FIRE")["code"] == "E_BAD_REQUEST", "FIRE x=NaN → E_BAD_REQUEST")
check(raw(me, '{"cmd":"FIRE","x":1e999,"y":0}', "FIRE")["code"] == "E_RANGE", "FIRE x=1e999 → E_RANGE")
check(me.cmd("FIRE", x={"a": 1}, y=0)["code"] == "E_RANGE", "FIRE x 是物件 → E_RANGE")
for cmd in ("RADAR", "CROSS", "CHAT", "KICK", "JOIN", "SETTINGS"):
    try:
        r = me.cmd(cmd, x=[1], y=None, text={"x": 1}, name=[1], code=[1], items={"fire": "a"})
        ok = r["ok"] is False or r["ok"] is True
    except TimeoutError:
        ok = False
    check(ok, f"{cmd} 帶亂七八糟的欄位 → 有回應（{r.get('code') if ok else '沒回應'}）")
time.sleep(0.3)
alive = A.cmd("PING")["ok"] and B.cmd("PING")["ok"]
check(alive, "兩個 Client 連線都還在")
r = me.cmd("FIRE", x=0, y=0)
check(r["ok"] or r["code"] in ("E_REPEAT",), "之後正常開火仍然可以")

# token 不會出現在日誌
tok = A.token
A.t.close(); time.sleep(0.5)
A2 = Client("127.0.0.1", web, "甲", token=tok)
check(A2.login.get("resumed"), "用 token 重連回原局")
time.sleep(0.3)
text = buf.getvalue()
check(tok not in text, "日誌裡沒有完整 token")
check('"token":"***"' in text or '"token": "***"' in text, "日誌把 token 換成 ***")
print("ALL PASS" if not fails else f"{fails} FAIL"); sys.exit(1 if fails else 0)
