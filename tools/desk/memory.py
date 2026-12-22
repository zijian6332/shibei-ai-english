"""Local vocabulary API. The previous app remains a read-only import source."""
import hashlib
import os
from pathlib import Path
import random
import time
from uuid import uuid4

import library as lib
import clip_sync
from vocab_core import PERSONAL, assessment, catalogue, entries, reviews, scheduler as sch, store
from vocab_core.study_queue import StudyQueue


DB = Path(os.environ.get('SHIBEI_LEARNING_DB', lib.DB.with_name('learning.sqlite')))
SOURCE = Path(os.environ.get('SHIBEI_VOCAB_USERDATA',
    r'D:\personal_project\doing\vocab-app\本机数据\Windows-1.5.0\userdata'))
BOOK = clip_sync.BOOK


def _db(source=None, force=False):
    return store.transaction(DB, SOURCE if source is None else source, BOOK, clip_sync.combine_word, force)


def init(source=None):
    """Import once. Subsequent calls never replace SQLite data with the legacy profile."""
    if source is not None and not (Path(source)/'progress.json').is_file():
        raise ValueError('备份目录缺少 progress.json，未导入。')
    with _db(source) as s:
        return s.imported


def _key(word):
    return 'linguaclip:' + word.strip().casefold()


def _stats(s, keys, excluded=(), known=()):
    now = time.time()
    total = due = fresh = 0
    soon = None
    states = s.p['states']
    for k in keys:
        if k in excluded:
            continue
        total += 1
        state = states.get(k)
        if not state:
            fresh += k not in known
        elif sch._is_learning(state):
            t = state['due']
            if t <= now:
                due += 1
            elif soon is None or soon > t:
                soon = t
        elif sch._is_new(state):
            fresh += 1
    return dict(total=total, due=due, next_due=soon, new=fresh, learned=total-fresh)


def _personal(s):
    return {**catalogue.personal_meta(len(s.words)), **_stats(s, s.words)}


def _label(key, state, known=()):
    if sch._is_learning(state):
        return '到期' if state['due'] <= time.time() else '已排期'
    if not state and key in known:
        return '已跳过'
    return '新词' if sch._is_new(state) else '暂停或已掌握'


def personal(words=None):
    """Small summary for the home screen. No textbook load, no queue advancement."""
    with _db() as s:
        for row in words or []:
            key = _key(row['word'])
            state = s.p['states'].get(key)
            row['status'] = _label(key,state)
            if sch._is_learning(state):
                row['due'] = state['due']
            else:
                row.pop('due',None)
        return dict(_personal(s), available=True, mode=s.p['memory_mode'])


def _known(p):
    return set((p.get('prediction_state') or {}).get('selected',[]))


def _excluded(p, book):
    return () if book==PERSONAL else catalogue.load().excluded(p.get('school_knowledge'))


def _words(s, book):
    if not isinstance(book,str):
        raise ValueError('请选择词书。')
    return catalogue.personal_entries(s.words) if book==PERSONAL else catalogue.load().words(book)


def _status(s):
    p = s.p
    personal = _personal(s)
    book = p['book']
    if book == PERSONAL:
        meta = catalogue.personal_meta(len(s.words))
        stats = {k:personal[k] for k in ('total','due','next_due','new','learned')}
    else:
        info = catalogue.load().meta(book)
        meta = catalogue.describe(info)
        stats = _stats(s, info['words'], _excluded(p,book), _known(p))
    return dict(stats, book=meta, personal=personal, mode=p['study_mode'], memory_mode=p['memory_mode'],
                revision=s.revision, imported=s.imported, quiz_active=bool(p.get('quiz_session')))


def _check(s, data):
    if type(data.get('revision')) != int or data['revision'] != s.revision:
        raise ValueError('学习记录已更新，请刷新后重试。')


