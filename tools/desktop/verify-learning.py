"""Run the actual Windows shell on copies of V0.2.0 and VocabApp data.
Usage: python tools/desktop/verify-learning.py <backup> [--screenshots <directory>]
Requires the public Code.org lesson and the original cached example grammar.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
from urllib.request import build_opener,ProxyHandler
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[2]
BIN=ROOT/'tools/desktop/bin'
VIDEO='9a7cf64d78ef2b9c49c0221a'
http=build_opener(ProxyHandler({}))

def free():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]


def wait_until(url):
    for _ in range(120):
        try:
            with http.open(url,timeout=.35) as response:
                return response.read()
        except OSError:
            time.sleep(.15)
    raise TimeoutError(url)


def test(ctx,shots):
    errors=[]
    ctx.on('weberror',lambda e:errors.append(str(e.error)))
    main=ctx.pages[0] if ctx.pages else ctx.wait_for_event('page')
    main.set_default_timeout(15000)
    def eventually(expression,arg=None):
        for _ in range(170):
            if main.evaluate(expression,arg):
                return
            main.wait_for_timeout(85)
        raise AssertionError(expression)
    loc=main.locator
    def shot(name,page=main):
        if shots:
            shots.mkdir(exist_ok=True,parents=True)
            page.wait_for_timeout(220)
            page.screenshot(path=shots/(name+'.png'))
    loc('.rvWord').wait_for()
    shot('01-today')
    word=loc('.rvWord').inner_text()
    with ctx.expect_page() as opened:
        loc('[data-act=mini]').click()
    mini=opened.value
    mini.set_default_timeout(15000)
    m=mini.locator
    assert m('.rvWord').inner_text()==word
    m('[data-r=flip]').click()
    m('[data-r="answer:fuzzy"]').click()
    m('[data-r=undo]').wait_for()
    shot('02-mini',mini)
    m('[data-r=undo]').click()
    m('[data-r=flip]').wait_for()
    assert m('.rvWord').inner_text()==word
    m('[data-r=main]').click()
    eventually("s=>document.querySelector('.rvWord')?.innerText===s",arg=word)
    print('PASS desktop windows, shared word, answer and undo')
    main.evaluate('k=>detail(byId(k),false)',VIDEO)
    eventually('document.querySelector("video").readyState>0')
    loc('#c3 .term').filter(has_text='tools').click()
    loc('.wcSense').first.wait_for()
    if loc('.def').count():loc('.def').first.click()
    if loc('.wordCard [data-a=save]').is_enabled():loc('.wordCard [data-a=save]').click()
    loc('.wordCard [data-a=save].saved').wait_for()
    main.keyboard.press('Escape')
    loc('#c3 [data-act=grammar]').click()
    loc('.scUnit').first.wait_for()
    loc('.scUnit').filter(has_text='that people').click()
    assert loc('.scSyntax .aim').first.inner_text()=='tools'
    loc('[data-card-action=collect]').click()
    loc('[data-card-action=collect]').filter(has_text='已收录').wait_for()
    shot('03-grammar')
    main.keyboard.press('Escape')
    loc('#c3 [data-act=seek]').click()
    eventually("!document.querySelector('video').paused")
    main.keyboard.press('Space')
    eventually("document.querySelector('video').paused")
    before=main.evaluate("document.querySelector('video').currentTime")
    main.keyboard.press('ArrowRight')
    eventually("t=>Math.abs(document.querySelector('video').currentTime-t)<.12",arg=before+5)
    main.keyboard.press('ArrowLeft')
    eventually("t=>Math.abs(document.querySelector('video').currentTime-t)<.12",arg=before)
    loc('[data-act=shadow]').click()
    loc('[data-act=listenOne]').click()
    eventually("!document.querySelector('video').paused")
    eventually("document.querySelector('video').paused && document.querySelector('video').currentTime>17.5")
    endpoint=main.evaluate("document.querySelector('video').currentTime")
    assert 17.7<endpoint<17.9,endpoint
    print('PASS local video, word save, grammar arrow and collection, keyboard and sentence stop',endpoint)
    loc('.nav[data-id=review]').click()
    loc('[data-r=sentence]').click()
    loc('[data-r=hint]').click()
    loc('[data-r="pick:3"]').click()
    loc('[data-r=correct]').wait_for()
    shot('04-sentence')
    loc('[data-r=correct]').click()
    loc('[data-r=correct]').filter(has_text='改回答对').wait_for()
    loc('[data-r=undo]').click()
    loc('[data-r=hint]').wait_for()
    loc('[data-r=mini]').click()
    m('[data-r=hint]').wait_for()
    m('.rvSource').click()
    loc('#c3').wait_for()
    eventually("Math.abs(document.querySelector('video').currentTime-11.662)<.1")
    print('PASS grammar grade, correction, undo, source jump from mini')
    loc('[data-act=quiz]').first.click()
    loc('[data-quiz=start]').wait_for()
    loc('[data-quiz=close]').click()
    assert not errors,errors


def run(folder,backup,shots):
    shutil.copyfile(backup/'desk.sqlite',folder/'desk.sqlite')
    port,cdp=free(),free()
    assert port!=cdp and port!=18764
    base=f'http://127.0.0.1:{port}'
    debug=f'http://127.0.0.1:{cdp}'
    env=dict(os.environ,SHIBEI_DESKTOP_SESSION=secrets.token_hex(32),SHIBEI_NO_REFRESH='1',
        STUDY_DESK_PORT=str(port),SHIBEI_DESKTOP_DATA_DIR=str(folder/'WebView'),
        SHIBEI_DESKTOP_NO_START='1',SHIBEI_DESKTOP_TEST_HIDDEN='1',
        SHIBEI_VOCAB_USERDATA=str(backup/'userdata'),SHIBEI_VOCAB_DATA=str(BIN/'data'),
        SHIBEI_LIBRARY_DB=str(folder/'desk.sqlite'),SHIBEI_LEARNING_DB=str(folder/'learn.sqlite'),
        SHIBEI_PERSONAL_BOOK=str(folder/'personal.json'),SHIBEI_WORD_ARCHIVE=str(folder/'archive.json'),
        WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-port={cdp} --remote-debugging-address=127.0.0.1 --disable-background-networking')
    opts=dict(cwd=ROOT,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    # Use the local cached grammar only, and never send study content in this test.
    env.pop('DEEPSEEK_API_KEY',None)
    server=subprocess.Popen([BIN/'runtime/python.exe',ROOT/'tools/desk/server.py','--serve'],**opts)
    app=None
    try:
        assert wait_until(base+'/ping')==b'shibei-local-v3'
        app=subprocess.Popen([BIN/'Shibei.exe'],**opts)
        with sync_playwright() as pw:
            print(json.loads(wait_until(debug+'/json/version'))['Browser'])
            browser=pw.chromium.connect_over_cdp(debug)
            test(browser.contexts[0],shots)
        with sqlite3.connect(folder/'learn.sqlite') as c:
            assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            assert c.execute('SELECT count(*) FROM sentence_cards').fetchone()[0]==1
            assert c.execute('SELECT count(*) FROM sentence_reviews WHERE NOT undone').fetchone()[0]==0
    finally:
        if app and app.poll() is None:
            subprocess.run([BIN/'Shibei.exe','--exit'],timeout=12,**opts)
            app.wait(15)
        server.terminate()
        server.wait(10)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('backup',type=Path)
    parser.add_argument('--screenshots',type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        run(Path(folder),args.backup.resolve(),args.screenshots)
