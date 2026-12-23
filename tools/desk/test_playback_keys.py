"""Test the served desktop player in an isolated Edge context without saving progress."""
import os
from playwright.sync_api import sync_playwright
from urllib.parse import urlsplit

def route_request(route):
    req=route.request
    u=urlsplit(req.url)
    if u.hostname!='127.0.0.1':
        return route.abort()
    if req.method=='POST' and u.path!='/api/lookup':
        return route.fulfill(json={'ok':True})
    route.continue_()

with sync_playwright() as w:
    b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    p=b.new_page()
    p.route('**/*',route_request)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.set_default_timeout(7000)
    p.goto("http://127.0.0.1:"+os.getenv("STUDY_DESK_PORT","18762")+"/")
    p.locator('[data-act=play]').first.click()
    v=p.locator('video#player')
    p.wait_for_selector('.cue')
    def wait_video(expr):
        for _ in range(100):
            if v.evaluate('v=>'+expr):return
            p.wait_for_timeout(50)
        raise AssertionError(expr)
    def check(t):
        wait_video(f'v.paused&&!v.seeking&&Math.abs(v.currentTime-({t}))<.02')
    key=p.keyboard.press
    wait_video('v.readyState>=2')
    v.evaluate('v=>{v.pause();v.currentTime=30;v.focus()}')
    check(30)
    key('ArrowLeft');check(25)
    key('ArrowRight');check(30)
    key('Space');wait_video('!v.paused&&v.currentTime>30.1')
    key('ArrowRight');wait_video('!v.paused&&v.currentTime>=35&&v.currentTime<37')
    key('Space');wait_video('v.paused')
    print('PASS native controls, 30 -> 25 -> 30, play, seek while playing, pause')
    p.locator('[data-act=english]').click()
    p.keyboard.down('Space');p.keyboard.down('Space');p.keyboard.up('Space')
    wait_video('!v.paused')
    key('Space');wait_video('v.paused')
    v.evaluate('v=>v.currentTime=30')
    check(30)
    key('f');wait_video('!!document.fullscreenElement')
    key('ArrowRight');check(35)
    key('ArrowLeft');check(30)
    key('Space');wait_video('!v.paused')
    key('Space');wait_video('v.paused')
    key('f');wait_video('!document.fullscreenElement')
    print('PASS button focus, space repeat, fullscreen')
    v.evaluate('v=>v.currentTime=30')
    check(30)
    assert not p.locator('.foldNote,#note,[data-act=quote],[data-act=note]').count()
    for selector in ['#speed','#search']:
        p.locator(selector).focus()
        for k in (['ArrowLeft','ArrowRight'] if selector=='#search' else ['ArrowLeft','ArrowRight','Space']):
            key(k);check(30)
        if selector=='#speed':p.locator(selector).blur()
    p.locator('[data-act=explain]').click()
    question=p.locator('dialog textarea[name=question]')
    question.fill('')
    for k in ['ArrowLeft','ArrowRight','Space']:
        key(k);check(30)
    assert question.input_value()==' '
    key('Escape')
    p.locator('.cue .term').first.click()
    p.locator('.wordCard [data-a=save]').wait_for()
    assert not p.locator('.wordCard [data-a=edit],.wordCard textarea').count()
    # The focused player must not consume playback shortcuts through an open card.
    v.focus()
    for k in ['ArrowLeft','ArrowRight','Space']:
        key(k);check(30)
    assert p.locator('.wordCard').is_visible()
    p.locator('.wordCard [data-a=close]').click()
    v.evaluate('v=>{v.focus();v.currentTime=2}')
    check(2);key('ArrowLeft');check(0)
    v.evaluate('v=>v.currentTime=v.duration-2')
    check('v.duration-2');key('ArrowRight');check('v.duration')
    p.locator('#search').focus()
    key('Space')
    assert p.input_value('#search')==' ' and not v.count()
    assert not errors,errors
    print('PASS explanation input, search, speed, dictionary, start/end limits, no page errors')
    b.close()
