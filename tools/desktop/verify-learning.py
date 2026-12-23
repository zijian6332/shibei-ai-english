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


def check_dock(pid,mini,db,main):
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
            progress=json.loads(c.execute("select progress from vocab_progress").fetchone()[0])
            progress.pop('shibei_review',None)
            return c.execute("select count(*) from vocab_log").fetchone(),progress
    def set_auto_hide(enabled):
        main.locator('#sidebar [data-act=settings]').click()
        main.locator('#dialog [data-act=reviewSettings]').click()
        box=main.locator('.rvSettings [name=auto_hide]')
        assert box.is_checked()!=enabled
        box.set_checked(enabled)
        main.locator('#dialog button[type=submit]').click()
        main.locator('#dialog').wait_for(state='hidden')
        mini.wait_for_timeout(200)
    try:
        ui.EnumWindows(collect,0)
        card=windows['拾贝 · 复习']
        reader=windows['拾贝 · AI 英语学习中心']
        visible=ui.IsWindowVisible
        scale=ui.GetDpiForWindow(card)/96
        px=lambda n:round(n*scale)
        assert bounds(card)[2:]==(px(356),px(196)),bounds(card)
        assert visible(reader)
        assert mini.evaluate("document.documentElement.scrollHeight<=innerHeight && document.querySelector('.rv-mini [data-r=next]').offsetWidth>0")
        set_auto_hide(False)
        # CDP clicks do not physically move the pointer into this invisible card.
        # Explicitly reopen, then leave it pinned longer than the initial grace period.
        mini.evaluate("window.chrome.webview.postMessage('mini')")
        wait(lambda:visible(card),'show pinned card')
        assert not mini.locator('[data-r=wide],[data-r=fold],.miniBar img,.miniBar>svg').count()
        assert mini.locator('.miniBar button').count()==1
        assert mini.locator('.miniBar [data-r=close]').is_visible()
        assert mini.locator('.rvMiniStatus').inner_text().strip()
        assert bounds(card)[2:]==(px(356),px(196))
        work=wt.RECT()
        assert ui.SystemParametersInfoW(48,0,ctypes.byref(work),0)
        left,top=work.left,work.top
        right,bottom=work.right-px(356),work.bottom-px(196)
        cx,cy=(left+right)//2,(top+bottom)//2
        def inside(hwnd):
            x,y,w,h=bounds(hwnd)
            return left<=x and top<=y and x+w<=work.right and y+h<=work.bottom
        def move(x,y):
            ui.SendMessageW(card,0x0231,0,0) # WM_ENTERSIZEMOVE
            assert ui.SetWindowPos(card,0,x,y,0,0,0x15)
            assert inside(card),('during drag',bounds(card))
            ui.SendMessageW(card,0x0232,0,0) # WM_EXITSIZEMOVE
        for x,y,a,b in [(cx,cy,cx,cy),(left+3,cy,left,cy),(cx,top+3,cx,top),
                        (cx,bottom-3,cx,bottom),(right-3,cy,right,cy),
                        (left-px(500),cy,left,cy),(cx,top-px(500),cx,top),
                        (cx,bottom+px(500),cx,bottom),(right+px(500),cy,right,cy)]:
            move(x,y)
            assert bounds(card)[:2]==(a,b),(bounds(card),a,b)
        pt=wt.POINT()
        ui.GetCursorPos(ctypes.byref(pt))
        if pt.x>=right:move(left,cy)
        time.sleep(3.3)
        assert visible(card),'pin'
        state=fingerprint()
        meaning=mini.locator('.rvMeaning').text_content()
        set_auto_hide(True)
        wait(lambda:not visible(card),'leave card')
        wait(lambda:ui.EnumWindows(collect,0) and visible(windows.get('拾贝 · 贴边',0)),'tab shown')
        tab=windows['拾贝 · 贴边']
        assert visible(tab) and visible(reader)
        assert bounds(tab)[2:]==(px(10),px(64)),bounds(tab)
        # Drag the strip by its center. All mouse messages target the test HWND.
        def point(x,y):return (x&65535)|((y&65535)<<16)
        x,y,w,h=bounds(tab)
        tx,ty=w//2,h//2
        dy=-px(40)
        ui.SendMessageW(tab,0x201,1,point(tx,ty))
        ui.SendMessageW(tab,0x200,1,point(tx,ty+dy))
        assert inside(tab)
        ui.SendMessageW(tab,0x202,0,point(tx,ty))
        time.sleep(.48)
        assert visible(tab) and bounds(tab)[:2]==(x,y+dy),(x,y,bounds(tab))
        # Attempt to drag the collapsed handle beyond the display while held.
        ui.SendMessageW(tab,0x201,1,point(tx,ty))
        outside=px(-1000 if x==left else 1000)
        ui.SendMessageW(tab,0x200,1,point(tx+outside,ty-px(1000)))
        assert inside(tab),('collapsed drag',bounds(tab))
        ui.SendMessageW(tab,0x202,0,point(tx,ty))
        assert inside(tab)
        saved_strip=bounds(tab)
        before=ui.GetForegroundWindow()
        time.sleep(.12)
        ui.SendMessageW(tab,0x02A1,0,point(tx,ty)) # WM_MOUSEHOVER
        wait(lambda:visible(card) and not visible(tab),'hover edge')
        assert inside(card)
        assert ui.GetForegroundWindow()!=card or before==card,'hover stole focus'
        assert visible(reader) and mini.locator('.rvMeaning').text_content()==meaning
        wait(lambda:not visible(card) and visible(tab),'fold again')
        assert bounds(tab)==saved_strip
        assert ui.GetForegroundWindow()!=tab,'tab stole focus'
        assert state==fingerprint(),'mouse movement wrote a review'
        ui.SendMessageW(tab,0x201,1,point(tx,ty))
        ui.SendMessageW(tab,0x202,0,point(tx,ty))
        wait(lambda:visible(card),'reopen')
        set_auto_hide(False)
        def region_size():
            rect=wt.RECT()
            if ui.GetWindowRgnBox(card,ctypes.byref(rect))==0:
                return None
            return rect.right-rect.left,rect.bottom-rect.top
        def visible_snapshot():
            found=[]
            @ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
            def find(hwnd,_):
                title=ctypes.create_unicode_buffer(128)
                ui.GetWindowTextW(hwnd,title,128)
                if title.value=='拾贝 · 动画画面' and visible(hwnd):
                    found.append(hwnd)
                return True
            ui.EnumChildWindows(card,find,0)
            return bool(found)
        def sample_transition(expanding):
            complete=bounds(card)
            frames=set()
            snapshot_seen=False
            deadline=time.monotonic()+3
            while time.monotonic()<deadline:
                if visible(card):
                    extent=region_size()
                    assert bounds(card)==complete,'animation resized the actual card'
                    if extent and extent!=complete[2:] and min(extent)>0:
                        frames.add(extent)
                        snapshot_seen=snapshot_seen or visible_snapshot()
                    elif expanding and frames and extent==complete[2:]:
                        break
                elif not expanding and visible(tab):
                    break
                time.sleep(.008)
            assert len(frames)>=2,('no intermediate native animation frames',expanding,frames)
            assert snapshot_seen,('the captured card overlay was not visible during animation',expanding)
            return len(frames)
        samples=[]
        for y,edge_y in [(top,top),(bottom,work.bottom-px(10))]:
            move(cx,y)
            mini.evaluate("window.chrome.webview.postMessage('mini:fold')")
            samples.append(sample_transition(False))
            wait(lambda:visible(tab) and not visible(card),'horizontal strip')
            assert bounds(tab)[1]==edge_y and bounds(tab)[2:]==(px(64),px(10)),bounds(tab)
            assert inside(tab)
            tx,ty=px(32),px(5)
            ui.SendMessageW(tab,0x201,1,point(tx,ty))
            ui.SendMessageW(tab,0x202,0,point(tx,ty))
            samples.append(sample_transition(True))
            wait(lambda:visible(card),'reopen horizontal')
            assert inside(card)
        # Reopen during a collapse; the mounted card must finish at full size.
        mini.evaluate("window.chrome.webview.postMessage('mini:fold')")
        wait(lambda:visible(card) and region_size() not in (None,bounds(card)[2:]),'collapse in progress')
        mini.evaluate("window.chrome.webview.postMessage('mini')")
        wait(lambda:visible(card) and not visible(tab) and region_size()==bounds(card)[2:],
             'reversed transition')
        print('PASS captured card scaled through intermediate frames, collapse/expand/reversal',samples)
        move(cx,cy)
        set_auto_hide(True)
        assert state==fingerprint(),'folding or dragging wrote a review'
        print('PASS 4 edges, live drag clamping, 356x196 card, 10x64 strip, hover, click, same answer and unchanged review history',scale)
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
    check_sidebar(main,pid)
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
    m('[data-r=next]').wait_for()
    assert not m('[data-r=undo]').count()
    shot('02-mini',mini)
    loc('.nav[data-id=saved]').click()
    loc('.savedWord').first.wait_for()
    check_dock(pid,mini,db,main)
    mini.keyboard.press('Control+z')
    m('[data-r="answer:known"]').wait_for()
    assert m('.rvWord').inner_text()==word
    shot('02-words')
    loc('#sidebar [data-act=settings]').click()
    loc('#dialog [data-act=reviewSettings]').click()
    loc('.rvSettings').wait_for()
    shot('02-settings')
    main.keyboard.press('Escape')
    assert m('.rvWord').inner_text()==word
    loc('.nav[data-id=today]').click()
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
    loc('[data-card-action=collect]').filter(has_text='已加入句子本').wait_for()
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
    loc('.nav[data-id=saved]').click()
    loc('.savedTabs [data-r=sentences]').click()
    loc('.savedText').filter(has_text='At Forethought').wait_for()
    assert not m('[data-r=sentence], [data-r=browse], [data-r=pin]').count()
    shot('04-sentence')
    loc('.savedSentence [data-r="analyze:0"]').click()
    loc('.scPopup .scUnit').first.wait_for()
    main.keyboard.press('Escape')
    loc('.savedSentence .rvSource').click()
    loc('#c3').wait_for()
    eventually("Math.abs(document.querySelector('video').currentTime-11.662)<.1")
    print('PASS saved sentence, cached grammar, source jump from library')
    loc('[data-act=quiz]').first.click()
    loc('[data-quiz=start]').wait_for()
    loc('[data-quiz=close]').click()
    assert not errors,errors


