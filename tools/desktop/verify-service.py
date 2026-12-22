"""Exercise --mini and the real child-service stop event with a disposable project copy.

Run from the original library after both builds. No production ports or live SQL writes.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError

import psutil

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def available_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.4)
        return sock.connect_ex(("127.0.0.1",port))==0


def mirror(root):
    tools=root/"tools"
    desk=tools/"desk"
    desk.mkdir(parents=True)
    for folder in (ROOT/"tools", ROOT/"tools/desk", ROOT/"tools/desk/vocab_core"):
        dest=root/folder.relative_to(ROOT)
        dest.mkdir(exist_ok=True)
        for src in folder.glob("*.py"):
            if not src.name.startswith("test_"):
                shutil.copyfile(src,dest/src.name)
    shutil.copytree(ROOT/"tools/desk/static",desk/"static")
    shutil.copytree(HERE/"bin",tools/"desktop/bin",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    (root/"config").mkdir()
    shutil.copyfile(ROOT/"config/daily.example.json",root/"config/daily.json")
    with closing(sqlite3.connect((ROOT/"config/desk.sqlite").as_uri()+"?mode=ro",uri=True)) as src:
        with closing(sqlite3.connect(root/"config/desk.sqlite")) as dest:
            src.backup(dest)
    return tools/"desktop/bin"/os.environ.get("SHIBEI_TEST_EXE","Shibei.exe")


def check(root, userdata):
    exe=mirror(root)
    port=available_port()
    browser_port=available_port()
    assert port!=browser_port and port!=18764
    origin="http://127.0.0.1:"+str(port)
    http=build_opener(ProxyHandler({}))
    token=secrets.token_hex(32)
    env={key:value for key,value in os.environ.items() if not key.startswith(("SHIBEI_","WEBVIEW2_","PYTHON"))}
    env.update(STUDY_DESK_PORT=str(port), SHIBEI_DESKTOP_SESSION=token, SHIBEI_NO_REFRESH="1",
               SHIBEI_DESKTOP_DATA_DIR=str(root/"profile"), SHIBEI_DESKTOP_TEST_HIDDEN="1",
               SHIBEI_LIBRARY_DB=str(root/"config/desk.sqlite"), SHIBEI_LEARNING_DB=str(root/"config/learning.sqlite"),
               SHIBEI_PERSONAL_BOOK=str(root/"config/words.json"), SHIBEI_WORD_ARCHIVE=str(root/"config/archive.json"),
               SHIBEI_VOCAB_USERDATA=str(userdata),
               WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="--remote-debugging-port=%d --remote-debugging-address=127.0.0.1 --disable-background-networking"%browser_port)
    env["PATH"]=os.pathsep.join([str(Path(os.environ["WINDIR"])/"System32"),os.environ["WINDIR"]])
    def launch(option):
        return subprocess.Popen([str(exe),option],cwd=root,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    start=time.monotonic()
    app=launch("--mini")
    service=None
    try:
        time.sleep(.35)
        assert launch("--main").wait(8)==0
        while time.monotonic()-start<55:
            if app.poll() is not None:
                raise RuntimeError("Application quit during startup")
            if listening(port) and listening(browser_port):
                with http.open(f"http://127.0.0.1:{browser_port}/json/list", timeout=3) as response:
                    targets=json.load(response)
                if {origin+"/#mini",origin+"/"}<={t["url"] for t in targets}:
                    break
            time.sleep(.2)
        else:
            raise TimeoutError("Two startup requests must open both windows")
        print("PASS simultaneous mini and main launches at",port,"in",round(time.monotonic()-start,2),"s")
        service=next(p for p in psutil.Process(app.pid).children() if p.name().lower()=="pythonw.exe")
        assert Path(service.exe()).resolve()==(exe.parent/"runtime/pythonw.exe").resolve()
        assert service.cmdline()[-1]=="--serve"
        assert (root/"config/learning.sqlite").is_file()
        with http.open(origin+"/ping",timeout=4) as r:
            assert r.read()==b"shibei-local-v3"
        try:
            http.open(origin+"/api/state",timeout=6)
        except HTTPError as e:
            assert e.code==403
        else:
            raise AssertionError("Missing session must be rejected")
        with http.open(Request(origin+"/api/state",headers={"X-Shibei-Session":token}),timeout=15) as r:
            assert json.load(r)["items"]
        print("PASS portable pythonw, cloned learning records, local session required")
        stopping=time.monotonic()
        assert launch("--exit").wait(8)==0
        assert app.wait(15)==0
        assert not listening(port), "Server still listening after foreground process exited"
        service.wait(timeout=12)
        assert not listening(port)
        print("PASS child and port closed in",round(time.monotonic()-stopping,2),"s")
    except BaseException:
        for path in (root/"profile/desktop-error.log",root/"logs/desk.log"):
            if path.is_file():
                print(path.name,path.read_text(encoding="utf-8-sig")[-1000:])
        raise
    finally:
        if app.poll() is None:
            launch("--exit").wait(6)
            try:
                app.wait(7)
            except subprocess.TimeoutExpired:
                app.terminate()
                app.wait(5)
        if service and service.is_running():
            service.terminate()
            service.wait(5)


if __name__=="__main__":
    userdata=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else sorted((ROOT/"backups").glob("pre-v0.3-*/userdata"))[-1]
    assert (userdata/"progress.json").is_file()
    with tempfile.TemporaryDirectory(dir=HERE/"packages") as folder:
        check(Path(folder),userdata)
