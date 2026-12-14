#!/usr/bin/env python3
"""Pro Tools AudioSuite 리모컨 서버.

iMac에서 실행하면 같은 Wi-Fi의 아이패드가 http://<iMac IP>:8200 으로 버튼 페이지를 연다.
버튼을 누르면 osascript(System Events)로 Pro Tools 메뉴 AudioSuite > 카테고리 > 플러그인 을 클릭한다.

  python3 server.py            # 서버 실행
  python3 server.py --menu     # 현재 Pro Tools AudioSuite 메뉴 이름 목록 출력 (config 작성용)
  python3 server.py --test gain  # 아이패드 없이 버튼 하나 시험
"""
import json
import mimetypes
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.json"


def load_config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


# menu = [메뉴바, 카테고리, 플러그인 이름].
# 1) 카테고리 하위 메뉴에서 이름을 찾고, 2) 없으면 AudioSuite 전체(제조사별 보기 포함)에서 찾는다.
# 이름 점수: 정확히 같음 4 > "RX 12 De-click" 처럼 RX·버전 접두어만 붙음 3 > "~로 시작"(Q10 Mono 등) 2 > 포함 1.
# 그래서 "De-click" 은 "RX 12 Mouth De-click" 보다 "RX 12 De-click" 을 고른다.
CLICK_SCRIPT = r'''
on normName(n)
    if n is missing value then return ""
    set n to n as text
    if n ends with "…" then set n to text 1 thru -2 of n
    if n ends with "..." then set n to text 1 thru -4 of n
    return n
end normName

on isVersionPrefix(p)
    repeat with w in words of p
        set w to w as text
        if w is not "RX" and w is not "iZotope" then
            try
                w as integer
            on error
                return false
            end try
        end if
    end repeat
    return true
end isVersionPrefix

on scoreName(n, nm)
    set n to my normName(n)
    if n is "" then return 0
    if n = nm then return 4
    if (length of n) > (length of nm) + 1 and n ends with (" " & nm) then
        if my isVersionPrefix(text 1 thru ((length of n) - (length of nm) - 1) of n) then return 3
    end if
    if n starts with nm then return 2
    if n contains nm then return 1
    return 0
end scoreName

-- 결과: {점수, 메뉴항목, 이름}
on searchMenu(m, nm, depth)
    tell application "System Events"
        set itms to menu items of m
        set nms to name of menu items of m
    end tell
    set best to {0, missing value, ""}
    set subs to {}
    repeat with i from 1 to count itms
        set mi to item i of itms
        tell application "System Events" to set hasSub to (count of menus of mi) > 0
        if hasSub then
            set end of subs to mi
        else
            set s to my scoreName(item i of nms, nm)
            if s > (item 1 of best) then set best to {s, mi, item i of nms}
        end if
    end repeat
    if (item 1 of best) >= 3 or depth <= 0 then return best
    repeat with mi in subs
        tell application "System Events" to set sm to menu 1 of mi
        set r to my searchMenu(sm, nm, depth - 1)
        if (item 1 of r) > (item 1 of best) then set best to r
    end repeat
    return best
end searchMenu

on run argv
    set procName to item 2 of argv
    set barName to item 3 of argv
    set nm to item -1 of argv
    set cat to "*"
    if (count of argv) >= 5 then set cat to item 4 of argv
    delay 0.2
    tell application "System Events"
        tell process procName
            set frontmost to true
            set top to menu 1 of menu bar item barName of menu bar 1
        end tell
    end tell
    set best to {0, missing value, ""}
    if cat is not "*" then
        try
            tell application "System Events" to set cm to menu 1 of menu item cat of top
            set best to my searchMenu(cm, nm, 1)
        end try
    end if
    if (item 1 of best) < 3 then
        set r to my searchMenu(top, nm, 2)
        if (item 1 of r) > (item 1 of best) then set best to r
    end if
    if (item 1 of best) is 0 then error "AudioSuite 메뉴에서 찾지 못함: " & nm
    tell application "System Events" to click (item 2 of best)
    return item 3 of best
end run
'''

