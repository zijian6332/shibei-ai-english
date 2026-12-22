"""Resume the original VocabApp CAT without turning estimates into knowledge states."""
from datetime import datetime
import secrets
import time
from uuid import uuid4

from . import vocabulary_test as vt


def summary(event):
    return dict(done=True, estimate=event['vocab'], low=event.get('lo'), high=event.get('hi'),
                answered=event['total'], correct=event['right'], provisional=event.get('provisional', True),
                date=datetime.fromtimestamp(event['ts']).strftime('%Y-%m-%d'))


def history(progress):
    rows = [summary(r) for r in progress.get('history',[]) if isinstance(r,dict)
            and r.get('algo') == vt.ALGORITHM and r.get('completed')
            and all(k in r for k in ('vocab','total','right','ts'))]
    return dict(history=list(reversed(rows)), active=bool(progress.get('quiz_session')))


def _finish(progress, sess, bank):
    if not sess['resp']:
        raise ValueError('没有足够的词汇量测评题目。')
    m = vt.summarize(bank,sess['items'],sess['resp'])
    rows = progress.setdefault('history',[])
    event = next((r for r in rows if r.get('id')==sess['id']),None)
    if event is None:
        event = dict(id=sess['id'])
        rows.append(event)
    event.update(m, completed=True, ts=int(time.time()), started_at=sess['started_at'],
                 vocab=round(m['estimate']), lo=round(m['low']), hi=round(m['high']),
                 right=m['correct_count'], total=m['answered'], population=bank.size)
    progress.pop('quiz_session')
    return summary(event)


def quiz(store, bank, token=None, choice=None):
    progress = store.p
    sess = progress.get('quiz_session')
    if sess is None:
        if token:
            raise ValueError('测评已结束。')
        sess = dict(schema=vt.SESSION_SCHEMA, algo=vt.ALGORITHM, id=uuid4().hex,
                    bank_id=bank.fingerprint, started_at=int(time.time()),
                    state=vt.new_state(secrets.randbits(31)), items=[], resp=[])
        progress['quiz_session'] = sess
    elif not vt.validate_session(sess,bank) or sess.get('resume_disabled'):
        raise ValueError('原测评与当前词库不兼容，已保留记录。')
    items, responses = sess['items'], sess['resp']
    if token:
        if (token != sess.get('shibei_token') or len(items)!=len(responses)+1):
            raise ValueError('测评题目已变化，请继续最新一题。')
        correct = items[-1]['item']['correct_index']
        responses.append(-1 if choice is None else int(choice==correct))
        m = vt.summarize(bank,items,responses)
        sess['state'].update(theta=m['theta'], se=m['se'])
    store.dirty = True
    if len(items)==len(responses):
        record = vt.next_item(bank,sess['state'],items,responses)
        if record is None:
            return _finish(progress,sess,bank)
        items.append(record)
        sess['state']['asked'].append(record['key'])
        sess['shibei_token'] = uuid4().hex
    sess.update(i=len(items)-1, updated_at=int(time.time()))
    if not vt.validate_session(sess,bank):
        raise ValueError('测评未通过校验，本题未保存。')
    item = items[-1]['item']
    return dict(done=False, token=sess.setdefault('shibei_token',uuid4().hex),
                word=item['word'], options=[x['text'] for x in item['options']],
                answered=len(responses), min=vt.MIN_ITEMS, max=vt.MAX_ITEMS)
