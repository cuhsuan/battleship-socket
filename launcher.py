"""海戰棋 桌面版啟動器

雙擊「開始遊戲」會打開這個小視窗：
  ① 區網中的 Server：用 UDP 廣播自動搜尋（瀏覽器做不到 UDP，所以由這支程式負責）
  ② 我當主機：在這台電腦開 Server（TCP 9100＋網頁 8080）
  ③ 手動輸入 IP
選好之後，用 Edge／Chrome 的「應用程式視窗」（沒有網址列，看起來像一般桌面程式）打開遊戲介面。
遊戲介面和網頁版是同一份（web/index.html），所以兩邊長得一樣、功能一樣。

舊版的 tkinter 遊戲畫面還在：python client_gui.py
"""
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser

from protocol import DEFAULT_PORT, cloud_announce, cloud_lookup, discover

WEB_PORT = 8080
BG, PANEL, PANEL2, LINE, TEXT, DIM = "#04101a", "#0b1c2b", "#10283c", "#1b3b55", "#d7e6f2", "#7e98ad"
TEAL, AMBER, RED = "#2dd4bf", "#fbbf24", "#ff6b5b"
APP_DIR = os.path.join(os.path.expanduser("~"), ".battleship_app")     # 應用程式視窗用的獨立瀏覽器設定資料夾