DUMP_SCRIPT = r'''
on run argv
    set procName to item 1 of argv
    set barName to item 2 of argv
    set out to ""
    tell application "System Events"
        tell process procName
            set topMenu to menu 1 of menu bar item barName of menu bar 1
            repeat with c in menu items of topMenu
                set cn to name of c
                if cn is not missing value then
                    set out to out & cn & linefeed
                    try
                        repeat with p in menu items of menu 1 of c
                            set pn to name of p
                            if pn is not missing value then set out to out & "    " & pn & linefeed
                        end repeat
                    end try
                end if
            end repeat
        end tell
    end tell
    return out
end run
'''


def osascript(script, args):
    try:
        r = subprocess.run(["osascript", "-e", script, *args],
                           capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        return False, "시간 초과(15초) — Pro Tools에 대화상자가 떠 있는지 확인해 주세요."
    return r.returncode == 0, (r.stdout or r.stderr).strip()


def bring_front(app_name):
    # open -a 는 앱이 없으면 바로 실패한다 (AppleScript activate 는 '앱 찾기' 창을 띄우고 멈춤)
    r = subprocess.run(["open", "-a", app_name], capture_output=True, text=True)
    return r.returncode == 0, r.stderr.strip()


def run_button(cfg, bid):
    btn = next((b for b in cfg["buttons"] if b["id"] == bid), None)
    if not btn:
        return False, f"버튼 없음: {bid}"
    menu = btn["menu"]
    if len(menu) < 2:
        return False, "menu 경로는 최소 [메뉴바, 항목] 2개 필요"
    ok, msg = bring_front(cfg["app_name"])
    if not ok:
        return False, f"'{cfg['app_name']}' 앱을 찾지 못했어요. config.json 의 app_name 을 확인해 주세요. ({msg})"
    ok, msg = osascript(CLICK_SCRIPT, [cfg["app_name"], cfg["process_name"], *menu])
    if not ok and ("1002" in msg or "1719" in msg or "assistive" in msg.lower() or "보조" in msg or "손쉬운" in msg):
        msg += "\n→ 시스템 설정 > 개인정보 보호 및 보안 > 손쉬운 사용 에서 터미널(또는 python3)을 켜 주세요."
    return ok, msg


def dump_menu(cfg, bar="AudioSuite"):
    return osascript(DUMP_SCRIPT, [cfg["process_name"], bar])


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path):
        if not path.is_file():
            return self._send(404, {"ok": False, "msg": "not found"})
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self._send(200, path.read_bytes(), ctype)

    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        if p in ("/", "/index.html"):
            return self._file(ROOT / "index.html")
        if p in ("/manifest.json", "/config.json"):
            return self._file(ROOT / p[1:])
        if p == "/api/config":
            cfg = load_config()  # 매번 다시 읽음 → config.json 고치고 새로고침만 하면 반영
            for b in cfg["buttons"]:
                b["has_icon"] = bool(b.get("icon")) and (ROOT / "icons" / b["icon"]).is_file()
            return self._send(200, cfg)
        if p == "/api/menu":
            ok, out = dump_menu(load_config())
            return self._send(200 if ok else 500, {"ok": ok, "menu": out})
        if p.startswith("/icons/"):
            name = Path(p[len("/icons/"):]).name  # 하위 경로 차단
            return self._file(ROOT / "icons" / name)
        self._send(404, {"ok": False, "msg": "not found"})

    def do_POST(self):
        p = urlparse(self.path).path
        if p.startswith("/api/run/"):
            bid = unquote(p[len("/api/run/"):])
            ok, msg = run_locked(bid)
            return self._send(200 if ok else 500, {"ok": ok, "msg": msg})
        self._send(404, {"ok": False, "msg": "not found"})

    def log_message(self, *a):
        pass


# ── 인터넷 중계 (공용 Wi-Fi에서도 동작) ─────────────────────────────
# 아이패드 페이지(GitHub Pages) → ntfy.sh/<비밀채널> 에 버튼 id 를 보냄 → 이 Mac이 받아서 실행
# → 결과를 ntfy.sh/<비밀채널>-ack 로 돌려보냄. 비밀 채널 이름은 relay.json 에만 있고 공개되지 않는다.
RELAY_FILE = ROOT / "relay.json"
RELAY_HOST = "https://ntfy.sh"
RUN_LOCK = threading.Lock()


