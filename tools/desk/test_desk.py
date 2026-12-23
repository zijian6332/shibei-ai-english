"""Integration smoke test. Uses disposable database, vocabulary, vault and launcher."""
import os, tempfile, sqlite3, threading, time, json
from pathlib import Path
os.environ['STUDY_DESK_PORT']='18763'
import server as s
from playwright.sync_api import sync_playwright
from waitress import create_server

def check(root):
    with s.lib.db() as src, sqlite3.connect(root/'desk.sqlite') as dest:
        src.backup(dest)
    dest.close()
    s.lib.DB=root/'desk.sqlite'
    s.lib.FRONT=root/'front'
    # The catalogue no longer imports research papers. Use a manual fixture for RIS export.
    with s.lib.db() as c:
        s.lib.upsert(c,dict(id=s.lib.identity('manual-ris-test'),title='Manual RIS fixture',
                       kind='论文',arxiv='2401.00001',url='https://arxiv.org/abs/2401.00001',
                       source='arXiv',authors=['Example Author'],manual=True))
    s.clip_sync.ARCHIVE=root/'archive.json'
    s.clip_sync.BOOK=root/'linguaclip.json'
    s.VAULT=root/'vault'
    (s.VAULT/'.obsidian').mkdir(parents=True)
    s.NOTE_DIR=s.VAULT/'学习记录/AI英语'
    launched=[]
    s.launch=launched.append
    ws=create_server(s.app,host="127.0.0.1",port=s.PORT,threads=6)
    threading.Thread(target=ws.run,daemon=True).start()
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",headless=True)
        p=b.new_page(viewport={"width":1350,"height":870})
        p.set_default_timeout(6500)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('console',lambda m:print(m.text[:120]) if m.type=='error' else None)
        p.goto(s.BASE)
        def wait(expr):
            for _ in range(65):
                if p.evaluate(expr):
                    return
                p.wait_for_timeout(100)
            raise AssertionError(expr)
        def shot(name):
            p.screenshot(path=s.ROOT/'logs'/('ui-'+name+'.png'))
        def act(a):
            p.locator('[data-act="'+a+'"]').first.click()
        def nav(k):
            p.locator('button.nav[data-id="'+k+'"]').click()
        def submit():
            p.locator('dialog [type=submit]').click()
            p.wait_for_selector('dialog',state='hidden')
        try:
            p.wait_for_selector('.hero')
            p.wait_for_timeout(450)
            shot('home')
            act('play')
            p.wait_for_selector('.cue .term')
            wait('document.querySelector("video").currentTime>0.3')
            p.locator('.cue button[data-act=seek]').nth(3).click()
            p.wait_for_selector('#caption button')
            p.wait_for_timeout(360)
            shot('play')
            p.locator('#caption button').first.click()
            p.locator('.wordCard [data-a=save]').click()
            p.wait_for_selector('.wordCard .saved')
            p.locator('.wordCard [data-a=close]').click()
            assert len(s.words())==1
            assert s.clip_sync.ARCHIVE.read_bytes()==s.clip_sync.BOOK.read_bytes()
            import sys
            sys.path.insert(0,str(s.clip_sync.APP.parents[2]/'vocab-app/app'))
            from linguaclip_book import ClipBook
            clip=ClipBook(root)
            assert clip.entries[0]['s']==s.words()[0]['meaning'] and clip.entries[0]['context']
            print('media/word',s.words()[0]['word'],s.lookup("artificial")["meaning"])
            assert not p.locator('.foldNote,#note,[data-act=note],[data-act=quote]').count()
            # Existing note data and the legacy backend endpoint are still supported.
            for kind in ('学习记录','灵感'):
                p.evaluate("kind=>api('note',{id:current,text:'hello '+kind,kind})",kind)
                data=next(s.NOTE_DIR.glob('*'+kind+'.md')).read_text('utf8')
                assert 'hello '+kind in data and '本地媒体' in data
            act('back')
            p.wait_for_timeout(350)
            act('play')
            wait('document.querySelector("video").currentTime>1')
            act('back')
            act('browse')
            p.locator('[data-value="BBC"][data-series="6 Minute English"]').click()
            assert p.locator('article').count()>=2
            nav('all')
            p.select_option('[data-filter=source]',label='BBC')
            p.select_option('[data-filter=platform]',label='YouTube')
            p.select_option('[data-filter=series]',label='6 Minute English')
            assert p.locator('article').count()>=2
            act('group')
            p.fill('input[name=name]','测试子合集')
            p.select_option('[name=parent]',index=1)
            submit()
            nav('all')
            p.fill('#search','Training Artificial Intelligence')
            act('edit')
            p.get_by_text('AI 英语入门 / 测试子合集',exact=True).click()
            submit()
            p.locator('button.nav[title="测试子合集"]').click()
            assert p.locator('article').count()==1
            print('groups/filter/notes OK')
            nav('daily')
            p.wait_for_selector('.storyHero')
            assert not p.locator('article').count()
            nav('all')
            p.fill('#search','Manual RIS fixture')
            p.locator('article').filter(has_text='Manual RIS fixture').click()
            act('zotero')
            p.wait_for_timeout(400)
            assert launched and launched[0][1]=='-file'
            ris=launched[0][2].read_text('utf8')
            assert 'L1  - ' in ris and 'AU  - ' in ris and 'arXiv:' in ris
            print('Zotero RIS OK',ris.count('AU  - '))
            nav('feeds')
            act('feeds')
            assert p.locator('dialog .feed').count()>=4
            act('close')
            act('add')
            p.fill('textarea[name=url]','https://example.org/test')
            p.select_option('[name=kind]',label='博客')
            submit()
            p.fill('#search','example.org/test')
            assert p.locator('article').count()==1
            nav('today')
            p.set_viewport_size({"width":780,"height":690})
            assert p.evaluate('document.body.scrollWidth<=window.innerWidth')
            assert not errors,errors
            print('PASS')
        finally:
            print('page errors:',errors,'toast:',p.locator('#toast').text_content())
            shot('end')
            b.close()
            ws.close()
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:
        check(Path(root))
