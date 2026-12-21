"""Edge integration checks. Temporary catalogue and word book, isolated from real study data."""
import os,sqlite3,tempfile,threading,json
from pathlib import Path
from playwright.sync_api import sync_playwright
from waitress import create_server
os.environ['STUDY_DESK_PORT']='18771'
import server as s
f=s.featured
lib=s.lib
out=lib.ROOT/'04_学习记录/简洁版验收'
out.mkdir(exist_ok=True)
def run():
    with lib.db() as c:
        c.execute('UPDATE items SET done=0')
        c.execute('DELETE FROM settings WHERE k=?',(f.KEY,))
        picks=f.read(c,f.EDITION,{})['queue']
        assert len(picks)>=3
        sample=next(lib.get_item(c,r[0]) for r in c.execute('select id from items') if (lib.FRONT/'网页原文'/(r[0]+'.html.gz')).exists() and r[0]=='6cca9118be0c4ecd99ed94d3')
        story=f.reading(sample)
        print(len(story['blocks']),len(story['rows']),{b['kind'] for b in story['blocks']})
        picks=[dict(item=sample['id'],source=sample['source'],topic='测试文章',ai=False,reason='本地阅读测试')]+[p for p in picks if p['item']!=sample['id']]
        f.save(c,f.EDITION,dict(day=f.day().isoformat(),queue=picks))
    ws=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=6)
    threading.Thread(target=ws.run,daemon=True).start()
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        p=b.new_page(viewport={'width':1420,'height':965})
        errors=[];calls=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        def guard(route):
            r=route.request
            op=r.url.split('/')[-1]
            if r.url.startswith(s.BASE+'/') and (r.method=='GET' or op in ['nextStory','progress','lookup','lesson','word','signal','context']):
                if r.method=='POST':calls.append(op)
                return route.continue_()
            errors.append(r.url)
            return route.abort()
        p.route('**/*',guard)
        p.set_default_timeout(7000)
        l=p.locator
        click=lambda a:l(a).first.click()
        def shot(name):
            p.wait_for_timeout(160)
            p.screenshot(path=out/(name+'.png'))
        def nav(k):click('.nav[data-id='+k+']')
        def open_front():
            nav('daily')
            p.wait_for_selector('.readLine')
        def verify(n):
            if n>1:l('.storyKicker').filter(has_text=f'第 {n} 篇').wait_for()
            p.wait_for_selector('.readLine')
            assert f.select()['item']==picks[n-1]['item']
            print(n,p.inner_text('.storyLead h2'))
        def completed(n):
            with lib.db() as c:return c.execute('select done from items where id=?',(picks[n]['item'],)).fetchone()[0]
        try:
            p.goto(s.BASE)
            p.wait_for_selector('.hero')
            assert l('.nav span').all_text_contents()[:4]==['今日学习','AI 前沿','资料库','我的收藏']
            nav('all')
            assert l('select').count()==0
            click('[data-act=filter][data-id=最新收录]')
            shot('资料库')
            click('[data-act=feeds]')
            print('feeds',l('.feed').count())
            p.keyboard.press('Escape')
            click('.groupTag')
            p.wait_for_selector('.resource')
            assert not l('.libPills button').count()
            click('[data-act=settings]')
            print(p.inner_text('.settingsLinks'))
            p.keyboard.press('Escape')
            open_front()
            verify(1)
            click('[data-act=startReading]')
            p.wait_for_timeout(550)
            shot('原文')
            assert l('.proseBody p').count()>5
            assert not calls
            # Real drag selection across the first words.
            ww=l('.readWord')
            a=ww.first.bounding_box();z=ww.nth(4).bounding_box()
            p.mouse.move(a['x']+1,a['y']+9);p.mouse.down()
            p.mouse.move(z['x']+z['width']-1,z['y']+9,steps=14);p.mouse.up()
            p.wait_for_selector('.readTools:visible')
            assert not calls
            p.keyboard.press('Escape')
            assert not l('.readTools').is_visible()
            p.mouse.click(240,200)
            l('.readLine').first.press('Enter')
            assert not calls
            click('[data-mode=grammar]')
            p.wait_for_selector('.grammarBody dd',timeout=70000)
            assert l('.grammarBody dd').count()==3
            shot('语法')
            for mode in ['bilingual','explain']:
                click('[data-mode='+mode+']')
                p.wait_for_selector('.grammarBody small',timeout=70000)
                print(mode,p.inner_text('.grammarBody')[:80])
            p.mouse.click(236,150)
            assert not l('.readTools').is_visible()
            ww.filter(has_text='safeguards').first.click()
            p.wait_for_selector('.getSense')
            assert calls[-1]=='lookup' and 'context' not in calls
            original=l('[name=meaning]').input_value()
            click('.getSense')
            p.wait_for_selector('.sense button',timeout=70000)
            assert l('[name=meaning]').input_value()==original and not s.clip_sync.BOOK.exists()
            shot('语境释义')
            click('.sense button')
            meaning=l('[name=meaning]').input_value()
            click('#wordDialog [type=submit]')
            p.wait_for_selector('#wordDialog',state='detached')
            word=json.loads(s.clip_sync.BOOK.read_text(encoding='utf8'))['words'][0]
            print('test word:',word['word'],word['meaning'])
            assert word['meaning']==meaning and word['media_id']==sample['id'] and 'safeguards' in word['text']
            click('.storyFooter [data-act=nextStory]')
            verify(2)
            assert f.select(after=picks[0]['item'])['item']==picks[1]['item'] and completed(0)
            p.reload();open_front()
            assert f.select()['item']==picks[1]['item']
            click('[data-act=storyDone]')
            p.get_by_text('已完成',exact=True).first.wait_for()
            assert completed(1)
            click('[data-act=nextStory]')
            verify(3)
            p.set_viewport_size(dict(width=405,height=820))
            assert p.evaluate('document.body.scrollWidth<=innerWidth')
            navMobile=lambda k:(click('#toggle'),nav(k))
            navMobile('all')
            assert p.evaluate('document.body.scrollWidth<=innerWidth')
            p.set_viewport_size(dict(width=1420,height=965))
            p.fill('#search',sample['title'][:24])
            click('article')
            click('#localStory .readWord')
            p.wait_for_selector('#wordDialog .getSense')
            p.keyboard.press('Escape')
            assert l('#localStory').is_visible()
            p.keyboard.press('Escape')
            nav('today')
            click('[data-act=play]')
            p.wait_for_selector('.cue')
            click('.cue .term')
            p.wait_for_selector('#wordDialog .getSense')
            assert calls.count('context')==1
            assert not errors,errors
            print('PASS navigation, feeds, tags, paragraph selection, AI actions, dismiss, dictionary, isolated sync, video, next, reload, mobile. Requests:',calls)
        except Exception:
            print(errors,calls,p.inner_text('body')[:500])
            shot('failure')
            raise
        finally:
            b.close();ws.close()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        db=Path(temp)/'news.sqlite'
        with lib.db() as src:
            dest=sqlite3.connect(db)
            src.backup(dest)
            dest.close()
        lib.DB=db
        s.clip_sync.BOOK=Path(temp)/'test-book.json'
        s.clip_sync.ARCHIVE=Path(temp)/'test-backup.json'
        run()