"""Run the actual Windows shell on copies of V0.2.0 and VocabApp data.
Usage: python tools/desktop/verify-learning.py <backup> [--screenshots <directory>]
Requires the public Code.org lesson and the original cached example grammar.
"""
import argparse
import ctypes
from ctypes import wintypes as wt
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
EXE=BIN/os.environ.get('SHIBEI_TEST_EXE','Shibei.exe')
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


def check_dock(pid,mini,db):
    """Exercise genuine Windows move/hover events without moving the user's pointer."""
    ui=ctypes.windll.user32
    ui.SetThreadDpiAwarenessContext.restype=ctypes.c_void_p
    prev=ui.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    windows={}
    @ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    def collect(hwnd,_):
        owner=wt.DWORD()
        ui.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        if pid==owner.value:
            title=ctypes.create_unicode_buffer(128)
            ui.GetWindowTextW(hwnd,title,128)
            windows[title.value]=hwnd
        return True
    def wait(check,label):
        for _ in range(250):
            if check():return
            time.sleep(.02)
        raise AssertionError(label)
    def bounds(hwnd):
        r=wt.RECT()
        assert ui.GetWindowRect(hwnd,ctypes.byref(r))
        return r.left,r.top,r.right-r.left,r.bottom-r.top
    def fingerprint():
        with sqlite3.connect(db) as c:
            return c.execute("select count(*) from vocab_log").fetchone(),c.execute("select progress from vocab_progress").fetchone()
    try:
        ui.EnumWindows(collect,0)
        card=windows['拾贝 · 复习']
        reader=windows['拾贝 · AI 英语学习中心']
        visible=ui.IsWindowVisible
        scale=ui.GetDpiForWindow(card)/96
        px=lambda n:round(n*scale)
        assert bounds(card)[2:]==(px(356),px(196)),bounds(card)
        assert visible(reader) and visible(card)
        assert mini.evaluate("document.documentElement.scrollHeight<=innerHeight && document.querySelector('.rv-mini kbd').offsetWidth>0")
        mini.locator('[data-r=pin]').click()
        mini.locator('[data-r=pin].pinned').wait_for()
        # CDP clicks do not physically move the pointer into this invisible card.
        # Explicitly reopen, then leave it pinned longer than the initial grace period.
        mini.evaluate("window.chrome.webview.postMessage('mini')")
        wait(lambda:visible(card),'show pinned card')
        assert not mini.locator('[data-r=wide],.miniBar img,.miniBar>svg').count()
        assert mini.locator('.miniBar').inner_text().strip().startswith('单词')
        assert bounds(card)[2:]==(px(356),px(196))
        work=wt.RECT()
        assert ui.SystemParametersInfoW(48,0,ctypes.byref(work),0)
        left,top=work.left,work.top
        right,bottom=work.right-px(356),work.bottom-px(196)
        cx,cy=(left+right)//2,(top+bottom)//2
        def move(x,y):
            ui.SendMessageW(card,0x0231,0,0) # WM_ENTERSIZEMOVE
            assert ui.SetWindowPos(card,0,x,y,0,0,0x15)
            ui.SendMessageW(card,0x0232,0,0) # WM_EXITSIZEMOVE
        for x,y,a,b in [(cx,cy,cx,cy),(left+3,cy,left,cy),(cx,top+3,cx,top),
                        (cx,bottom-3,cx,bottom),(right-3,cy,right,cy)]:
            move(x,y)
            assert bounds(card)[:2]==(a,b),(bounds(card),a,b)
        pt=wt.POINT()
        ui.GetCursorPos(ctypes.byref(pt))
        if pt.x>=right:move(left,cy)
        time.sleep(3.3)
        assert visible(card),'pin'
        state=fingerprint()
        meaning=mini.locator('.rvMeaning').text_content()
        mini.locator('[data-r=pin]').click()
        wait(lambda:not visible(card),'leave card')
        wait(lambda:ui.EnumWindows(collect,0) and visible(windows.get('拾贝 · 贴边',0)),'tab shown')
        tab=windows['拾贝 · 贴边']
        assert visible(tab) and visible(reader)
        assert bounds(tab)[2:]==(px(44),px(44)),bounds(tab)
        # Drag the tile by its center. All mouse messages target the test HWND.
        def point(x,y):return (x&65535)|((y&65535)<<16)
        x,y,_,_=bounds(tab)
        t=px(22)
        dx=px(80) if x==left else -px(80)
        dy=-px(40)
        ui.SendMessageW(tab,0x201,1,point(t,t))
        ui.SendMessageW(tab,0x200,1,point(t+dx,t+dy))
        ui.SendMessageW(tab,0x202,0,point(t,t))
        time.sleep(.48)
        assert visible(tab) and bounds(tab)[:2]==(x+dx,y+dy),(x,y,bounds(tab))
        before=ui.GetForegroundWindow()
        ui.SendMessageW(tab,0x02A1,0,point(t,t)) # WM_MOUSEHOVER
        wait(lambda:visible(card) and not visible(tab),'hover edge')
        assert ui.GetForegroundWindow()!=card or before==card,'hover stole focus'
        assert visible(reader) and mini.locator('.rvMeaning').text_content()==meaning
        wait(lambda:not visible(card) and visible(tab),'fold again')
        assert bounds(tab)[:2]==(x+dx,y+dy)
        assert ui.GetForegroundWindow()!=tab,'tab stole focus'
        assert state==fingerprint(),'mouse movement wrote a review'
        ui.SendMessageW(tab,0x201,1,point(t,t))
        ui.SendMessageW(tab,0x202,0,point(t,t))
        wait(lambda:visible(card),'reopen')
        print('PASS 4 edges, 356x196 card, pin, 44x44 shell drag, hover, click, same answer and unchanged review history',scale)
    finally:
        ui.SetThreadDpiAwarenessContext(ctypes.c_void_p(prev))


