"""Dated AI front pages. Published copy is immutable. Reading state lives separately."""
from collections import Counter
import datetime as dt
import json
import re
import threading
from urllib.parse import urlsplit

import featured
import library as lib
import offline
import reader

lock = threading.Lock()
LESS = 'daily-less-v1'
DAILY_SIZE = 'daily-story-count'
STORY_COUNTS = (3, 6, 9)


def daily_size(c):
    count = featured.read(c, DAILY_SIZE, 6)
    return count if type(count) is int and count in STORY_COUNTS else 6


def setup(c):
    c.execute('''CREATE TABLE IF NOT EXISTS newspaper(
        day TEXT NOT NULL, number INTEGER NOT NULL CHECK(number>0), stories TEXT NOT NULL,
        PRIMARY KEY(day,number))''')
    c.execute('CREATE TABLE IF NOT EXISTS news_opens(item TEXT PRIMARY KEY)')


def saved(c, day, number):
    row=c.execute('SELECT stories FROM newspaper WHERE day=? AND number=?',(day,number)).fetchone()
    return json.loads(row[0]) if row else []


def check_issue(day, number):
    if type(number)!=int or not 1<=number<=9999 or not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d\d-\d\d',day):
        raise ValueError('报纸日期或版号不正确。')


def lesson_rows(data):
    """Use the printed copy, independent of feed refreshes and article opens."""
    day,number=data.get('day'),data.get('number')
    check_issue(day,number)
    with lib.db() as c:
        setup(c)
        for story in saved(c,day,number):
            if story['item']==data.get('id'):
                return story,[story['title'],story.get('deck','')]
    raise ValueError('这版报纸没有这篇报道，请重新选择。')


def previous(c, since):
    history=[]
    for row in c.execute('SELECT day,stories FROM newspaper WHERE day>=? ORDER BY day DESC,number DESC',(since,)):
        for s in json.loads(row['stories']):
            history.append(dict(id=s['item'],title=s['original'],source=s['source'],day=row['day'],
                                url=s['url'],topic=s['topic'],related_ids=s.get('related_ids',[])))
    for s in featured.read(c,featured.KEY,[]):
        if s['day']>=since:
            try:
                item=lib.get_item(c,s['item'])
            except ValueError:
                continue
            history.append(dict(id=s['item'],title=item['title'],day=s['day'],source=s['source'],
                                url=item.get('url',''),topic=s['topic']))
    return history


def pool(c, today, history):
    # Only public text feeds. No personal media, Zotero, watch history or vocabulary.
    known={x['id'] for x in history}
    known.update(i for x in history for i in x.get('related_ids',[]))
    counts=Counter()
    choices=[]
    rows=c.execute("""SELECT i.id,i.data,f.source FROM items i
        JOIN feeds f ON f.id=json_extract(i.data,'$.feed')
        WHERE f.kind IN ('资讯','博客') AND json_extract(i.data,'$.kind') IN ('资讯','博客')
        AND json_extract(i.data,'$.date') BETWEEN ? AND ?
        ORDER BY json_extract(i.data,'$.date') DESC,i.id""",
        ((today-dt.timedelta(days=13)).isoformat(),today.isoformat()))
    for r in rows:
        x=json.loads(r['data'])
        url=x.get('url') or ''
        if (r['id'] in known or x.get('arxiv') or x.get('manual') or x.get('custom')
                or not x.get('title') or not url.startswith(('https://','http://'))):
            continue
        dest=urlsplit(url)
        if (dest.hostname in ('arxiv.org','www.arxiv.org','openreview.net','www.openreview.net')
                or dest.path.lower().endswith('.pdf') or dest.username):
            continue
        candidate={k:x.get(k) or '' for k in ('title','date','url','kind','summary')}
        candidate.update(id=r['id'],source=r['source'])
        key=x['date'],r['source']
        counts[key]+=1
        choices.append((counts[key],candidate))
    choices.sort(key=lambda pair:pair[0])
    choices.sort(key=lambda pair:pair[1]['date'],reverse=True)
    return [x for _,x in choices]


def edition(c, day, number, today):
    stories=saved(c,day,number)
    if not stories:
        raise ValueError('找不到这一版报纸。')
    opened={r[0] for r in c.execute('SELECT item FROM news_opens WHERE item IN (%s)' %
                                   ','.join('?' for _ in stories),[s['item'] for s in stories])}
    return dict(day=day,number=number,today=today,stories=stories,opened=sorted(opened),
                less=featured.read(c,LESS,[]),has_next=bool(saved(c,day,number+1)))


