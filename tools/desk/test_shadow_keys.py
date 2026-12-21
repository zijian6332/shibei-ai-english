"""Replay a complete sentence across two original Code.org cues, without progress writes."""
import time
from playwright.sync_api import sync_playwright

def route(r):
    if not r.request.url.startswith('http://127.0.0.1:18762/'):
        return r.abort()
    if r.request.method!='GET':
        return r.fulfill(json={'ok':True})
    r.continue_()

with sync_playwright() as w:
    browser=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    page=browser.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('**/*',route)
    page.set_default_timeout(7000)
    page.goto('http://127.0.0.1:18762/')
    page.locator('button.nav[data-id=all]').click()
    page.locator('article[data-id="9a7cf64d78ef2b9c49c0221a"]').click()
    page.wait_for_selector('.cue')
    v=page.locator('#player')
    key=page.keyboard.press
    def act(k):
        page.locator('[data-act='+k+']').first.click()
    def wait(condition,seconds=5):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if v.evaluate('v=>'+condition):return
            page.wait_for_timeout(40)
        raise AssertionError((condition,v.evaluate('v=>[v.paused,v.currentTime]'),errors))
    def stopped(end,source):
        wait(f'v.paused&&!v.seeking&&Math.abs(v.currentTime-{end})<.1',9)
        page.wait_for_timeout(400)
        t=v.evaluate('v=>v.currentTime')
        assert v.evaluate('v=>v.paused') and end-.1<t<end
        print(source,'paused at',round(t,3))
    wait('v.readyState>=1')
    rows=page.request.get('http://127.0.0.1:18762/api/sentences/9a7cf64d78ef2b9c49c0221a').json()
    idx=next(i for i,r in enumerate(rows) if r[2].startswith('At Forethought,'))
    start,end,text=rows[idx]
    assert start<12.8<end and text.endswith('more productive.')
    v.evaluate('v=>{v.currentTime=13;v.playbackRate=.77}')
    wait('!v.seeking&&v.readyState>=2')
    act('shadow')
    act('listenOne')
    stopped(end,'listen')
    key('Space')
    wait(f'!v.paused&&v.currentTime>{start+.05}&&v.currentTime<{start+1}',1.4)
    key('Space')
    mid=v.evaluate('v=>v.currentTime')
    assert v.evaluate('v=>v.paused')
    key('Space')
    wait(f'!v.paused&&v.currentTime>{mid+.05}')
    v.evaluate('v=>v.playbackRate=1.5')
    stopped(end,'space pause/resume')
    v.evaluate('v=>v.play()')
    wait(f'!v.paused&&v.currentTime<{start+1}')
    stopped(end,'native play')
    act('replay')
    wait(f'!v.paused&&v.currentTime<{start+1}')
    stopped(end,'replay')
    act('takeNext')
    wait(f'!v.paused&&v.currentTime>{end}')
    stopped(rows[idx+1][1],'next')
    act('endShadow')
    key('Space')
    wait(f'!v.paused&&v.currentTime>{rows[idx+1][1]+1}')
    assert not errors,errors
    print('PASS continuous playback restored')
    browser.close()