def test(ctx,shots,pid,db):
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
    loc('.hero').wait_for()
    assert not loc('#homeReview, .nav[data-id=review], #sidebar [data-act=mini], .rvWord').count()
    assert loc('header #reviewEntry').is_visible()
    shot('01-today')
    if shots:loc('header #reviewEntry').screenshot(path=shots/'01-entry.png')
    with ctx.expect_page() as opened:
        loc('[data-act=mini]').click()
    mini=opened.value
    mini.set_default_timeout(15000)
    m=mini.locator
    word=m('.rvWord').inner_text()
    m('[data-r="answer:fuzzy"]').wait_for()
    assert not m('[data-r=flip]').count()
    shot('02-front',mini)
    mini.keyboard.press('m')
    m('[data-r=undo]').wait_for()
    shot('02-mini',mini)
    check_dock(pid,mini,db)
    mini.keyboard.press('Control+z')
    m('[data-r="answer:known"]').wait_for()
    assert m('.rvWord').inner_text()==word
    m('[data-r=menu]').click()
    m('[data-r=books]').wait_for()
    shot('02-more',mini)
    m('[data-r=menu]').click()
    assert m('.rvWord').inner_text()==word
    print('PASS header entry, compact word, answer and undo')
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
    main.evaluate("window.chrome.webview.postMessage('mini')")
    main.wait_for_timeout(350)
    assert main.evaluate("!document.querySelector('video').paused && document.visibilityState==='visible'")
    print('PASS opening the word window keeps the main video playing')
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
    loc('header #reviewEntry').click()
    m('[data-r=sentence]').click()
    m('[data-r=hint]').wait_for()
    assert mini.evaluate('[innerWidth,innerHeight]')==[356,196]
    shot('04-sentence',mini)
    m('[data-r=hint]').click()
    m('[data-r="pick:3"]').click()
    m('[data-r=correct]').click()
    m('[data-r=correct]').filter(has_text='改回答对').wait_for()
    m('[data-r=undo]').click()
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
        app=subprocess.Popen([EXE],**opts)
        with sync_playwright() as pw:
            print(json.loads(wait_until(debug+'/json/version'))['Browser'])
            browser=pw.chromium.connect_over_cdp(debug)
            test(browser.contexts[0],shots,app.pid,folder/'learn.sqlite')
        with sqlite3.connect(folder/'learn.sqlite') as c:
            assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            assert c.execute('SELECT count(*) FROM sentence_cards').fetchone()[0]==1
            assert c.execute('SELECT count(*) FROM sentence_reviews WHERE NOT undone').fetchone()[0]==0
    finally:
        if app and app.poll() is None:
            subprocess.run([EXE,'--exit'],timeout=12,**opts)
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
