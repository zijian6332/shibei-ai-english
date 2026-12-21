"""Reproducible editorial tests with a disposable DB, no writes to live data or paid calls."""
import datetime as dt
import sqlite3,tempfile
from pathlib import Path
from unittest.mock import patch
import featured as f
lib=f.lib

def run():
    today=f.day()
    with lib.db() as c:
        c.execute("DELETE FROM settings WHERE k in (?,?)",(f.KEY,f.EDITION))
        candidates=f.entries(c,today)
        assert all(x['kind']!='论文' for x in candidates.values())
        assert len(candidates)>12
        ids=list(candidates)
        sample=lib.get_item(c,ids[0])
        # Test a plainly titled story that a keyword-only filter would discard.
        lib.upsert(c,dict(id=ids[0],title='Making sense of the latest release',summary=''))
    log=[]
    def pick(prompt,data,kind):
        assert kind=='editor' and len(data['stories'])<=48
        assert all(set(x)=={'n','date','title','summary','source'} for x in data['stories'])
        log.append(data)
        return dict(result=[dict(n=i,topic='模拟主题',why='测试用') for i in [0,4,2]])
    def sequence():
        with lib.db() as c:c.execute("DELETE FROM settings WHERE k in (?,?)",(f.KEY,f.EDITION))
        with patch.object(f.study,'ask',side_effect=pick):
            f.select(prepare=True)
            first=f.select()
            assert first==f.select() and first['item']==ids[0] and first['ai']
            second=f.select(after=first['item'])
            assert second==f.select(after=first['item']) and second['number']==2
            third=f.select(after=second['item'])
            assert third['number']==3
            assert len({x['item'] for x in (first,second,third)})==3
            return first,second,third
    original=sequence()
    with lib.db() as c:
        c.execute('UPDATE items SET done=1-done,star=1-star,position=1234')
        c.execute('DELETE FROM listen_signals')
        c.execute('DELETE FROM listen_picks')
    assert original==sequence() and len(log)==2 and log[0]==log[1]
    with patch.object(f.study,'ask',side_effect=OSError('offline')):
        fourth=f.select(after=original[2]['item'])
        assert fourth['number']==4 and not fourth['ai']
        assert not f.select(today+dt.timedelta(days=90))
    with patch.object(f.study,'ask',side_effect=pick):
        following=f.select(today+dt.timedelta(days=1))
        assert following['number']==1 and following['ai']
    print('PASS independent inputs, non-keyword selection, 1 call per batch, duplicate POST, offline fallback, date rollover')
    with lib.db() as c:
        articles=[lib.get_item(c,p.name.split('.')[0]) for p in (lib.FRONT/'网页原文').glob('*.html.gz')
                  if c.execute('select id from items where id=?',(p.name.split('.')[0],)).fetchone()]
    kinds=set();styles=set()
    for x in articles:
        d=f.reading(x)
        assert d['rows']
        for block in d['blocks']:
            kinds.add(block['kind'])
            line=''.join(r.get('text','') for r in block['runs']).encode('utf-16-le')
            for start,end,index in block['spans']:
                assert line[start*2:end*2].decode('utf-16-le')==d['rows'][index]
            for r in block['runs']:
                if r.get('image'):assert r['image'].startswith('https://')
                if r.get('style'):styles.add(r['style'])
    print('PASS cached stories',len(articles),kinds,styles)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'test.db'
        with lib.db() as src:
            c=sqlite3.connect(dest);src.backup(c);c.close()
        lib.DB=dest
        run()