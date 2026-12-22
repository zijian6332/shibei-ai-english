"""Snapshot acceptance test for the 2026-12-20 Code.org lesson. Intercept browser and requests traffic."""
import os,sys,time,sqlite3,threading,json,shutil,tempfile,subprocess
from pathlib import Path
os.environ['STUDY_DESK_PORT']='18768'
import server as s
import requests
from pypdf import PdfReader
from playwright.sync_api import sync_playwright
from waitress import create_server
from urllib.parse import urlsplit
from unittest.mock import patch
lib=s.lib
OUT=s.ROOT/'04_学习记录/离线验收'
def run(tmp):
    OUT.mkdir(parents=True,exist_ok=True)
    with lib.db() as src,sqlite3.connect(tmp/'test.sqlite') as dest:src.backup(dest)
    dest.close()
    lib.DB=tmp/'test.sqlite'
    s.clip_sync.BOOK=tmp/'testbook.json'
    s.clip_sync.ARCHIVE=tmp/'testarchive.json'
    s.listening.LOCK=tmp/'listen.lock'
    s.listening.VIDEOS=tmp/'video'
    s.listening.VIDEOS.mkdir()
    with lib.db() as c:cached=s.listening.ready(c,s.listening.profile(c))[0]
    for f in (lib.MEDIA/'每日听力').glob(cached['vid']+'.*'):shutil.copyfile(f,s.listening.VIDEOS/f.name)
    original=s.state()
    item=original['listen']['pick']['item']
    current=next(x for x in original['items'] if x['id']==item)
    day=max(x.get('day','') for x in original['items'])
    picks=[x for x in original["items"] if x.get('day')==day]
    saved=[x for x in original["items"] if x['ready'] and (x.get('front') or x.get('day'))]
    assert all(x['ready'] for x in picks)
    print('Local picks',len(picks),'total',len(saved))
    log=[]
    for x in saved:
        p=s.offline.path_for(x)
        if x.get('arxiv'):
            count=len(PdfReader(p).pages)
            assert count>0
            kind='PDF pages'
        elif p:
            count=len(p.read_text(encoding='utf8'))
            assert count>=500
            kind='text chars'
        else:
            p=Path(s.get(x["id"])["file"])
            r=subprocess.run([str(lib.FF),'-v','error','-xerror','-i',str(p),'-f','null','-'],capture_output=True,timeout=90)
            assert not r.returncode
            kind='decoded audio seconds'
            count=x["duration"]
        log.append(dict(title=x['title'],source=x['source'],date=x['date'],type=kind,quantity=count,bytes=p.stat().st_size))
    (OUT/'sources.json').write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding='utf8')
    print('Validated',[(t,sum(x["type"]==t for x in log)) for t in set(x["type"] for x in log)])
    ws=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=7)
    threading.Thread(target=ws.run,daemon=True).start()
    def block(*a,**kw):raise AssertionError("outbound Python request")
    with patch.object(requests.sessions.Session,'request',block),sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        p=b.new_page(viewport={"width":1420,"height":940})
        denied=[]
        errors=[]
        def intercept(route):
            if urlsplit(route.request.url).hostname!='127.0.0.1':
                denied.append(route.request.url[:48])
                return route.abort()
            return route.continue_()
        p.route('**/*',intercept)
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('response',lambda r:errors.append(str(r.status)+r.url) if r.status>=400 else None)
        p.set_default_timeout(11000)
        def act(a):p.locator('[data-act="'+a+'"]').first.click()
        def shot(n):p.screenshot(path=OUT/(n+'.png'))
        def wait(expr):
            for _ in range(100):
                if p.evaluate(expr):return
                p.wait_for_timeout(100)
            raise AssertionError(expr)
        try:
            p.goto(s.BASE)
            p.wait_for_selector('.hero')
            act('play')
            p.wait_for_selector('.cue')
            wait("document.querySelector('video').readyState>=2")
            p.locator('video').evaluate("v=>{v.pause();v.currentTime=300.8}")
            p.wait_for_selector('#gap button')
            wait("!document.querySelector('video').seeking && document.querySelector('video').readyState>=2")
            p.wait_for_timeout(400)
            assert '片尾' in p.inner_text('#gap')
            shot('end')
            p.locator('#gap button').first.click()
            wait("document.querySelector('video').currentTime<292")
            p.wait_for_selector('#caption .term')
            print('5:00 gap / replay OK')
            p.locator('.cue').filter(has_text='called neurons.').locator('[data-act=seek]').first.click()
            p.locator('video').evaluate('v=>v.pause()')
            wait("document.querySelector('#caption').textContent.includes('neurons')")
            assert p.locator('#caption .term').last.is_visible()
            shot('english')
            p.keyboard.press('c')
            assert not p.locator('#caption').is_visible()
            p.keyboard.press('e')
            assert p.locator('#caption').is_visible()
            p.keyboard.press('b')
            p.wait_for_selector('#translation:not(:empty)')
            assert p.locator('.zh').count()==p.locator('.cue').count()
            assert 'play() request' not in p.inner_text('#toast')
            shot('bilingual')
            act('expand')
            wait("!!document.fullscreenElement")
            p.wait_for_timeout(350)
            assert p.locator('#caption .term').last.is_visible()
            shot('fullscreen')
            p.locator('#caption .term').last.click()
            p.wait_for_selector('.wordCard .wcSense')
            shot('word')
            p.locator('.wordCard [data-a=save]').click()
            p.wait_for_selector('.wordCard .saved')
            p.locator('.wordCard [data-a=close]').click()
            assert s.words()[0]['media_id']==item
            print("B/E/C, full sentence captions, fullscreen word",s.words()[0]['word'])
            if p.evaluate("!!document.fullscreenElement"):act('expand')
            p.wait_for_timeout(3000)
            p.locator('button.nav[data-id=daily]').click()
            p.wait_for_selector('.readLine')
            assert p.locator('.storyHero').count()==1
            shot("story")
            p.locator('button.nav[data-id=feeds]').click()
            p.locator('button[data-act=frontTab][data-id=news]').click()
            shot('frontier')
            p.locator('article').filter(has_text='正文已缓存').first.click()
            act('readLocal')
            p.wait_for_selector('#localStory .readLine')
            assert len(p.inner_text('.offlineBody'))>100
            shot('article')
            act('close')
            p.locator('button.nav[data-id=today]').click()
            act('next')
            wait("document.querySelector('.hero h2').textContent!="+json.dumps(current['title']))
            act('play')
            p.wait_for_selector('.cue')
            act('dual')
            wait("document.querySelectorAll('.zh').length>0")
            wait("document.querySelector('video').currentTime>.3 && document.querySelector('video').readyState>=2")
            assert p.locator('.zh').count()==p.locator('.cue').count()
            print('Next cached clip played with',p.locator('.zh').count(),'Chinese subtitles')
            print('External browser requests',len(denied),'errors',errors)
            assert not denied and not errors
            print('PASS')
        except Exception:
            shot('error')
            print('Errors',errors,denied,p.inner_text('#toast'))
            raise
        finally:
            b.close()
            ws.close()
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))