def check_sidebar(page,pid):
    """Exercise the title bar button at the same point in both layouts."""
    ui=ctypes.windll.user32
    ui.SetThreadDpiAwarenessContext.restype=ctypes.c_void_p
    previous=ui.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    handles={}
    @ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    def collect(hwnd,_):
        owner=wt.DWORD()
        ui.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        if owner.value==pid and ui.IsWindowVisible(hwnd):
            title=ctypes.create_unicode_buffer(128)
            ui.GetWindowTextW(hwnd,title,128)
            handles[title.value]=hwnd
        return True
    try:
        page.locator('html.nativeSidebar').wait_for()
        ui.EnumWindows(collect,0)
        hwnd=handles['拾贝 · AI 英语学习中心']
        button=handles['侧栏切换']
        origin=wt.POINT()
        ui.ClientToScreen(hwnd,ctypes.byref(origin))
        scale=ui.GetDpiForWindow(hwnd)/96
        def point(x):
            return (round(origin.x+x*scale)&65535)|((round(origin.y-14*scale)&65535)<<16)
        assert ui.SendMessageW(hwnd,0x84,0,point(212))==2  # HTCAPTION
        assert ui.GetWindow(button,4)==hwnd # GW_OWNER
        initial=wt.RECT()
        ui.GetWindowRect(button,ctypes.byref(initial))
        box=(initial.left,initial.top,initial.right,initial.bottom)
        centre=(initial.right-initial.left)//2|(((initial.bottom-initial.top)//2)<<16)
        hint_title='展开/收起侧栏 · Ctrl+Shift+S'
        def find_hint():
            handles.clear()
            ui.EnumWindows(collect,0)
            return handles.get(hint_title)
        assert not find_hint()
        # This app is transparent for isolation, and Windows may send
        # WM_MOUSELEAVE as the real pointer is elsewhere. The separate native
        # caption test exercises the hover timer without moving that pointer.
        page.emulate_media(reduced_motion='no-preference')
        for expanded in ('false','true'):
            ui.SendMessageW(button,0x0200,0,centre) # hover
            ui.SendMessageW(button,0x0201,1,centre) # press
            assert not find_hint()
            assert page.locator('#toggle').get_attribute('aria-expanded')!=expanded
            start_width=page.evaluate("""() => {
              const root=document.documentElement, side=document.querySelector('#sidebar');
              window.sidebarTestWidths=[];
              window.sidebarTestDone=false;
              const observe=new MutationObserver(()=>{
                if(!root.classList.contains('sidebarMotion'))return;
                observe.disconnect();
                function sample(){
                  window.sidebarTestWidths.push(side.getBoundingClientRect().width);
                  if(root.classList.contains('sidebarMotion'))requestAnimationFrame(sample);
                  else window.sidebarTestDone=true;
                }
                requestAnimationFrame(sample);
              });
              observe.observe(root,{attributes:true,attributeFilter:['class']});
              return side.getBoundingClientRect().width;
            }""")
            ui.SendMessageW(button,0x0202,0,centre) # release activates
            page.wait_for_function("state=>document.querySelector('#toggle').getAttribute('aria-expanded')===state",arg=expanded)
            page.wait_for_function("()=>window.sidebarTestDone")
            widths=page.evaluate("()=>window.sidebarTestWidths")
            low,high=sorted([start_width,widths[-1]])
            assert any(low+2<w<high-2 for w in widths), widths
            ui.GetWindowRect(button,ctypes.byref(initial))
            assert box==(initial.left,initial.top,initial.right,initial.bottom)
            assert page.locator('#pearlLogo').is_visible()
            if expanded=='false':
                page.reload()
                page.locator('html.nativeSidebar.compactSide .hero').wait_for()
        for expanded in ('false','true'):
            page.keyboard.press('Control+Shift+s')
            page.wait_for_function("state=>document.querySelector('#toggle').getAttribute('aria-expanded')===state",arg=expanded)
            page.wait_for_function("()=>!document.documentElement.classList.contains('sidebarMotion')")
        print('PASS title bar press/release, animated intermediate widths, shortcut, hint closed on press and reload')
    finally:
        ui.SetThreadDpiAwarenessContext(ctypes.c_void_p(previous))


