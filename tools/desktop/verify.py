"""Run via tools/.venv/Scripts/python.exe tools/desktop/verify.py after build.ps1.

No desktop profile, production service, or learning data is used. All requests are local.
"""
import ctypes
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import build_opener, ProxyHandler

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
EXE = HERE / "bin" / os.environ.get("SHIBEI_TEST_EXE","Shibei.exe")
TOKEN = secrets.token_hex(32)
checks = []
external = []
bad_proof = True


def recording():
    out = io.BytesIO()
    with wave.open(out, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(64000))
    return out.getvalue()


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime, status=200, **headers):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.do_GET()

    def do_GET(self):
        key = self.headers.get("X-Shibei-Session")
        if self.server is other:
            external.append(key)
            return self.reply(b"", "text/plain")
        if self.path == "/ping":
            assert not key
            challenge = self.headers["X-Shibei-Challenge"]
            proof = hmac.new(TOKEN.encode(), challenge.encode(), hashlib.sha256).hexdigest()
            return self.reply(b"shibei-local-v3", "text/plain", **{"X-Shibei-Proof": "invalid" if bad_proof else proof})
        checks.append((self.path, self.command, key == TOKEN, bool(self.headers.get("Range"))))
        if key != TOKEN:
            return self.reply(b"No session", "text/plain", 403)
        if self.path == "/":
            body = """
                <!doctype html><meta charset=utf-8><title>Test</title>
                <button id=full onclick="document.body.requestFullscreen()">fullscreen</button>
                <audio preload=metadata src=/audio.wav></audio>
                <script>
                window.addEventListener('shibei:hide',()=>window.stowed=true)
                window.addEventListener('hashchange',()=>window.visits=(window.visits||0)+1)
                Promise.all([
                    fetch('/action',{method:'POST',body:'test'}).then(r=>r.ok),
                    fetch('/source/pdf', {headers:{Range:'bytes=0-3'}}).then(r=>r.status===206),
                    fetch(URL.createObjectURL(new Blob(['blob']))).then(r=>r.text()).then(x=>x==='blob'),
                    fetch('http://127.0.0.1:OTHERPORT/pixel',{mode:'no-cors'}).then(()=>true)
                ]).then(rows=>window.ready=rows.every(Boolean))
                </script>""".replace("OTHERPORT", str(other.server_port))
            return self.reply(body.encode(), "text/html")
        if self.path == "/source/pdf":
            return self.reply(b"%PDF", "application/pdf", 206, **{"Content-Range": "bytes 0-3/4"})
        if self.path == "/audio.wav":
            data = recording()
            if self.headers.get("Range"):
                return self.reply(data, "audio/wav", 206, **{"Content-Range": "bytes 0-%d/%d" % (len(data)-1, len(data))})
            return self.reply(data, "audio/wav")
        self.reply(b"", "text/plain")


def launch(*args):
    return subprocess.Popen([str(EXE), *args], env=env, cwd=HERE, creationflags=subprocess.CREATE_NO_WINDOW)


def command(name):
    assert launch("--"+name).wait(6) == 0


def verify(browser):
    ctx = browser.contexts[0]
    main = ctx.pages[0] if ctx.pages else ctx.wait_for_event("page")
    main.set_default_timeout(12000)
    main.wait_for_function("window.ready && document.querySelector('audio').readyState>0")
    assert main.url == origin+"/", main.url
    print("PASS signed ping, browser navigation, POST, PDF range, local audio and blob playback source")
    main.locator("#full").click()
    main.wait_for_function("!!document.fullscreenElement")
    main.evaluate("document.exitFullscreen()")
    print("PASS fullscreen entry/exit")
    main.evaluate("""() => {
        window.chrome.webview.postMessage({unknown:true})
        window.chrome.webview.postMessage('locate:bad')
        window.chrome.webview.postMessage('exit')
    }""")
    with ctx.expect_page(timeout=12000) as active:
        main.evaluate("window.chrome.webview.postMessage('mini')")
    mini = active.value
    mini.set_default_timeout(12000)
    mini.wait_for_function("location.hash==='#mini' && window.ready")
    assert not main.evaluate("!!window.stowed")
    mini.evaluate("window.chrome.webview.postMessage('review')")
    main.wait_for_timeout(200)
    assert main.evaluate("!location.hash")
    assert not mini.evaluate("!!window.stowed")
    command("mini")
    target = {"id":"资料", "index":3, "query":"a&b # 10%"}
    mini.evaluate("o=>window.chrome.webview.postMessage('locate:'+encodeURIComponent(JSON.stringify(o)))", target)
    main.wait_for_function("location.hash.startsWith('#locate:')")
    assert main.evaluate("JSON.parse(decodeURIComponent(location.hash.slice(8)))") == target
    command("review")
    main.wait_for_timeout(200)
    assert main.evaluate("location.hash.startsWith('#locate:')")
    command("main")
    assert len(ctx.pages)==2 and len([r for r in checks if r[0]=="/"])==2
    assert external and not any(external), external
    assert all(r[2] for r in checks), checks
    assert any(r[0]=="/audio.wav" and r[3] for r in checks), checks
    print("PASS trusted commands, malformed message ignored, cross-origin isolation, two windows, single instance")


def run():
    global bad_proof
    failed = launch()
    assert failed.wait(8) == 1 and not checks
    print("PASS wrong proof rejected before loading page")
    bad_proof = False
    app = launch()
    try:
        with sync_playwright() as runtime:
            http = build_opener(ProxyHandler({}))
            for i in range(100):
                if app.poll() is not None:
                    raise RuntimeError("Desktop app exited early")
                try:
                    with http.open(cdp+"/json/version", timeout=0.3) as res:
                        print("WebView2", json.load(res)["Browser"])
                    break
                except OSError:
                    time.sleep(0.15)
            browser = runtime.chromium.connect_over_cdp(cdp)
            verify(browser)
            command("exit")
            assert app.wait(12) == 0
            assert all((profile/n).is_file() for n in ("main.window","mini.window"))
            print("PASS clean exit and saved window placement")
    finally:
        if app.poll() is None:
            command("exit")
            try:
                app.wait(7)
            except subprocess.TimeoutExpired:
                app.terminate()
                app.wait(5)
        if app.returncode and (profile/"desktop-error.log").exists():
            print((profile/"desktop-error.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=HERE/"packages",ignore_cleanup_errors=True) as tmp, \
         ThreadingHTTPServer(("127.0.0.1",0),Page) as app_server, \
         ThreadingHTTPServer(("127.0.0.1",0),Page) as other:
        profile = Path(tmp)
        for server in (app_server,other):
            threading.Thread(target=server.serve_forever,daemon=True).start()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        cdp="http://127.0.0.1:"+str(port)
        origin="http://127.0.0.1:"+str(app_server.server_port)
        env=dict(os.environ,STUDY_DESK_PORT=str(app_server.server_port),SHIBEI_DESKTOP_SESSION=TOKEN,
                 SHIBEI_DESKTOP_DATA_DIR=tmp,SHIBEI_DESKTOP_NO_START="1",SHIBEI_DESKTOP_TEST_HIDDEN="1",
                 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="--remote-debugging-port=%d --remote-debugging-address=127.0.0.1 --disable-background-networking"%port)
        try:
            run()
        finally:
            for server in (app_server,other):
                server.shutdown()
