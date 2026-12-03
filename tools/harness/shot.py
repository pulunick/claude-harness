#!/usr/bin/env python3
"""화면 캡처 — headless Chrome 으로 로컬 HTML 을 원하는 폭·라이트/다크로 찍는다 (표준 라이브러리만).

  python3 tools/harness/shot.py <폴더|html 파일> [페이지 …] [--width 390 --width 1440] [--mode light|dark|both|system]
                                [--out <폴더>] [--wait <초>] [--height <px>] [--open]

  예)  python3 tools/harness/shot.py dist / /usroom --width 390 --width 1440 --mode both --open
       python3 tools/harness/shot.py docs/design/screen-mockup.built.html

왜 스크립트인가 — 손으로 하면 매번 밟는 함정을 코드로 묶었다:
  · headless Chrome 은 창 폭을 약 500px 아래로 못 줄인다. `--window-size=390,…` 으로 찍은 그림은 넓은 레이아웃의
    왼쪽만 잘린 것이다(가로 넘침으로 오판). 그래서 넓은 창 안의 iframe 을 원하는 폭으로 두고 찍는다.
  · iframe 안 문서를 재고 고치려면 래퍼와 출처가 같아야 한다 → 폴더를 로컬 서버로 띄운다(live URL 은 안 된다).
    래퍼는 서버가 메모리에서 내주므로 프로젝트 폴더에 파일을 남기지 않는다.
  · 높이를 폰트·이미지가 다 오기 전에 재면 짧아서 푸터가 잘린다 → --wait 초(기본 2.5) 뒤에 재고, 그 높이에서 한 번 더 잰다.
  · 라이트·다크: headless 는 시스템 설정을 따른다. 그래서 둘을 같이 준다 — iframe 문서에 color-scheme 주입
    (light-dark()·color-scheme 을 쓰는 페이지) + Blink 설정 preferredColorScheme(prefers-color-scheme 미디어 쿼리를
    쓰는 페이지). data-theme 같은 속성으로 테마를 바꾸는 페이지는 system 으로 찍고 페이지 쪽에서 바꾼다.
  · 확장자 없는 경로(/usroom)는 <경로>.html 을 먼저 내준다. 200 이 아니거나 폴더 목록 화면이 찍히면 ⚠ 로 알린다.
  · 390 폭 그림 파일은 500px 폭이다(오른쪽 회색 띠는 창의 남는 자리). 화면은 왼쪽 390px 이다.
찍을 때마다 폭별 scrollWidth/clientWidth 를 같이 찍어 가로 넘침을 알려 준다. JS 를 끈 화면은 HTML 사본에서
<script> 를 지워 그 사본을 찍는다(--blink-settings=scriptEnabled=false 는 먹지 않는다).
"""
import argparse
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