def _settings(s, data):
    _check(s,data)
    p = s.p
    book = data.get('book',p['book'])
    mode = data.get('mode',p['study_mode'])
    rule = data.get('memory_mode',p['memory_mode'])
    if mode not in ('brush','choice') or rule not in sch.MEMORY_MODES:
        raise ValueError('请选择有效学习方式。')
    if not isinstance(book,str) or book!=PERSONAL and book not in catalogue.load().by_id:
        raise ValueError('请选择已有词书。')
    if (book,mode,rule) != (p['book'],p['study_mode'],p['memory_mode']):
        p.update(book=book, book_confirmed=True, study_mode=mode, memory_mode=rule)
        s.issued = None
        s.revision += 1
        s.dirty = True
    return _status(s)


def _details(word):
    return dict(key=word['w'],word=entries.word_caption(word),ipa=entries.pronunciation(word),
                meaning=entries.meaning(word),context=word.get('context',''),senses=word.get('senses',[]))


def _browse(s, data):
    p = s.p
    book = data.get('book',p['book'])
    query = data.get('q','')
    category = data.get('filter','all')
    limit,offset = data.get('limit',40),data.get('offset',0)
    if (not isinstance(query,str) or category not in ('all','new','learned','due')
            or type(limit)!=int or type(offset)!=int or offset<0 or not 1<=limit<=100):
        raise ValueError('请检查查询条件。')
    query = query.strip().casefold()
    rows = []
    count = 0
    words = _words(s,book)
    excluded = _excluded(p,book)
    known = _known(p)
    for word in words:
        key = word['w']
        state = p['states'].get(key)
        if query and query not in entries.word_caption(word).casefold() and query not in entries.meaning(word).casefold():
            continue
        label = '已跳过' if key in excluded else _label(key,state,known)
        if ((category=='due' and label!='到期') or (category=='new' and label!='新词')
                or (category=='learned' and label in ('新词','已跳过'))):
            continue
        if offset <= count < offset + limit:
            rows.append(dict(_details(word),status=label,due=state['due'] if sch._is_learning(state) else None))
        count += 1
    return dict(rows=rows,total=count,offset=offset,book=book)


def _engine(s):
    p = s.p
    book = p['book']
    words = list(_words(s,book))
    order = p['orders'].get(book) or {}
    if order.get('mode') == 'shuffle':
        random.Random(order.get('seed') or 0).shuffle(words)
    elif order.get('mode') == 'reverse':
        words.reverse()
    record = p['study_records'].setdefault(book,dict(cursor=p['cursors'].get(book,0)))
    return StudyQueue(words,p['states'],record,known=_known(p),excluded=_excluded(p,book),
                      memory_mode=p['memory_mode'],retry_gap=p.get('retry_gap',4))


def _revision(word):
    return hashlib.sha256(store.dump(_details(word)).encode()).hexdigest()


def _issue(s, engine, item):
    s.dirty = True
    s.p['cursors'][s.p['book']] = engine.cursor
    if not item:
        s.issued = None
        return dict(_status(s),card=None)
    word = item['w']
    content = _revision(word)
    if (not s.issued or s.issued['presentation']!=item['presentation_id']
            or s.issued['content']!=content):
        mode = s.p['study_mode']
        opts = {'options':[], 'correct':None}
        if mode == 'choice':
            try:
                opts = catalogue.load().options(s.p['book'],word)
            except ValueError:
                # A personal entry without three distinct distractors still has a self-rating.
                mode = 'brush'
        s.issued = dict(token=uuid4().hex,presentation=item['presentation_id'],
                        content=content,mode=mode,**opts)
    card = dict(token=s.issued['token'],kind=item['kind'],mode=s.issued['mode'],
                word=entries.word_caption(word),ipa=entries.pronunciation(word),
                options=s.issued['options'])
    if card['mode']=='brush':
        card.update(_details(word))
    return dict(_status(s),card=card)


def _next(s):
    engine = _engine(s)
    return _issue(s,engine,engine.next())


