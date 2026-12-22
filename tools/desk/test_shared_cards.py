"""Opt-in Edge regression on local reading material and a disposable study database."""
import os, sys, json, sqlite3, tempfile, threading, re
from pathlib import Path
from playwright.sync_api import sync_playwright
from waitress import create_server

VIDEO = '9a7cf64d78ef2b9c49c0221a'
ARTICLE = '59a3bc9939b05d6be576fd5b'
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'

def run(tmp):
    os.environ['STUDY_DESK_PORT']='18790'
    import server as s
    with sqlite3.connect(s.lib.DB.as_uri()+'?mode=ro',uri=True) as src:
        with sqlite3.connect(tmp/'test.sqlite') as dest:
            src.backup(dest)
            if '--fresh' in sys.argv:
                dest.execute('DELETE FROM study_cache')
            dest.execute("UPDATE papers SET page=1 WHERE title='Interaction-as-a-Judge'")
        dest.close()
    src.close()
    s.lib.DB=tmp/'test.sqlite'
    s.clip_sync.ROOT=tmp
    (tmp/'logs').mkdir()
    s.clip_sync.BOOK=tmp/'words.json'
    s.clip_sync.ARCHIVE=tmp/'backup.json'
    import shutil
    if s.sentences.CACHE.is_dir():
        shutil.copytree(s.sentences.CACHE,tmp/'sentences')
    s.sentences.CACHE=tmp/'sentences'
    out=s.ROOT/'04_学习记录'/'拾贝统一卡片验收'
    out.mkdir(exist_ok=True,parents=True)
    server=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=8)
    threading.Thread(target=server.run,daemon=True).start()
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=EDGE)
        p=b.new_page(viewport={'width':1380,'height':915})
        p.set_default_timeout(30000)
        errors=[]
        p.on('pageerror',lambda e: errors.append(str(e)))
        p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(s.BASE+'/') else r.abort())
        loc=p.locator
        def shot(name):
            p.wait_for_timeout(150)
            p.screenshot(path=out/(name+'.png'))
        def go(tab):
            loc('button.nav[data-id='+tab+']').click()
        def open_item(key,title):
            go('all')
            loc('#search').fill(title)
            loc('article[data-id="'+key+'"]').click()
        def word(action):
            loc('.wordCard [data-a='+action+']').click()
        def check_popup():
            box=loc('.studyCardHost:visible')
            assert box.count()==1 and not loc('#wordDialog').count()
            assert not box.locator('[data-a=edit],[data-a=editOriginal],[data-card-action=edit],.wordCard form').count()
            assert box.evaluate('n=>{const b=n.getBoundingClientRect();return b.left>=0&&b.top>=0&&b.bottom<=innerHeight+1&&b.right<=innerWidth+1&&n.scrollWidth<=n.clientWidth+1}'),box.bounding_box()
        def save(name):
            loc('.wordCard [data-a=save]').wait_for()
            check_popup()
            print(name,loc('.wordCard').inner_text().replace('\n',' ')[:150])
            assert re.search(r'\[.+\]',loc('.wordCard .ipa').inner_text())
            shot(name+'-word')
            if loc('.wordCard [data-a=ai]').count():word('ai')
            p.wait_for_selector('.wordCard .aiLabel,.wordCard .wcError',timeout=90000)
            assert loc('.wordCard .aiLabel').inner_text()=='本句',loc('.wordCard').inner_text()
            assert loc('.wordCard .pos').inner_text().endswith('.')
            print(name,'AI',loc('.wordCard .mainmean').inner_text())
            word('save')
            p.wait_for_selector('.wordCard [data-a=save].saved')
            assert loc('.wordCard [data-a=save]').is_disabled()
            shot(name+'-saved')
        def grammar(name,keyword,back=True):
            word('sentence')
            p.wait_for_selector('.scSyntax .scUnit,.scMessage:not(:has-text("正在"))',timeout=140000)
            assert loc('.scSyntax').count(),loc('.scSentence').inner_text()
            chunks=loc('.scUnit')
            print(name,'units',chunks.all_text_contents())
            assert loc('.essential.scUnit').count() and not loc('.scDetail').count()
            check_popup()
            shot(name+'-grammar')
            target=chunks.filter(has_text=keyword).first
            target.click()
            assert loc('.scDetail').count()==1 and loc('.scSyntax .shaft').count()<=1
            print(name,'role',loc('.scDetail').inner_text(),'arrows',loc('.scSyntax .shaft').count())
            shot(name+'-arrow')
            target.click()
            assert not loc('.scDetail').count()
            for j in range(chunks.count()):
                chunks.nth(j).click()
                if loc('.scSyntax .shaft').count():
                    assert loc('.scSyntax .aim').count()==1
                    print(name,'target',loc('.scSyntax .aim').inner_text())
                    break
            else: raise AssertionError('No modifier linked')
            if name=='article':
                chunks.filter(has_text='listen').first.click()
                print('parallel',loc('.scDetail').inner_text())
                shot(name+'-parallel')
            loc('[data-mode=bilingual]').click()
            assert loc('.scTranslation').inner_text()
            loc('[data-mode=bilingual]').click()
            if back:
                loc('[data-card-action=back]').click()
                p.wait_for_selector('.wordCard [data-a=save].saved')
                assert loc('.wordCard .aiLabel').inner_text()=='本句'
                p.keyboard.press('Escape')
                p.wait_for_selector('.wordCard',state='detached')
        try:
            p.goto(s.BASE)
            open_item(VIDEO,'How Neural Networks Work')
            learning=loc('#c4 .term').filter(has_text=re.compile('^learning$'))
            learning.nth(1).click()
            assert loc('video').evaluate('v=>v.paused')
            save('video')
            grammar('video','that are good')
            learning.first.click()
            loc('.wordCard [data-def="0"]').click()
            p.keyboard.press('Escape')
            learning.first.click()
            loc('.wordCard [data-def="0"][aria-pressed=true]').wait_for()
            word('save')
            loc('.wordCard .saved').wait_for()
            word('close')
            learning.nth(1).click()
            loc('.wordCard .saved').wait_for()
            assert loc('.wordCard .aiLabel').inner_text()=='本句'
            word('sentence')
            loc('.scUnit').first.wait_for(timeout=7000)
            loc('[data-card-action=practice]').click()
            loc('#shadow [data-act=grammar]').click()
            loc('.scUnit').first.wait_for()
            loc('[data-card-action=play]').click()
            p.wait_for_function("!document.querySelector('video').paused")
            loc('video').evaluate('v=>v.pause()')
            assert not loc('.scPopup').count()
            loc('#caption .term').first.click()
            loc('.wordCard [data-a=save]').wait_for()
            word('close')
            print('PASS video: selected occurrence, manual choice, repeat open, practice, playback, caption')
            open_item(ARTICLE,'GPT-Live')
            el=loc('#localStory .readLine[data-i="1"] .readWord').filter(has_text='natural').first
            el.click()
            save('article')
            grammar('article','used to')
            assert loc('#dialog').is_visible()
            frag=loc('#localStory .readLine[data-i="1"]').first
            frag.focus()
            p.keyboard.press('Enter')
            loc('.scUnit').first.wait_for(timeout=7000)
            p.keyboard.press('Escape')
            p.keyboard.press('Escape')
            loc('#dialog').wait_for(state='hidden')
            print('PASS article: nested dialog, cached grammar, Escape')
            loc('#search').fill('')
            go('papers')
            loc('.paperRow button[data-open]').filter(has_text='Interaction-as-a-Judge').first.click()
            el=loc('.pdfWords span').filter(has_text='sophisticated').first
            el.click()
            save('paper')
            grammar('paper','such as')
            el.dblclick()
            loc('.scUnit').first.wait_for(timeout=3000)
            assert loc('#paperOutline').is_visible()
            loc('[data-card-action=close]').click()
            assert not loc('.scPopup').count()
            saved=json.loads(s.clip_sync.BOOK.read_text(encoding='utf8'))['words']
            print('saved',[(w['word'],len(w['senses'])) for w in saved])
            # An AI meaning can match the dictionary exactly, in which case both
            # occurrences should share one sense but retain their own contexts.
            assert len(saved)==3
            entry=next(w for w in saved if w['word']=='learning')
            assert {c.get('occurrence',1) for sense in entry['senses'] for c in sense['contexts']}=={1,2}
            assert all(c['text'] for w in saved for sense in w['senses'] for c in sense['contexts'])
            assert not errors,errors
            print('PASS paper: selection and original. All three pages saved with context, clean JS console.')
        except Exception:
            print('errors',errors,loc('.studyCardHost:visible').all_inner_texts())
            shot('failure')
            raise
        finally:
            b.close()
            server.close()
if __name__=='__main__':
    if '--live' not in sys.argv:
        sys.exit('Pass --live to use the configured AI for three published examples. Add --fresh to ignore cached answers.')
    with tempfile.TemporaryDirectory() as root:
        run(Path(root))