def relay_topic():
    if RELAY_FILE.is_file():
        return json.loads(RELAY_FILE.read_text(encoding="utf-8"))["topic"]
    topic = "ptr-" + secrets.token_urlsafe(18)
    RELAY_FILE.write_text(json.dumps({"topic": topic}, indent=1), encoding="utf-8")
    return topic


def relay_url(cfg, topic):
    return cfg.get("site_url", "").rstrip("/") + "/#" + topic


def run_locked(bid):
    with RUN_LOCK:
        ok, msg = run_button(load_config(), bid)
    print(("✅" if ok else "❌"), bid, msg if ok else msg, flush=True)
    return ok, msg


def relay_ack(topic, bid, ok, msg):
    body = json.dumps({"id": bid, "ok": ok, "msg": msg[:400]}, ensure_ascii=False).encode("utf-8")
    try:
        urllib.request.urlopen(urllib.request.Request(f"{RELAY_HOST}/{topic}-ack", data=body, method="POST"), timeout=10).read()
    except Exception as e:  # 회신 실패는 실행에 영향 없음
        print("  (결과 회신 실패:", e, ")", flush=True)


def relay_loop(topic):
    url = f"{RELAY_HOST}/{topic}/json"
    first = True
    while True:
        try:
            with urllib.request.urlopen(url, timeout=120) as r:  # ntfy 는 45초마다 keepalive 를 보냄
                if first:
                    print("🌐 인터넷 중계 연결됨 — 공용 Wi-Fi·LTE 어디서든 아이패드 버튼이 동작해요", flush=True)
                    first = False
                for line in r:
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if ev.get("event") != "message":
                        continue
                    if time.time() - ev.get("time", 0) > 20:  # 오래된 신호는 무시
                        continue
                    bid = (ev.get("message") or "").strip()
                    ok, msg = run_locked(bid)
                    threading.Thread(target=relay_ack, args=(topic, bid, ok, msg), daemon=True).start()
        except Exception as e:
            print("⚠️ 인터넷 중계 끊김, 3초 뒤 다시 연결:", e, flush=True)
            first = True
            time.sleep(3)


def main():
    cfg = load_config()
    if "--url" in sys.argv:
        print(relay_url(cfg, relay_topic()))
        sys.exit(0)
    if "--menu" in sys.argv:
        ok, out = dump_menu(cfg)
        print(out)
        sys.exit(0 if ok else 1)
    if "--test" in sys.argv:
        bid = sys.argv[sys.argv.index("--test") + 1]
        ok, msg = run_button(cfg, bid)
        print("✅" if ok else "❌", msg)
        sys.exit(0 if ok else 1)
    port = int(cfg.get("port", 8200))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"🎛️  Pro Tools 리모컨 실행 중")
    print(f"   아이패드 Safari 주소:  http://{local_ip()}:{port}")
    try:
        host = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip()
        if host:
            print(f"   (IP가 바뀌어도 되는 주소: http://{host}.local:{port})")
    except OSError:
        pass
    print(f"   이 Mac에서 확인:       http://localhost:{port}")
    if cfg.get("site_url"):
        topic = relay_topic()
        url = relay_url(cfg, topic)
        subprocess.run(["pbcopy"], input=url, text=True)
        print("")
        print("📱 아이패드에서 열 주소 (공용 Wi-Fi에서도 됨, 클립보드에 복사해 둠):")
        print(f"   {url}")
        print("   → 같은 Apple ID면 아이패드 Safari 주소창에 '붙여넣기' 하면 돼요.")
        print("   ⚠️ 이 주소는 비밀번호처럼 남에게 알려주지 마세요.")
        threading.Thread(target=relay_loop, args=(topic,), daemon=True).start()
    print("")
    print("   끄려면 이 창을 닫거나 Ctrl+C", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