WRAP_PATH = "/__harness_shot__.html"
WRAP = """<!doctype html><meta charset="utf-8"><title>shot</title>
<body style="margin:0;background:#888"><iframe id="f" style="border:0;display:block;background:#fff"></iframe><script>
const p=new URLSearchParams(location.search),f=document.getElementById('f');
f.style.width=p.get('w')+'px';f.style.height=p.get('h')+'px';
f.onload=()=>{const d=f.contentDocument,m=p.get('m');
  if(m==='light'||m==='dark')d.documentElement.style.colorScheme=m;
  setTimeout(()=>{const e=d.documentElement,b=d.body||e;
    document.title='SHOT '+JSON.stringify({h:Math.max(e.scrollHeight,b.scrollHeight),sw:e.scrollWidth,cw:e.clientWidth});
  },Number(p.get('t')||0));};
f.src=p.get('u');</script>"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == WRAP_PATH:
            body = WRAP.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # 확장자 없는 경로는 정적 호스팅(Astro build.format 'file', Cloudflare 정적 에셋)처럼 <경로>.html 을 먼저 본다.
        # usroom.html 과 usroom/ 폴더가 같이 있으면 기본 처리는 폴더 목록을 내준다 (site 실측 2026-12-03)
        path, _, query = self.path.partition("?")
        self.asked = urllib.parse.unquote(path)
        if not self.asked.endswith("/") and not Path(self.asked).suffix:
            base = Path(self.directory) / self.asked.lstrip("/")
            if base.with_name(base.name + ".html").is_file():
                self.path = path + ".html" + ("?" + query if query else "")
        super().do_GET()

    def send_response(self, code, message=None):
        key = getattr(self, "asked", None) or urllib.parse.unquote(self.path.split("?")[0])
        if self.server.seen.get(key) != "목록":
            self.server.seen[key] = code
        super().send_response(code, message)

    def list_directory(self, path):
        self.server.seen[getattr(self, "asked", None) or urllib.parse.unquote(self.path.split("?")[0])] = "목록"
        return super().list_directory(path)

    def log_message(self, *a):
        pass


def find_chrome():
    cands = [os.environ.get("CHROME"),
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
    cands += [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge")]
    for c in cands:
        if c and Path(c).exists():
            return c
    sys.exit("Chrome 을 못 찾음 — 환경변수 CHROME 에 실행 파일 경로를 준다")


def chrome(exe, mode, *args):
    cmd = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
           f"--user-data-dir={tempfile.mkdtemp(prefix='harness-shot-')}"]
    # prefers-color-scheme 미디어 쿼리는 문서 안에서 못 바꾼다 → Blink 설정으로 준다 (0=dark, 1=light, Chrome 158 에서 확인)
    if mode == "dark":
        cmd += ["--blink-settings=preferredColorScheme=0", "--force-dark-mode"]
    elif mode == "light":
        cmd.append("--blink-settings=preferredColorScheme=1")
    r = subprocess.run(cmd + list(args), capture_output=True, text=True, timeout=120)
    return r.stdout


def slug(page, single):
    s = re.sub(r"\.html?$", "", page.strip("/")) or "index"
    return re.sub(r"[^0-9A-Za-z가-힣_-]+", "-", s) if not single else s.replace("/", "-")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", help="띄울 폴더(빌드 결과 dist 등) 또는 html 파일 하나")
    ap.add_argument("pages", nargs="*", help="폴더 기준 경로(/, /usroom, /404.html). 비우면 /")
    ap.add_argument("--width", type=int, action="append", help="찍을 폭(px). 여러 번 줄 수 있다. 기본 390")
    ap.add_argument("--mode", choices=["light", "dark", "both", "system"], default="system")
    ap.add_argument("--out", default="", help="저장 폴더. 기본은 임시 폴더(프로젝트에 남기지 않는다)")
    ap.add_argument("--wait", type=float, default=2.5, help="불러온 뒤 높이를 재기까지 기다리는 초")
    ap.add_argument("--height", type=int, default=0, help="높이 고정(px). 비우면 전체 페이지")
    ap.add_argument("--open", action="store_true", help="찍은 그림을 사용자 화면에 띄운다")
    a = ap.parse_args()

    root = Path(a.root).resolve()
    pages = a.pages or ["/"]
    if root.is_file():
        pages, root = ["/" + urllib.parse.quote(root.name)], root.parent
    if not root.is_dir():
        sys.exit(f"없는 경로: {a.root}")
    widths = a.width or [390]
    modes = ["light", "dark"] if a.mode == "both" else [a.mode]
    out = Path(a.out).resolve() if a.out else Path(tempfile.mkdtemp(prefix="harness-shots-"))
    out.mkdir(parents=True, exist_ok=True)
    exe = find_chrome()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(root)))
    srv.seen = {}  # 경로 → 응답 코드 또는 "목록"(폴더 목록 화면)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    wait_ms = int(a.wait * 1000)
    made, overflow, bad = [], [], []
    try:
        for page in pages:
            page = page if page.startswith("/") else "/" + page
            for w in widths:
                for mode in modes:
                    def url(h, t):
                        q = urllib.parse.urlencode({"w": w, "h": h, "u": page, "m": mode, "t": t})
                        return f"{base}{WRAP_PATH}?{q}"
                    win_w = max(w, 500)
                    # 1) 재기: 창 높이 900 으로 띄워 iframe 문서의 실제 높이·폭을 읽는다
                    def measure(ih):
                        dom = chrome(exe, mode, f"--window-size={win_w},{ih}", f"--virtual-time-budget={wait_ms + 3000}",
                                     "--dump-dom", url(ih, wait_ms))
                        m = re.search(r"<title>SHOT (\{.*?\})</title>", dom)
                        return json.loads(m.group(1)) if m else {}
                    srv.seen.clear()
                    info = measure(900)
                    if info and not a.height:
                        # iframe 을 잰 높이로 바꾸면 100dvh 를 쓰는 페이지는 다시 배치돼 조금 길어진다 → 그 높이에서 한 번 더 잰다
                        again = measure(info["h"])
                        if again:
                            info["h"] = max(info["h"], again["h"])
                    h = a.height or (info.get("h", 2400) + 48 if info else 2400)
                    got = srv.seen.get(urllib.parse.unquote(page.split("?")[0].split("#")[0]))
                    name = f"{slug(page, False)}_{w}" + (f"_{mode}" if mode != "system" else "") + ".png"
                    png = out / name
                    if got != 200:
                        bad.append(name)
                        why = "폴더 목록 화면" if got == "목록" else f"응답 {got}"
                        print(f"  ⚠ {page} ({w}) — {why}: 페이지가 아니라서 찍지 않았다. 경로를 확인한다(파일 이름까지 주거나, 끝의 / 를 뗀다)")
                        continue
                    # 2) 찍기
                    chrome(exe, mode, f"--window-size={win_w},{h}", f"--virtual-time-budget={wait_ms + 3000}",
                           f"--screenshot={png}", url(h, 0))
                    if not png.exists():
                        print(f"  ✗ {name} — 찍지 못함")
                        continue
                    made.append(png)
                    note = ""
                    if not info:
                        note = " (높이를 못 재서 2400 으로 찍음 — --height 로 지정)"
                    elif info["sw"] > info["cw"]:
                        note = f" ⚠ 가로 넘침: scrollWidth {info['sw']} > clientWidth {info['cw']}"
                        overflow.append(name)
                    print(f"  ✓ {name}  {w}×{h}" + (f"  문서 폭 {info['cw']}" if info else "") + note)
    finally:
        srv.shutdown()
    print(f"저장: {out}" + (f"  · 가로 넘침 {len(overflow)}건" if overflow else "") + (f"  · 잘못 찍힌 경로 {len(bad)}건" if bad else ""))
    if a.open and made:
        opener = "open" if sys.platform == "darwin" else ("xdg-open" if sys.platform.startswith("linux") else None)
        for p in made:
            if opener:
                subprocess.run([opener, str(p)])
            else:
                os.startfile(str(p))  # noqa: 윈도우
    return 1 if (overflow or bad) else 0


if __name__ == "__main__":
    sys.exit(main())