def long_sentence(ctx,shots,pid,db):
    """Collect a real three-cue sentence, then look it up in the main window."""
    errors=[]
    ctx.on('weberror',lambda e:errors.append(str(e.error)))
    main=ctx.pages[0] if ctx.pages else ctx.wait_for_event('page')
    main.set_default_timeout(13000)
    main.locator('.hero').wait_for()
    main.evaluate('k=>detail(byId(k),false)',VIDEO)
    line=main.locator('.cue').filter(has_text='To make a learning machine').first
    line.locator('[data-act=grammar]').click()
    main.locator('.scUnit').filter(has_text='that are good at learning').click()
    main.locator('[data-card-action=collect]').click()
    main.locator('[data-card-action=collect]').filter(has_text='已加入句子本').wait_for()
    main.keyboard.press('Escape')
    main.locator('.nav[data-id=saved]').click()
    main.locator('.savedTabs [data-r=sentences]').click()
    line=main.locator('.savedText')
    assert len(line.inner_text().split())==34
    main.locator('#search').fill('the human brain')
    main.locator('.savedText').filter(has_text='learning machine').wait_for()
    if shots:
        shots.mkdir(exist_ok=True,parents=True)
        main.screenshot(path=shots/'collected.png')
    line.locator('.readWord').filter(has_text='brain').click()
    main.locator('.scPopup[aria-label="查词"]').wait_for()
    main.keyboard.press('Escape')
    main.locator('.savedSentence [data-r="analyze:0"]').click()
    main.locator('.scPopup .scUnit').filter(has_text='that are good at learning').click()
    assert main.locator('.scSyntax .aim').first.inner_text()=='other things'
    if shots:main.screenshot(path=shots/'analysis.png')
    main.keyboard.press('Escape')
    main.locator('.savedSentence .rvSource').click()
    main.wait_for_function("Math.abs(document.querySelector('video')?.currentTime-19.663)<.1")
    assert not errors,errors
    print('PASS 34-word sentence, lookup, cached syntax and jump to 19.663 s')


def run(folder,backup,shots,exercise=test):
    shutil.copyfile(backup/'desk.sqlite',folder/'desk.sqlite')
    if (backup/'personal-words.json').exists():
        shutil.copyfile(backup/'personal-words.json',folder/'personal.json')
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
            exercise(browser.contexts[0],shots,app.pid,folder/'learn.sqlite')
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
    parser.add_argument('--long-sentence',action='store_true')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        run(Path(folder),args.backup.resolve(),args.screenshots,long_sentence if args.long_sentence else test)
