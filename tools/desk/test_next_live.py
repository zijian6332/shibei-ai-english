"""Use only public media. A throwaway snapshot protects user records."""
import shutil,sqlite3,tempfile,json,sys
from pathlib import Path
import listening as l
import server as s
out=l.lib.ROOT/'04_学习记录/拾听验收_20261220'
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    with l.lib.db() as c,sqlite3.connect(tmp/'test.sqlite') as dst:c.backup(dst)
    dst.close()
    l.lib.DB=tmp/'test.sqlite'
    l.LOCK=tmp/'test.lock'
    l.lib.FRONT=tmp/'front'
    l.lib.HERE=tmp/'desk'
    (l.lib.HERE/'covers').mkdir(parents=True)
    l.VIDEOS=tmp/'media'
    l.CACHE=tmp/'cache'
    l.CACHE.mkdir()
    for f in (l.lib.ROOT/'config/listen-cache').glob('*.srt'):shutil.copy(f,l.CACHE/f.name)
    d=s.state()['listen']
    k=d['pick']['item']
    with l.lib.db() as c:c.execute("UPDATE items SET done=1,touched=? WHERE id=?",(l.time.time(),k))
    profile=l.signal(k,'hard')
    preview=s.state()['listen']['preview']
    print(profile,preview)
    print(l.select(k,k))
    nxt=s.state()['listen']['pick']
    x=s.get(nxt['item'])
    assert nxt['item']!=k and not nxt['fallback']
    assert x['title']==preview['title'] and x['cover'] and len(s.subtitles(x['id']))>7
    report=dict(previous=k,profile=profile,preview=preview,actual=x['title'],url=x['url'],number=nxt["slot"],duration=x["duration"],
                size=Path(x["file"]).stat().st_size,cues=len(s.subtitles(x['id'])),local_fallback=bool(nxt["fallback"]))
    (out/'next.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(report)