def publish(today=None, after=0):
    import news_editor
    today=today or dt.date.today()
    stamp=today.isoformat()
    target=after+1
    with lock:
        with lib.db() as c:
            setup(c)
            if saved(c,stamp,target):
                return edition(c,stamp,target,stamp)
            if after and not saved(c,stamp,after):
                raise ValueError('请从已保存的版面继续翻页。')
            if target != 1:
                return dict(exhausted=True, limited=True, day=stamp, today=stamp, number=after, stories=[])
            size = daily_size(c)
            history=previous(c,(today-dt.timedelta(days=13)).isoformat())
            candidates=pool(c,today,history)
            less=featured.read(c,LESS,[])
        # No write lock while the editor is working. A scheduled refresh can race a click.
        results=news_editor.edit(today,candidates,history,less,size=size) if candidates else []
        indexed={x['id']:x for x in candidates}
        stories=[]
        for result in results:
            row=indexed.pop(result['item'],None)
            if row:
                stories.append(dict(result,source=row['source'],original=row['title'],
                                    url=row['url'],date=row['date']))
            if len(stories)==size:
                break
        with lib.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not saved(c,stamp,target):
                if not stories:
                    return dict(exhausted=True,day=stamp,today=stamp,number=after,stories=[])
                c.execute('INSERT INTO newspaper VALUES(?,?,?)',(stamp,target,lib.dump(stories)))
            return edition(c,stamp,target,stamp)


def archive(c):
    issues=[]
    for row in c.execute('SELECT * FROM newspaper ORDER BY day DESC,number ASC'):
        stories=json.loads(row['stories'])
        issues.append(dict(day=row['day'],number=row['number'],title=stories[0]['title'],count=len(stories)))
    legacy=[]
    for row in featured.read(c,featured.KEY,[]):
        try:
            item=lib.get_item(c,row['item'])
        except ValueError:
            continue
        if item.get('kind') in ('资讯','博客'):
            legacy.append(dict(item=row['item'],title=item['title'],day=row['day']))
    return dict(issues=issues,legacy=legacy,less=featured.read(c,LESS,[]))


def open_article(key):
    with lib.db() as c:
        x=lib.get_item(c,key)
        if not x.get('feed') or x.get('kind') not in ('资讯','博客') or x.get('arxiv'):
            raise ValueError('请选择订阅中的英文报道。')
    error=''
    try:
        offline.ensure(x)
    except (OSError,ValueError) as exc:
        error=str(exc)[:120]
    article=reader.reading(x)
    with lib.db() as c:
        c.execute('INSERT OR IGNORE INTO news_opens(item) VALUES(?)',(key,))
    return dict(article=article,warning=error)


def dispatch(data):
    import news_editor
    today=dt.date.today()
    stamp=today.isoformat()
    op=data.get('op')
    number=data.get('number',1)
    day=data.get('day',stamp)
    check_issue(day,number)
    with lib.db() as c:
        setup(c)
        if op == 'preferences':
            if 'count' in data:
                count = data['count']
                if type(count) is not int or count not in STORY_COUNTS:
                    raise ValueError('每天文章数量请选择 3、6 或 9 条。')
                featured.save(c, DAILY_SIZE, count)
            return dict(count=daily_size(c), counts=STORY_COUNTS)
        if op=='get':
            return edition(c,day,number,stamp)
        if op=='archive':
            return archive(c)
        if op=='less':
            topic=data.get('topic')
            if not isinstance(topic,str) or topic not in news_editor.TOPICS or type(data.get('enabled'))!=bool:
                raise ValueError('请选择已有的新闻分类。')
            c.execute('BEGIN IMMEDIATE')
            less=set(featured.read(c,LESS,[]))
            (less.add if data['enabled'] else less.discard)(topic)
            featured.save(c,LESS,sorted(less))
            return dict(less=sorted(less))
    if op=='front':
        return publish(today)
    if op=='next':
        if day!=stamp:
            raise ValueError('往期版面已归档，请回到今天再加一版。')
        return publish(today,number)
    if op=='open':
        return open_article(data['id'])
    raise ValueError('未知的报纸操作。')
