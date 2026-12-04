"""分享按鈕：網址換成區網 IP、QR Code 掃得出來、複製成功、邀請連結會自動加入房間"""
import os, sys, time, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import start_server
from playwright.sync_api import sync_playwright
import numpy as np, cv2
from server import local_ips

srv, tcp, web = start_server(db=":memory:")
fails = 0
def check(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m); fails += 0 if c else 1

with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = br.new_context(viewport={"width": 1280, "height": 860}, locale="zh-TW", permissions=["clipboard-read", "clipboard-write"])
    A = ctx.new_page(); errs = []
    A.on("pageerror", lambda e: errs.append(str(e)))
    A.goto(f"http://127.0.0.1:{web}/")
    A.fill("#nameIn", "房主"); A.click("#btnLogin"); A.wait_for_selector("#lobby:not(.hidden)")
    A.click("#btnShare"); A.wait_for_selector("#shareBox:not(.hidden)")
    url = A.input_value("#shareUrl")
    check(url == f"http://{local_ips()[0]}:{web}/", f"大廳分享網址換成區網 IP：{url}")
    A.click("#btnShareClose")
    A.click("#btnCreate"); A.wait_for_selector("#waitPane:not(.hidden)")
    code = A.inner_text("#roomCode")
    A.click("#btnInvite"); A.wait_for_selector("#shareBox:not(.hidden)")
    url = A.input_value("#shareUrl")
    check(url.endswith(f"/?room={code}"), f"房間邀請網址帶房號：{url}")
    A.click("#btnCopy")
    for _ in range(20):
        time.sleep(0.1)
        clip = A.evaluate("navigator.clipboard.readText()")
        if clip == url:
            break
    check(clip == url, "複製網址到剪貼簿")
    A.screenshot(path="/tmp/shots/share.png")
    png = base64.b64decode(A.evaluate("document.getElementById('qrCanvas').toDataURL().split(',')[1]"))
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    txt = cv2.QRCodeDetector().detectAndDecode(img)[0]
    check(txt == url, f"QR Code 掃描結果 = 網址：{txt}")
    # 用邀請連結開第二個瀏覽器（測試環境把區網 IP 換回 127.0.0.1）
    B = br.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, locale="zh-TW").new_page()
    B.goto(url.replace(local_ips()[0], "127.0.0.1"))
    B.fill("#nameIn", "手機"); B.click("#btnLogin")
    B.wait_for_selector("#room:not(.hidden)", timeout=5000)
    check(B.inner_text("#roomCode") == code, "邀請連結登入後自動進入房間")
    check("room=" not in B.url, "進房後網址列的房號參數被清掉")
    B.screenshot(path="/tmp/shots/share_mobile.png")
    check(not errs, f"沒有 JS 錯誤 {errs}")
    br.close()
print("FAILS", fails)
