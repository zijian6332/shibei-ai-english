"""Edge checks against a disposable catalogue and book. Pass --live for configured AI."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from unittest.mock import patch, Mock

from playwright.sync_api import sync_playwright
from study_test_host import private_host

ARTICLE='59a3bc9939b05d6be576fd5b'

def exercise(tmp,live):
    import server as s
    with sqlite3.connect(s.lib.DB.as_uri()+'?mode=ro',uri=True) as source:
        with sqlite3.connect(tmp/'catalog.db') as copy:
            source.backup(copy)
            copy.execute("delete from study_cache")
            copy.execute("drop table if exists user_dictionary")
        copy.close()
    source.close()
    s.lib.DB=tmp/'catalog.db'
    s.clip_sync.ROOT=tmp
    (tmp/'logs').mkdir()
    s.clip_sync.BOOK=tmp/'book.json'
    s.clip_sync.ARCHIVE=tmp/'backup.json'
    import memory
    memory.DB=tmp/'learning.sqlite'
    memory.SOURCE=tmp/'empty'
    memory.BOOK=s.clip_sync.BOOK
    out=Path(os.getenv('SHIBEI_TEST_SHOTS',s.ROOT/'04_学习记录'/'拾贝统一卡片验收'))
    if live:out.mkdir(exist_ok=True,parents=True)
    remote=s.requests.post
    calls=[]
    def post(*args,**kw):
        data=json.loads(kw['json']['messages'][1]['content'])
        assert kw['json']['thinking']=={'type':'disabled'}
        calls.append((data['selected'],data.get('lemma')))
        if live:
            assert data['selected'] in ('full-duplex','benchmarks','natural','step-by-step','novel')
            assert len(calls)<=6
            started=time.monotonic()
            response=remote(*args,**kw)
            elapsed=time.monotonic()-started
            usage=response.json().get('usage',{}) if response.ok else {}
            print('LIVE',kw['json']['model'],data['selected'],response.status_code,
                  f'{elapsed:.2f}s','tokens',usage.get('total_tokens'),'thinking disabled',flush=True)
            return response
        pos,meaning,ipa={'full-duplex':('adj.','全双工的','/ˌfʊl ˈduːpleks/'),
                         'benchmarks':('n.','基准测试','[ˈbentʃmɑːrk]'),
                         'natural':('adj.','自然的','invalid'),
                         'step-by-step':('adj.','分步的','step baɪ step')}[data['selected']]
        return Mock(**{'json.return_value':dict(choices=[dict(finish_reason='stop',message=dict(
            content=json.dumps(dict(meaning=meaning,ipa=ipa,pos=pos,why='结合本句的搭配判断。'))))])})
    with private_host(s) as attach,patch.object(s.requests,'post',side_effect=post),sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        try:
            p=b.new_page(viewport=dict(width=1390,height=915))
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            l=p.locator
            p.set_default_timeout(15000)
            attach(p)
            def article():
                l('.nav[data-id=all]').click()
                l('#search').fill('GPT-Live')
                l('article[data-id="'+ARTICLE+'"]').click()
            def open_word(i,word):
                l('#localStory .readLine[data-i="'+str(i)+'"] .readWord').get_by_text(word,exact=True).first.click()
                l('.wordCard [data-a=save]').wait_for()
            def click(a):
                l('.wordCard [data-a='+a+']').click()
            def ai():
                click('ai')
                p.wait_for_selector('.wordCard .aiLabel,.wordCard .wcError',timeout=80000)
                print(l('.wordCard').inner_text().replace('\n',' ')[:160])
                assert not l('.wordCard .wcError').count()
                assert l('.wordCard .pos').inner_text().endswith('.')
                ipa=l('.wordCard .ipa').inner_text()
                assert '[' in ipa and ipa.endswith(']') and not '[[' in ipa
                return ipa
            article()
            open_word(0,'full-duplex')
            assert not l('.wordCard .ipa').count()
            ipa=ai()
            assert calls==[('full-duplex','full-duplex')]
            if live:l('.wordCard').screenshot(path=out/'AI新词.png')
            click('add')
            l('.bankStatus').wait_for()
            assert not s.clip_sync.BOOK.exists()
            click('close')
            p.reload()
            article()
            open_word(13,'full-duplex')
            assert l('.bankStatus').count() and l('.wordCard .ipa').inner_text()==ipa
            assert l('.wordCard .pos').inner_text() and len(calls)==1
            if live:l('.wordCard').screenshot(path=out/'个人词库.png')
            click('close')
            open_word(0,'full-duplex')
            assert l('.wordCard .aiLabel').count() and len(calls)==1
            click('save')
            l('.wordCard .saved').wait_for()
            click('close')
            open_word(24,'benchmarks')
            assert '收录为 benchmark' in l('.wordCard').inner_text()
            assert not l('.wordCard [data-a=edit],.wordCard form').count()
            assert not l('.wordCard .ipa').count()
            ai()
            assert calls[-1]==('benchmarks','benchmark')
            assert not l('.wordCard [data-a=add]').count()
            click('close')
            open_word(1,'natural')
            old=l('.wordCard .ipa').inner_text()
            assert ai()==old and calls[-1]==('natural',None)
            click('close')
            open_word(2,'step-by-step')
            ai()
            click('save')
            l('.wordCard .saved').wait_for()
            l('.wordCard .bankStatus').wait_for()
            click('close')
            book=s.words()
            assert len(book)==2 and all(e.get('ipa') and e['meaning'].startswith(e['senses'][0]['pos']) for e in book)
            assert s.lookup('STEP-BY-STEP')['source']=='personal'
            assert s.lookup('full-duplex')['source']=='personal'
            # Two short, non-personal examples for polysemy and cache isolation.
            p.evaluate("""id=>{
              const host=document.querySelector('#localStory')
              for(const text of ['We tested a novel neural network architecture.', 'She read a novel.']){
                const el=document.createElement('p')
                el.className='wordFixture'
                el.textContent=text
                host.prepend(el)
                shibeiStudyText(el,{id})
              }
            }""",ARTICLE)
            def novel(index,title):
                l('.wordFixture').nth(index).get_by_text('novel',exact=True).click()
                l('.wordCard [data-a=save]').wait_for()
                assert title in l('.wordCard .wcSense').inner_text()
                assert not l('.wordCard .wcExamples,.wordCard .wcOthers').count()
            novel(1,'新颖的')
            click('save')
            l('.wordCard .saved').wait_for()
            click('close')
            initial=s.clip_sync.BOOK.read_bytes()
            for _ in range(2):
                novel(0,'小说')
                click('examples')
                assert l('.wcExamples section').count()==2
                assert l('.wcExamples mark').count()==2
                assert '释义待确认' in l('.wcExamples').inner_text()
                click('close')
            assert s.clip_sync.BOOK.read_bytes()==initial
            novel(0,'小说')
            click('meanings')
            l('.wcAlt .def').filter(has_text='新颖的').click()
            click('close')
            novel(0,'新颖的')
            click('meanings')
            l('.wcAlt .def').filter(has_text='小说').click()
            click('save')
            l('.wordCard .saved').wait_for()
            click('close')
            novel(0,'小说')
            click('examples')
            assert l('.wcExamples section').count()==2
            assert '释义待确认' not in l('.wcExamples').inner_text()
            saved=[word for word in s.words() if word['word']=='novel']
            assert len(saved)==1 and [r['meaning'] for r in saved[0]['senses']]==['新颖的','小说']
            print('PASS word history, unconfirmed encounters, manual choice, two senses, no auto AI')
            assert len(calls)==4 and not errors,errors
            print('PASS',calls,[(e['word'],e['meaning'],e['ipa']) for e in book])
            if live:
                click('close')
                for i,meaning,pos in [(1,'新颖的','adj.'),(0,'小说','n.')]:
                    novel(i,meaning)
                    ai()
                    card=l('.wordCard')
                    assert card.locator('.pos').inner_text()==pos
                    before=card.locator('.wcSense').inner_text()
                    card.screenshot(path=out/f'novel-{pos[:-1]}.png')
                    click('close')
                    l('.wordFixture').nth(i).get_by_text('novel',exact=True).click()
                    card.locator('.aiLabel').wait_for()
                    assert card.locator('.wcSense').inner_text()==before
                    click('close')
                assert calls[4:]==[('novel',None)]*2 and not errors,errors
                print('PASS real polysemy, reopen each sense without another API call')
        except Exception:
            print(errors,l('.wordCard').all_inner_texts())
            p.screenshot(path=Path(tempfile.gettempdir())/'shibei-word-failure.png')
            raise
        finally:
            b.close()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:
        exercise(Path(root),'--live' in sys.argv)
