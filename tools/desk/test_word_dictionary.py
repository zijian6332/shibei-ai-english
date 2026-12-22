"""Edge checks against a disposable catalogue and book. Pass --live for configured AI."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
from unittest.mock import patch, Mock

from playwright.sync_api import sync_playwright
from waitress import create_server

ARTICLE='59a3bc9939b05d6be576fd5b'

def exercise(tmp,live):
    os.environ['STUDY_DESK_PORT']='18794'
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
    out=s.ROOT/'04_学习记录'/'拾贝统一卡片验收'
    out.mkdir(exist_ok=True,parents=True)
    endpoint=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=5)
    threading.Thread(target=endpoint.run,daemon=True).start()
    remote=s.requests.post
    calls=[]
    def post(*args,**kw):
        data=json.loads(kw['json']['messages'][1]['content'])
        assert kw['json']['thinking']=={'type':'disabled'}
        calls.append((data['selected'],data.get('lemma')))
        if live:
            return remote(*args,**kw)
        pos,meaning,ipa={'full-duplex':('adj.','全双工的','/ˌfʊl ˈduːpleks/'),
                         'benchmarks':('n.','基准测试','[ˈbentʃmɑːrk]'),
                         'natural':('adj.','自然的','invalid'),
                         'step-by-step':('adj.','分步的','step baɪ step')}[data['selected']]
        return Mock(**{'json.return_value':dict(choices=[dict(finish_reason='stop',message=dict(
            content=json.dumps(dict(meaning=meaning,ipa=ipa,pos=pos,why='结合本句的搭配判断。'))))])})
    with patch.object(s.requests,'post',side_effect=post),sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        try:
            p=b.new_page(viewport=dict(width=1390,height=915))
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(s.BASE+'/') else r.abort())
            l=p.locator
            p.set_default_timeout(15000)
            p.goto(s.BASE)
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
            if live:p.screenshot(path=out/'AI新词.png')
            click('add')
            l('.bankStatus').wait_for()
            assert not s.clip_sync.BOOK.exists()
            click('close')
            p.reload()
            article()
            open_word(13,'full-duplex')
            assert l('.bankStatus').count() and l('.wordCard .ipa').inner_text()==ipa
            assert l('.wordCard .pos').inner_text() and len(calls)==1
            if live:p.screenshot(path=out/'个人词库.png')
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
            assert len(calls)==4 and not errors,errors
            print('PASS',calls,[(e['word'],e['meaning'],e['ipa']) for e in book])
        except Exception:
            print(errors,l('.wordCard').all_inner_texts())
            p.screenshot(path=Path(tempfile.gettempdir())/'shibei-word-failure.png')
            raise
        finally:
            b.close()
            endpoint.close()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:
        exercise(Path(root),'--live' in sys.argv)
