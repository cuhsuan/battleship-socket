"""一鍵開啟網頁版：啟動 Server（桌面版 TCP 9100＋網頁版 8080），再自動打開瀏覽器

雙擊「開始網頁版_Windows.bat」或「開始網頁版_Mac.command」就會執行這支程式。
如果這台電腦已經有 Server 在跑（Port 被占用），就不重開，直接打開網頁。
"""
import socket
import sys
import time
import webbrowser

from protocol import DEFAULT_PORT

WEB_PORT = 8080


def port_busy(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    import server as srvmod
    url = f"http://localhost:{WEB_PORT}/"
    if port_busy(WEB_PORT):
        print(f"這台電腦已經有 Server 在執行，直接打開網頁：{url}")
        webbrowser.open(url)
        time.sleep(2)
        return
    srvmod.setup_logging("battleship_server.log")
    try:
        srvmod.Server(30, 30).start("0.0.0.0", DEFAULT_PORT, WEB_PORT)
    except OSError as e:
        print(f"無法啟動 Server：{e}")
        input("按 Enter 關閉")
        sys.exit(1)
    time.sleep(0.5)
    ips = srvmod.local_ips()
    print()
    print("=" * 60)
    print(f"  海戰棋網頁版已啟動，瀏覽器會自動打開：{url}")
    print(f"  手機／其他電腦（同一個 Wi-Fi）請開：http://{ips[0]}:{WEB_PORT}/")
    print("  也可以在網頁右上角按「分享」，用手機掃 QR Code")
    print("  桌面版玩家可以用「開始遊戲」自動搜尋到這台 Server")
    print("  關掉這個視窗，Server 就會停止")
    print("=" * 60)
    print()
    webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