def _choice(data):
    n = data.get('choice',-1)
    if n is not None and (type(n)!=int or not 0<=n<=3):
        raise ValueError('请选择一个选项，或点不认识。')
    return n


def _result(s, word, event):
    state = event['state_after']
    return dict(_status(s),result=dict(_details(word),review_id=event['review_id'],
                 feedback=event['ui_feedback'],correct=event.get('correct_index'),due=state.get('due'),
                 can_correct=event['ui_feedback']!='unknown'))


def _after(s, engine):
    s.p['cursors'][s.p['book']] = engine.cursor
    s.dirty = True
    s.revision += 1
    s.issued = None


def _answer(s, data):
    issued = s.issued
    if not issued or issued['token'] != data.get('token'):
        raise ValueError('这张卡片已经更新，请重新取题。')
    engine = _engine(s)
    current = engine.record.get('current')
    if not current or current.get('presentation_id') != issued['presentation']:
        raise ValueError('题目已更新，请重新取题。')
    item = engine._item(current['key'],current['kind'])
    if issued['content'] != _revision(item['w']):
        raise ValueError('单词释义已更新，请重新取题。')
    response,observed,choice = 'self_report','not_observed',None
    if issued['mode']=='choice':
        choice = _choice(data)
        feedback,response = 'unknown','explicit_unknown'
        if choice is not None:
            response = 'choice_answer'
            right = choice==issued['correct']
            observed, feedback = ('correct','known') if right else ('incorrect','unknown')
    else:
        feedback = data.get('feedback')
        if feedback not in ('known','fuzzy','unknown'):
            raise ValueError('请选择认识、模糊或不认识。')
    request = dict(review_id=issued['token'],presentation_id=item['presentation_id'],
                   expected_state_revision=item['expected_state_revision'], word_key=item['w']['w'],
                   book_id=s.p['book'],mode=issued['mode'],ui_feedback=feedback,
                   observed_correctness=observed,response_source=response,chosen_index=choice,
                   correct_index=issued['correct'],hint_exposure_before_answer=False,
                   content_revision=issued['content'],answered_at=sch.utc().isoformat())
    with s.reviews():
        event = reviews.submit_review(s.p,engine,item,request,lambda:_after(s,engine))
    return _result(s,item['w'],event)


def _revise(s, data):
    _check(s,data)
    review_id = data.get('review_id')
    if not isinstance(review_id,str):
        raise ValueError('请选择最近一次作答。')
    engine = _engine(s)
    undo = data['op']=='undo'
    fn = reviews.undo_review if undo else reviews.correct_review
    with s.reviews():
        event = fn(s.p,engine,review_id,lambda:_after(s,engine))
    key = event['word_key']
    if undo:
        return _issue(s,engine,engine._item(key,engine.record['current']['kind']))
    return _result(s,engine.words[engine._indices[key]],event)


def dispatch(data):
    op = data.get('op','status')
    if op == 'quiz':
        # Construct the immutable measurement bank before taking a write lock.
        bank = catalogue.load().assessment()
    with _db(force=op=='sync') as s:
        if op in ('status','sync'):
            return _status(s)
        if op=='books':
            return dict(books=[catalogue.personal_meta(len(s.words)),*catalogue.load().summaries],book=s.p['book'])
        if op=='browse':
            return _browse(s,data)
        if op=='settings':
            return _settings(s,data)
        if op=='next':
            return _next(s)
        if op=='answer':
            request = {k:data[k] for k in ('op','token','choice','feedback') if k in data}
            return s.once(request,lambda:_answer(s,data))
        if op in ('correct','undo'):
            return _revise(s,data)
        if op=='quiz':
            if 'token' in data or 'choice' in data:
                request = dict(op=op,token=data.get('token'),choice=_choice(data))
                return s.once(request,lambda:assessment.quiz(s,bank,request['token'],request['choice']))
            return assessment.quiz(s,bank)
        if op=='quiz_history':
            return assessment.history(s.p)
        raise ValueError('未知的单词操作。')
