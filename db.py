"""海戰棋 資料保存（SQLite，Python 內建，不用另外安裝）

保存三種資料：
  users          暱稱與憑證（只存 token 的雜湊值，不存明碼）
  matches        每一局的結果（房號、模式、勝方、回合數）
  match_players  每位玩家在該局的成績（命中數、發射數、是否獲勝）
Server 重新啟動後，帳號與戰績都還在；排行榜由這些資料統計出來。
"""
import hashlib
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    name TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL,
    created REAL NOT NULL,
    last_login REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    room TEXT, mode TEXT, players TEXT, winners TEXT, reason TEXT, turns INTEGER
);
CREATE TABLE IF NOT EXISTS match_players (
    match_id INTEGER NOT NULL REFERENCES matches(id),
    name TEXT NOT NULL,
    won INTEGER NOT NULL,
    shots INTEGER NOT NULL,
    hits INTEGER NOT NULL,
    ships_left INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mp_name ON match_players(name);
"""


def hash_token(token):
    return hashlib.sha256(str(token).encode()).hexdigest()


class Store:
    def __init__(self, path="battleship.db"):
        self.path = path
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)     # 一個連線、用鎖保護，Server 的多條執行緒共用
        self.db.row_factory = sqlite3.Row
        with self.lock, self.db:
            self.db.executescript(SCHEMA)

    # ------------------------------------------------------------ 帳號
    def check_login(self, name, token):
        """回傳 'new'（沒註冊過）、'ok'（憑證正確）、'bad'（暱稱已被別人註冊）"""
        with self.lock:
            row = self.db.execute("SELECT token_hash FROM users WHERE name=?", (name,)).fetchone()
        if row is None:
            return "new"
        if token and hash_token(token) == row["token_hash"]:
            return "ok"
        return "bad"

    def register(self, name, token):
        now = time.time()
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO users(name, token_hash, created, last_login) VALUES (?,?,?,?)",
                            (name, hash_token(token), now, now))

    def touch(self, name):
        with self.lock, self.db:
            self.db.execute("UPDATE users SET last_login=? WHERE name=?", (time.time(), name))

    def user_count(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    # ------------------------------------------------------------ 戰績
    def record_match(self, room, mode, turns, rows, winners, reason):
        """rows: [{name, won, shots, hits, ships_left}]，只放真人（機器人不入榜）"""
        if not rows:
            return None
        with self.lock, self.db:
            cur = self.db.execute(
                "INSERT INTO matches(ts, room, mode, players, winners, reason, turns) VALUES (?,?,?,?,?,?,?)",
                (time.time(), room, mode, json.dumps([r["name"] for r in rows], ensure_ascii=False),
                 json.dumps(winners, ensure_ascii=False), reason, turns))
            mid = cur.lastrowid
            self.db.executemany(
                "INSERT INTO match_players(match_id, name, won, shots, hits, ships_left) VALUES (?,?,?,?,?,?)",
                [(mid, r["name"], int(r["won"]), r["shots"], r["hits"], r["ships_left"]) for r in rows])
        return mid

    def clear_leaderboard(self):
        """清除排行榜：刪掉所有對局紀錄，帳號（暱稱與憑證）保留。回傳刪掉幾局"""
        with self.lock, self.db:
            n = self.db.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
            self.db.execute("DELETE FROM match_players")
            self.db.execute("DELETE FROM matches")
        return n

    def leaderboard(self, limit=10):
        with self.lock:
            rs = self.db.execute(
                """SELECT name, COUNT(*) AS games, SUM(won) AS wins, SUM(shots) AS shots, SUM(hits) AS hits
                   FROM match_players GROUP BY name
                   ORDER BY wins DESC, (CAST(SUM(won) AS REAL) / COUNT(*)) DESC, games DESC, name
                   LIMIT ?""", (limit,)).fetchall()
        out = []
        for i, r in enumerate(rs, 1):
            shots = r["shots"] or 0
            out.append({"rank": i, "name": r["name"], "games": r["games"], "wins": r["wins"] or 0,
                        "win_rate": round(100.0 * (r["wins"] or 0) / r["games"]),
                        "accuracy": round(100.0 * (r["hits"] or 0) / shots) if shots else 0})
        return out

    def stats_of(self, name):
        with self.lock:
            r = self.db.execute(
                "SELECT COUNT(*) AS g, COALESCE(SUM(won),0) AS w, COALESCE(SUM(shots),0) AS s, COALESCE(SUM(hits),0) AS h "
                "FROM match_players WHERE name=?", (name,)).fetchone()
        return {"games": r["g"], "wins": r["w"], "accuracy": round(100.0 * r["h"] / r["s"]) if r["s"] else 0}

    def recent(self, limit=10):
        with self.lock:
            rs = self.db.execute("SELECT ts, room, mode, players, winners, turns FROM matches ORDER BY id DESC LIMIT ?",
                                 (limit,)).fetchall()
        return [{"time": time.strftime("%m/%d %H:%M", time.localtime(r["ts"])), "room": r["room"], "mode": r["mode"],
                 "players": json.loads(r["players"]), "winners": json.loads(r["winners"]), "turns": r["turns"]}
                for r in rs]
