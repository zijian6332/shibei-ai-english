"""Isolated loopback origin for browser tests, even after server was imported."""
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
import shutil
import sqlite3
import tempfile
from http.client import HTTPConnection
import secrets
import threading
from unittest.mock import patch

from waitress import create_server


@contextmanager
def private_host(server):
    # Bind first. Reusing the desktop port, or probing and releasing a free
    # port, can send a test request to the real Windows app instead.
    ws = create_server(server.app, host='127.0.0.1', port=0, threads=6)
    port = int(ws.effective_port)
    host = f'127.0.0.1:{port}'
    session = secrets.token_hex(32)
    headers = {'X-Shibei-Session': session}
    thread = threading.Thread(target=ws.run, daemon=True)
    with patch.multiple(server, PORT=port, HOST=host, BASE='http://' + host,
                        SESSION=session.encode('ascii')):
        thread.start()
        try:
            def status(path, credentials=None):
                http = HTTPConnection('127.0.0.1', port, timeout=5)
                try:
                    http.request('GET', path, headers=credentials or {})
                    res = http.getresponse()
                    res.read()
                    return res.status
                finally:
                    http.close()
            check = (status('/ping'), status('/'), status('/', headers))
            assert check == (200, 403, 200), check
            print(f'PASS private host {port}: ping / anonymous / authorized = {check}')
            def attach(page):
                base = server.BASE + '/'
                page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
                page.context.set_extra_http_headers(headers)
                response = page.goto(base)
                if response is None or response.status != 200:
                    raise AssertionError(f'Unexpected home response: {response and response.status}')
            yield attach
        finally:
            ws.close()
            thread.join(4)


@contextmanager
def offline_profile(server, article=None):
    """Keep all writes in a temporary profile, even for combined unittest runs."""
    import memory
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        root = Path(tmp)
        with closing(sqlite3.connect(server.lib.DB.as_uri() + '?mode=ro', uri=True)) as src:
            with closing(sqlite3.connect(root/'test.sqlite')) as copy:
                src.backup(copy)
        vault = root/'vault'
        (vault/'.obsidian').mkdir(parents=True)
        (root/'logs').mkdir()
        if article:
            directory = root/'front'/'网页原文'
            directory.mkdir(parents=True)
            for file in (server.lib.FRONT/'网页原文').glob(article+'.*'):
                shutil.copyfile(file, directory/file.name)
            if not (directory/(article+'.txt')).is_file():
                raise FileNotFoundError('测试需要本地文章正文 '+article)
        book = root/'personal-words.json'
        stack.enter_context(patch.multiple(server.lib, DB=root/'test.sqlite', FRONT=root/'front'))
        stack.enter_context(patch.multiple(server, VAULT=vault, NOTE_DIR=vault/'学习记录/AI英语'))
        stack.enter_context(patch.multiple(server.clip_sync, ROOT=root, BOOK=book, ARCHIVE=root/'archive.json'))
        stack.enter_context(patch.multiple(memory, DB=root/'learning.sqlite', BOOK=book, SOURCE=root/'empty'))
        stack.enter_context(patch('requests.sessions.Session.request',
                                  side_effect=AssertionError('Unexpected remote request')))
        memory.init()
        with private_host(server) as attach:
            yield root, attach