def find_browser():
    """找 Edge 或 Chrome（Windows 一定有 Edge）。找不到就回傳 None，改用預設瀏覽器開一般分頁"""
    env = os.environ.get("BATTLESHIP_BROWSER")
    if env:
        return env
    cands = []
    if sys.platform.startswith("win"):
        for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands += [os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                          os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")]
    elif sys.platform == "darwin":
        cands += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    else:
        cands += [shutil.which(n) or "" for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    return next((c for c in cands if c and os.path.exists(c)), None)


def open_app_window(url):
    """用應用程式視窗打開遊戲；失敗就開一般瀏覽器分頁"""
    exe = find_browser()
    if exe:
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={APP_DIR}", "--window-size=1360,900",
                              "--no-first-run", "--no-default-browser-check"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "app"
        except OSError:
            pass
    webbrowser.open(url)
    return "tab"


class Launcher:
    def __init__(self, root):
        self.root = root
        self.hosting = None
        self.my_ips = set()
        self.inbox = queue.Queue()
        self.servers = []
        root.title("海戰棋 BATTLESHIP")
        root.configure(bg=BG)
        root.geometry("760x520")
        root.minsize(640, 460)
        f = "Microsoft JhengHei UI" if sys.platform.startswith("win") else ("PingFang TC" if sys.platform == "darwin" else "Noto Sans CJK TC")
        self.f = {"h1": (f, 22, "bold"), "h2": (f, 13, "bold"), "b": (f, 11), "bb": (f, 11, "bold"), "s": (f, 9), "m": ("Consolas", 10)}

        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=20, pady=(16, 6))
        tk.Label(top, text="海戰棋", font=self.f["h1"], fg=TEXT, bg=BG).pack(side="left")
        tk.Label(top, text="  BATTLESHIP · 桌面版", font=self.f["s"], fg=TEAL, bg=BG).pack(side="left", pady=(10, 0))
        self.status = tk.Label(top, text="", font=self.f["s"], fg=DIM, bg=BG)
        self.status.pack(side="right")

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=6)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        # ① 自動搜尋
        left = self.card(body, "① 區網中的 Server", "UDP 廣播自動搜尋，點一下就進入遊戲")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.list = tk.Frame(left, bg=PANEL)
        self.list.pack(fill="both", expand=True)
        self.empty = tk.Label(self.list, text="搜尋中…", font=self.f["s"], fg=DIM, bg=PANEL, anchor="w")
        self.empty.pack(fill="x")

        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        # ② 我當主機
        c2 = self.card(right, "② 我當主機", "在這台電腦開 Server，其他人自動搜尋就看得到")
        c2.pack(fill="x")
        self.btn_host = self.button(c2, "★ 開 Server 並進入", self.host, AMBER, "#1a1200")
        self.btn_host.pack(fill="x")
        self.host_info = tk.Label(c2, text="", font=self.f["s"], fg=TEAL, bg=PANEL, justify="left", anchor="w", wraplength=260)
        self.host_info.pack(fill="x", pady=(8, 0))
        # ③ 手動輸入
        c3 = self.card(right, "③ 手動輸入 IP／雲端網址", "輸入 IP（網頁 Port 預設 8080），或貼上雲端網址 https://…")
        c3.pack(fill="x", pady=(10, 0))
        row = tk.Frame(c3, bg=PANEL)
        row.pack(fill="x")
        self.e_ip = tk.Entry(row, font=self.f["m"], bg="#071722", fg=TEXT, insertbackground=TEXT, relief="flat",
                             highlightthickness=1, highlightbackground=LINE, highlightcolor=TEAL)
        self.e_ip.pack(side="left", fill="x", expand=True, ipady=5)
        tk.Label(row, text=":", fg=DIM, bg=PANEL).pack(side="left")
        self.e_port = tk.Entry(row, width=6, font=self.f["m"], bg="#071722", fg=TEXT, insertbackground=TEXT, relief="flat",
                               highlightthickness=1, highlightbackground=LINE, highlightcolor=TEAL)
        self.e_port.insert(0, str(WEB_PORT))
        self.e_port.pack(side="left", ipady=5)
        self.e_ip.bind("<Return>", lambda e: self.manual())
        self.button(c3, "連線", self.manual, "#38bdf8", "#04110e").pack(fill="x", pady=(8, 0))

        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", padx=20, pady=(4, 12))
        tk.Label(foot, text="遊戲會用 Edge／Chrome 的應用程式視窗打開；再按一次就能多開一個視窗，一台電腦測兩位玩家。",
                 font=self.f["s"], fg=DIM, bg=BG, wraplength=560, justify="left").pack(side="left", fill="x", expand=True)
        rb = tk.Label(foot, text="清除排行榜", font=self.f["s"], bg="#3a1d1d", fg="#ffb4aa", padx=10, pady=5, cursor="hand2")
        rb.pack(side="right")
        rb.bind("<Button-1>", lambda e: self.reset_leaderboard())

        self.cloud_found = []
        threading.Thread(target=self.search_loop, daemon=True).start()
        threading.Thread(target=self.cloud_loop, daemon=True).start()
        root.after(200, self.pump)
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ---------------------------------------------------------------- 小元件
    def card(self, parent, title, desc):
        c = tk.Frame(parent, bg=PANEL, padx=16, pady=12, highlightthickness=1, highlightbackground=LINE)
        tk.Label(c, text=title, font=self.f["h2"], fg=TEXT, bg=PANEL, anchor="w").pack(fill="x")
        tk.Label(c, text=desc, font=self.f["s"], fg=DIM, bg=PANEL, anchor="w", justify="left", wraplength=320).pack(fill="x", pady=(2, 10))
        return c

    def button(self, parent, text, cmd, bg=PANEL2, fg=TEXT):
        b = tk.Label(parent, text=text, font=self.f["bb"], bg=bg, fg=fg, padx=10, pady=8, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        return b

    # ---------------------------------------------------------------- 自動搜尋
    def search_loop(self):
        while True:
            try:
                found = discover(1.0)
            except OSError:
                found = []
            have = {(f["ip"], f.get("web_port")) for f in found}
            found += [c for c in self.cloud_found if (c["ip"], c.get("web_port")) not in have]   # 廣播找不到的，用雲端協尋補上
            self.inbox.put(("servers", found))
            time.sleep(1.5)

    def cloud_loop(self):
        """雲端協尋：手機熱點、學校 Wi-Fi 擋廣播時，問雲端「同一個網路裡有誰開了主機」"""
        while True:
            try:
                self.cloud_found = [c for c in cloud_lookup() if not (self.hosting and c["ip"] in self.my_ips)]
            except Exception:
                self.cloud_found = []
            time.sleep(4)

    def announce_loop(self, s, ips):
        """當主機時：每 20 秒把自己的區網 IP 登記到雲端（只有同一個熱點／網路的人查得到）"""
        import uuid
        hid = uuid.uuid4().hex[:12]
        while self.hosting is s:
            try:
                with s.lock:
                    players = sum(1 for q in s.players.values() if q.online)
                    rooms = len(s.rooms)
                cloud_announce(hid, ips, WEB_PORT, s.name, players, rooms)
            except Exception:
                pass
            time.sleep(20)

    def pump(self):
        try:
            while True:
                kind, data = self.inbox.get_nowait()
                if kind == "servers":
                    self.show_servers(data)
        except queue.Empty:
            pass
        self.root.after(200, self.pump)

    def show_servers(self, found):
        sig = [(s["ip"], s.get("port"), s.get("web_port"), s.get("players"), s.get("rooms")) for s in found]
        if sig == getattr(self, "_sig", None):
            return
        self._sig = sig
        for w in self.list.winfo_children():
            w.destroy()
        if not found:
            from protocol import primary_ipv4
            me = primary_ipv4() or "?"
            tk.Label(self.list, text="還沒找到 Server…（區網廣播＋雲端協尋同時在找）\n請確認大家連同一個 Wi-Fi／熱點，或自己當主機。\n\n"
                                     "主機剛開的話，雲端協尋最多要等 20 秒；雲端在睡覺時第一次會更久。\n"
                                     "這時請主機看他畫面「② 我當主機」下面的 IP，輸入到右邊「③」就能連。\n"
                                     f"（你這台的 IP：{me}）",
                     font=self.f["s"], fg=DIM, bg=PANEL, anchor="w", justify="left", wraplength=560).pack(fill="x")
            return
        for s in found:
            web = s.get("web_port") or WEB_PORT
            item = tk.Frame(self.list, bg=PANEL2, padx=12, pady=8, cursor="hand2", highlightthickness=1, highlightbackground=LINE)
            item.pack(fill="x", pady=(0, 6))
            t1 = tk.Label(item, text=f"● {s.get('name', '?')}", font=self.f["bb"], fg=TEAL, bg=PANEL2, anchor="w")
            t1.pack(fill="x")
            no_web = s.get("web_port") is None and "web_port" in s
            via = "　·　雲端協尋" if s.get("via") == "cloud" else ""
            t2 = tk.Label(item, text=f"{s['ip']}:{web}　·　線上 {s.get('players', 0)} 人　·　{s.get('rooms', 0)} 個房間{via}"
                                     + ("　（舊版 Server，沒有開網頁版）" if no_web else ""),
                          font=self.f["m"], fg=DIM, bg=PANEL2, anchor="w")
            t2.pack(fill="x")
            for w in (item, t1, t2):
                w.bind("<Button-1>", lambda e, ip=s["ip"], p=web: self.go(ip, p))
                w.bind("<Enter>", lambda e, it=item: it.config(highlightbackground=TEAL))
                w.bind("<Leave>", lambda e, it=item: it.config(highlightbackground=LINE))

    # ---------------------------------------------------------------- 動作
    def go(self, ip, port):
        how = open_app_window(f"http://{ip}:{port}/")
        self.status.config(text=f"已打開 http://{ip}:{port}/" + ("（應用程式視窗）" if how == "app" else "（瀏覽器分頁）"), fg=TEAL)

    def manual(self):
        ip = self.e_ip.get().strip()
        if ip.startswith(("http://", "https://")):           # 雲端網址（例如 https://xxx.onrender.com）直接打開
            how = open_app_window(ip)
            self.status.config(text=f"已打開 {ip}" + ("（應用程式視窗）" if how == "app" else "（瀏覽器分頁）"), fg=TEAL)
            return
        try:
            port = int(self.e_port.get())
        except ValueError:
            port = WEB_PORT
        if not ip:
            self.status.config(text="請輸入 IP", fg=RED)
            return
        self.go(ip, port)

    def host(self):
        if not self.hosting:
            import server as srvmod
            from web import WebServer  # noqa: F401  確認網頁模組在
            srvmod.setup_logging("battleship_server.log")
            s = srvmod.Server(30, 30)
            try:
                s.start("0.0.0.0", DEFAULT_PORT, WEB_PORT)
            except OSError as e:
                self.host_info.config(text=f"無法開 Server：{e}\n（可能已經有 Server 在跑，直接從左邊搜尋列表點它即可）", fg=RED)
                return
            if not getattr(s, "web", None):
                self.host_info.config(text=f"網頁 Port {WEB_PORT} 被占用，無法開遊戲介面", fg=RED)
                return
            self.hosting = s
            ips = srvmod.local_ips()
            self.my_ips = set(ips)
            threading.Thread(target=self.announce_loop, args=(s, ips), daemon=True).start()
            self.btn_host.config(text="★ 主機運作中：再開一個遊戲視窗")
            self.host_info.config(text=f"其他人：自動搜尋，搜尋不到就在「③」輸入 {ips[0]}\n或瀏覽器開 http://{ips[0]}:{WEB_PORT}/\n"
                                       f"（遊戲裡右上角「分享」有 QR Code）\n關掉這個視窗，Server 就會停止。", fg=TEAL)
        self.go("localhost", WEB_PORT)

    def reset_leaderboard(self):
        """清除這台電腦 Server 的排行榜（battleship.db 裡的對局紀錄；帳號保留）"""
        from tkinter import messagebox
        if not messagebox.askyesno("清除排行榜", "確定要清除這台電腦的排行榜嗎？\n所有對局紀錄都會刪除（帳號保留），無法復原。"):
            return
        try:
            if self.hosting:
                n = self.hosting.store.clear_leaderboard()
            else:
                import db as dbmod
                n = dbmod.Store(os.environ.get("BATTLESHIP_DB", "battleship.db")).clear_leaderboard()
        except Exception as e:                      # 例如資料庫檔案被鎖住
            self.status.config(text=f"清除失敗：{e}", fg=RED)
            return
        self.status.config(text=f"已清除排行榜（刪除 {n} 局紀錄）", fg=TEAL)

    def close(self):
        if self.hosting:
            from tkinter import messagebox
            if not messagebox.askyesno("關閉 Server？", "你是主機，關閉這個視窗會讓所有人斷線。確定要關閉嗎？"):
                return
        self.root.destroy()


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))     # 和 Server 用同一個 battleship.db
    root = tk.Tk()
    Launcher(root)
    root.mainloop()


if __name__ == "__main__":
    main()
