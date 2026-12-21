"""Full local ingestion over HTTP with two independent media files, subscription and browser."""
from pathlib import Path
import sys,os,json,threading,tempfile,sqlite3,shutil,subprocess,http.server,functools,time,hashlib
os.environ['STUDY_DESK_PORT']='18766'
import server as s
from playwright.sync_api import sync_playwright
from waitress import create_server
OUT=s.ROOT/'04_学习记录/拾听验收_20261220'
def run(root):
    www=root/'www'
    www.mkdir()
    files={}
    for i in [1,2]:
        name=f"sample{i}.mp4"
        subprocess.run([str(s.lib.FF),'-v','error','-ss','20','-i',str(next(s.lib.MEDIA.glob(f"0{i}_*.mp4"))),
                        '-t','4','-vf','scale=480:-2','-c:v','libx264','-preset','veryfast','-c:a','aac',str(www/name)],check=True)
        files[name]=hashlib.sha256((www/name).read_bytes()).hexdigest()
    with s.lib.db() as c,sqlite3.connect(root/'catalog.sqlite') as d:c.backup(d)
    d.close()
    s.lib.DB=root/'catalog.sqlite'
    s.lib.MEDIA=root/'01_入门视频'
    s.lib.MEDIA.mkdir()
    s.lib.FRONT=root/'news'
    s.ROOT=root
    (root/'logs').mkdir()
    (root/'config').mkdir()
    (root/'tools/desk/covers').mkdir(parents=True)
    for f in (s.lib.HERE/'covers').glob('*.jpg'):shutil.copyfile(f,root/'tools/desk/covers'/f.name)
    (root/'tools/bin').mkdir()
    shutil.copyfile(s.lib.FF,root/'tools/bin/ffmpeg.exe')
    shutil.copyfile(s.lib.HERE.parent/'save_media.py',root/'tools/save_media.py')
    s.lib.HERE=root/'tools/desk'
    feedserver=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=www))
    base=f"http://127.0.0.1:{feedserver.server_port}/"
    def feed(n):
        (www/'rss.xml').write_text('<rss version="2.0"><channel><title>Test Feed</title><item><title>New AI episode '+str(n)+'</title><link>'+base+'post'+str(n)+'</link></item></channel></rss>')
    feed(1)
    ws=create_server(s.app,host="127.0.0.1",port=s.PORT,threads=6)
    for x in (feedserver,ws):threading.Thread(target=x.serve_forever if x is feedserver else ws.run,daemon=True).start()
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",headless=True)
        p=b.new_page(viewport={'width':1350,'height':900})
        p.set_default_timeout(10000)
        errors=[]
        p.on("pageerror",lambda e:errors.append(str(e)))
        p.goto(s.BASE)
        def act(name):p.locator('[data-act="'+name+'"]').first.click()
        def submit():
            p.locator('dialog [type=submit]').click()
            p.wait_for_selector('dialog',state='hidden')
        try:
            p.wait_for_selector('.hero')
            act('add')
            p.fill('textarea[name=url]',str(www/'sample1.mp4'))
            p.fill('[name=title]','Local offline sample')
            submit()
            p.fill('#search','Local offline sample')
            p.locator('article').first.click()
            p.locator('video').evaluate("v=>v.play()")
            for _ in range(70):
                if p.locator('video').evaluate("v=>v.currentTime")>.1:break
                p.wait_for_timeout(100)
            assert p.locator('video').evaluate("v=>v.currentTime")>.1
            print('Local path import and play OK')
            act('back')
            act('add')
            p.fill('textarea[name=url]','\n'.join([base+n for n in [*files,'sample1.mp4']]))
            p.fill('[name=source]','测试 HTTP')
            p.check('input[name=grab]')
            submit()
            p.wait_for_selector('#queue:has-text("已就绪 2")',timeout=40000)
            items=[i for i in s.state()['items'] if i.get('source')=='测试 HTTP']
            assert len(items)==2
            for x in items:
                path=Path(s.get(x['id'])['file'])
                assert x["local"] and hashlib.sha256(path.read_bytes()).hexdigest()==files[x['url'].split('/')[-1]]
                print('yt-dlp exact hash',x['title'],x['duration'],path.stat().st_size)
            p.screenshot(path=OUT/'batch.png')
            p.locator('button.nav[data-id=feeds]').click()
            act('newfeed')
            p.fill('[name=url]',base+'rss.xml')
            p.fill('[name=source]','测试订阅')
            p.fill('[name=series]','订阅验收')
            p.select_option('[name=kind]',label='博客')
            submit()
            p.wait_for_selector('article:has-text("New AI episode 1")')
            feed(2)
            # Test this one disposable subscription without touching the four public subscriptions.
            real=s.lib.refresh
            def refresh_one():
                s.lib.refresh_feed(next(f for f in s.state()['feeds'] if f['url']==base+'rss.xml'))
            s.lib.refresh=refresh_one
            s.offline.prefetch=lambda *args:None
            act('refresh')
            p.wait_for_selector('article:has-text("New AI episode 2")')
            p.select_option('[data-filter=source]',label='测试订阅')
            assert p.locator('article').count()==2
            p.screenshot(path=OUT/'rss.png')
            act('feeds')
            p.locator('.feed').filter(has_text='测试订阅').locator('button').click()
            p.wait_for_selector('.feed:has-text("测试订阅")',state='hidden')
            act('close')
            assert len([x for x in s.state()['items'] if x.get('source')=='测试订阅'])==2
            print('Add/refresh/unsubscribe OK. Both history items preserved')
            assert not errors,errors
            print('PASS')
        except Exception:
            p.screenshot(path=OUT/'acquire-error.png')
            for f in (root/'logs').glob('*.log'):print(f.read_text(encoding='utf8')[-240:])
            print(errors)
            raise
        finally:
            b.close()
            ws.close()
            feedserver.shutdown()
            feedserver.server_close()

with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))
