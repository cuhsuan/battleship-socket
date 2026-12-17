"""雲端協尋：主機把區網 IP 登記到雲端，同一個對外 IP 的人查得到、別的網路查不到；查到後會試連，連不上的不列出"""
import http.client, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
fails = 0
def check(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1

cloud, _, cloud_web = start_server()          # 當作 Render
host, _, host_web = start_server()            # 當作熱點裡的主機
base = f"http://127.0.0.1:{cloud_web}"
from protocol import cloud_announce, cloud_lookup

def req(method, body=None, xff=None):
    c = http.client.HTTPConnection("127.0.0.1", cloud_web, timeout=3)
    h = {"Content-Type": "application/json"}
    if xff: h["X-Forwarded-For"] = xff
    c.request(method, "/api/lan", body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse(); d = r.read().decode(); c.close()
    return r.status, (json.loads(d) if d.startswith("{") else d)

check(cloud_lookup(base=base) == [], "還沒有人登記 → 空清單")
r = cloud_announce("h1", ["127.0.0.1"], host_web, "主機甲", 1, 0, base=base)
check(r and r.get("ok"), "主機登記成功")
found = cloud_lookup(base=base)
check(len(found) == 1 and found[0]["ip"] == "127.0.0.1" and found[0]["web_port"] == host_web and found[0]["via"] == "cloud",
      f"同一個對外 IP 查得到主機：{found}")
cloud_announce("h2", ["127.0.0.1"], 1, "已關閉的主機", base=base)
check(len(cloud_lookup(base=base)) == 1, "登記了但連不上的主機不會列出")
# 不同對外 IP 互相看不到
st, d = req("POST", {"id": "x", "ips": ["10.0.0.5"], "web_port": 8080, "name": "別人"}, xff="203.0.113.9")
check(st == 200, "另一個網路的主機登記")
st, d = req("GET", xff="203.0.113.9")
check([h["name"] for h in d["hosts"]] == ["別人"], f"那個網路只看到自己的主機：{[h['name'] for h in d['hosts']]}")
st, d = req("GET", xff="198.51.100.7")
check(d["hosts"] == [], "第三個網路什麼都看不到")
# 格式錯誤、數量上限
check(req("POST", {"id": "", "ips": []}, xff="198.51.100.7")[0] == 400, "缺 id／ips → 400")
check(req("POST", None, xff="198.51.100.7")[0] == 400, "沒有內容 → 400")
for i in range(8):
    req("POST", {"id": f"m{i}", "ips": ["10.0.0.1"], "web_port": 1}, xff="192.0.2.50")
check(req("POST", {"id": "m9", "ips": ["10.0.0.1"], "web_port": 1}, xff="192.0.2.50")[0] == 429, "同一網路最多登記 8 台")
# 60 秒過期
cloud.web.lan[("127.0.0.1", "h1")]["t"] -= 61
check(cloud_lookup(base=base) == [], "60 秒沒更新就消失")
print("ALL PASS" if not fails else f"{fails} FAIL"); sys.exit(1 if fails else 0)
