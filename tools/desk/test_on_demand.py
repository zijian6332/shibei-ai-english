"""Isolated browser test. Download only a short loopback sample from an existing podcast."""
import os,threading,sqlite3,subprocess,tempfile,json,time
from pathlib import Path
from unittest.mock import patch
os.environ['STUDY_DESK_PORT']='18770'
import server as s
from flask import send_file
from waitress import create_server
from playwright.sync_api import sync_playwright
lib=s.lib
l=s.listening
out=lib.ROOT/'04_学习记录/按需下载验收'
out.mkdir(exist_ok=True,parents=True)

def run(tmp):
    with lib.db() as src,sqlite3.connect(tmp/'test.sqlite') as dst:src.backup(dst)
    dst.close()
    lib.DB=tmp/'test.sqlite'
    l.LOCK=tmp/'listen.lock'
    media=next((lib.FRONT/'播客音频').glob('*.mp3'))
    lib.FRONT=tmp/'cache'
    sample=tmp/'sample.mp3'
    subprocess.run([str(lib.FF),'-loglevel','error','-i',str(media),'-t','15','-c:a','copy',str(sample)],check=True)
    @s.app.get('/sample.mp3')
    def local_audio():return send_file(sample,conditional=True)
    state=s.state()
    item=next(x for x in state['items'] if x['kind']=='播客' and not x['local'])
    with lib.db() as c:
        lib.upsert(c,dict(id=item['id'],audio=s.BASE+'/sample.mp3'))
        c.execute('UPDATE items SET done=0 WHERE id=?',(item['id'],))
        previous=c.execute('SELECT item FROM listen_picks ORDER BY day DESC,slot DESC LIMIT 1').fetchone()[0]
        c.execute('UPDATE items SET done=0 WHERE id=?',(previous,))
    ws=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=7)
    threading.Thread(target=ws.run,daemon=True).start()
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        p=b.new_page(viewport={'width':1430,'height':960})
        p.set_default_timeout(14000)
        errors=[];events=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:events.append(r.url) if r.url.endswith(('download','archive','next','prefetch')) else None)
        def nav(k):p.locator('button.nav[data-id='+k+']').click()
        def shot(k):p.screenshot(path=out/(k+'.png'))
        try:
            p.goto(s.BASE)
            p.wait_for_selector('.hero')
            assert '论文' not in p.inner_text('main') and '播客' in p.inner_text('main')
            shot('home')
            nav('daily')
            p.wait_for_selector('.newsPaper .pressOpen')
            assert 1<=p.locator('.pressStory').count()<=6
            assert not p.locator('#storyReader').count()
            nav('all')
            p.locator('[data-act=filter][data-id=最新收录]').click()
            assert not p.locator('article small').filter(has_text='·　论文　·').count()
            assert '补齐离线' not in p.inner_text('main')
            p.locator('[data-act=filter][data-id=播客]').click()
            assert p.locator('article').count()>=2
            shot('podcasts')
            assert not p.locator('[data-act=filter][data-id=论文]').count()
            p.fill('#search',item['title'][:29])
            card=p.locator('article[data-id="'+item['id']+'"]')
            card.wait_for()
            assert not events and not lib.FRONT.exists()
            print('PASS Newspaper, no paper recommendations, no downloads on search.')
            shot('search')
            card.locator('[data-act=listenNow]').click()
            audio=p.locator('#player')
            audio.wait_for()
            p.wait_for_timeout(650)
            assert audio.evaluate('a=>!a.paused && a.currentTime>0')
            audio.evaluate('a=>a.pause()')
            assert len(events)==1 and len(list(lib.FRONT.rglob('*.mp3')))==1
            print('PASS One click triggered one audio download and playback at',audio.evaluate('a=>a.currentTime'))
            assert not p.locator('[data-act=done]').count()
            audio.evaluate('a=>{a.currentTime=a.duration-.3;return a.play()}')
            p.wait_for_function("id=>fetch('/api/state').then(r=>r.json()).then(d=>!!d.items.find(x=>x.id===id)?.done)",arg=item['id'])
            assert len(events)==1 and not errors,(events,errors)
            print('PASS Completion offered next action without automatic downloads.')
        except Exception:
            print(events,errors,p.inner_text('#toast'))
            shot('error')
            raise
        finally:b.close();ws.close()
    with patch.object(l,'today',return_value='2099-01-01'),patch.object(l,'refill') as refill,patch.object(l,'classify_local'),patch.object(l,'choose') as choose:
        assert 'unfinished' in l.select()
        assert not choose.called and not refill.called
        with lib.db() as c:
            c.execute('UPDATE items SET done=1 WHERE id=?',(previous,))
            x=lib.get_item(c,previous)
        choose.return_value=(x,True)
        l.select();l.select()
        assert choose.call_count==1
        print('PASS Simulated next day and rerun: unfinished 0 new selections, completed 1 selection total.')
with tempfile.TemporaryDirectory() as td:run(Path(td))
