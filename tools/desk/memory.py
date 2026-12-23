"""Local vocabulary API. The previous app remains a read-only import source."""
from contextlib import closing, contextmanager
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import random
import re
import sqlite3
import time
from uuid import uuid4

import library as lib
import clip_sync
import sentences
from vocab_core import PERSONAL, assessment, catalogue, entries, reviews, scheduler as sch, store
from vocab_core.study_queue import STUDY_ORDERS, StudyQueue


DB = Path(os.environ.get('SHIBEI_LEARNING_DB', lib.DB.with_name('learning.sqlite')))
SOURCE = Path(os.environ.get('SHIBEI_VOCAB_USERDATA',
    r'D:\personal_project\doing\vocab-app\本机数据\Windows-1.5.0\userdata'))
BOOK = clip_sync.BOOK

REVIEW_DEFAULTS = dict(memory_mode='fsrs', study_order='mixed', auto_hide=True, version=0)


def _preferences(s):
    return {**REVIEW_DEFAULTS, **s.p.get('shibei_review', {})}


def _save_preferences(s, data):
    current = _preferences(s)
    if data.get('version') != current['version']:
        raise ValueError('设置已更新，请重新打开单词卡设置。')
    if (data.get('memory_mode') not in sch.MEMORY_MODES
            or data.get('study_order') not in STUDY_ORDERS
            or type(data.get('auto_hide')) is not bool):
        raise ValueError('请检查单词卡设置。')
    saved = {key:data[key] for key in REVIEW_DEFAULTS}
    if saved != current:
        saved['version'] += 1
        s.p['shibei_review'] = saved
        s.dirty = True
    return saved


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
        return dict(_personal(s), available=True, mode=_preferences(s)['memory_mode'])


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
                preferences=_preferences(s), revision=s.revision, imported=s.imported,
                quiz_active=bool(p.get('quiz_session')))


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


_TOKEN = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")


def _transcript(key):
    if not isinstance(key,str) or not re.fullmatch('[0-9a-f]{24}',key):
        return None
    try:
        with closing(sqlite3.connect(lib.DB.resolve().as_uri()+'?mode=ro',uri=True,timeout=.1)) as conn:
            item = lib.get_item(conn,key)
        if not item.get('sub') or any(str(item.get(k,'')).startswith(('\\\\','//')) for k in ('sub','file')):
            return None
        return sentences.cached_text(item)
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,sqlite3.Error):
        return None


def _complete(text, hit, transcript):
    """A legacy cue may straddle two sentences. Locate the selected occurrence, not just its lemma."""
    joined,lines = transcript
    offset = joined.find(text)
    if offset<0 or joined.find(text,offset+1)>=0:
        return None
    pos = offset+hit.start()
    for line in lines:
        if pos<len(line):
            if not sentences.endmark(line,'') or re.search(r'[\u3400-\u9fff]',line):
                return None
            count = 0
            for match in _TOKEN.finditer(line):
                if match[0].casefold()==hit[0].casefold():
                    count += 1
                    if match.start()==pos:
                        return dict(text=line,raw=match[0],occurrence=count)
            return None
        pos -= len(line)+1
    return None


def _cue(word, row, transcript=_transcript):
    """Only return the English text and selected spelling, never a gloss or source label."""
    text = (row.get('text') or row.get('example') or '').strip()
    if not text or re.search(r'[\u3400-\u9fff]',text):
        return None
    text = ' '.join(text.split())
    tokens = list(_TOKEN.finditer(text))
    if len(tokens)<2:
        return None
    occurrence = row.get('occurrence',1)
    if type(occurrence)!=int or occurrence<1:
        return None
    raw = (row.get('raw') or word).casefold()
    hits = [t for t in tokens if t[0].casefold()==raw]
    if not hits and not row.get('raw'):
        # Old entries saved the lemma only. Don't guess which word to highlight
        # if several different spellings in the sentence match it.
        from lemminflect import getAllLemmas
        hits = [t for t in tokens if any(raw in variants for variants in getAllLemmas(t[0].lower()).values())]
        if len({t[0].casefold() for t in hits})>1:
            return None
    if len(hits)<occurrence:
        return None
    hit = hits[occurrence-1]
    complete = sentences.endmark(text,'')
    if row.get('media_id') and (not complete or not row.get('raw')):
        cached = transcript(row['media_id'])
        if cached:
            return _complete(text,hit,cached)
    if not complete or (not row.get('raw') and text[0].islower()):
        return None
    return dict(text=text,raw=hit[0],occurrence=occurrence)


def _focus(word, turn, source=None, transcript=_transcript):
    """Rotate meanings first, then examples within each meaning. No extra FSRS state."""
    senses = word.get('senses') or []
    matches = {}
    owners = {}
    for index,sense in enumerate(senses):
        for n,row in enumerate(sense.get('contexts') or []):
            if source is not None and row.get('media_id')!=source:
                continue
            cue = _cue(entries.word_caption(word),row,transcript)
            if cue:
                # A user can save two interpretations at one position. An
                # identical prompt must not silently accept only one of them.
                key = (' '.join(cue['text'].split()),cue['raw'].casefold(),cue['occurrence'])
                matches.setdefault(index,{})[key] = (n,cue)
                owners.setdefault(key,set()).add(index)
    valid = []
    for index,rows in matches.items():
        examples = [row for key,row in rows.items() if len(owners[key])==1]
        if examples:
            valid.append((index,examples))
    if not valid:
        return None
    index,examples = valid[turn % len(valid)]
    n,cue = examples[turn // len(valid) % len(examples)]
    sense = senses[index]
    meaning = entries.meaning(dict(s=sense['meaning'],pos=sense.get('pos')))
    return dict(cue=cue, sense=index, example=n, meaning=meaning)


def _source_words(s, data):
    """Separate, voluntary practice. Never disturb the current card, scores or queue."""
    source = data.get('id')
    turn = data.get('turn',0)
    if not isinstance(source,str) or not source.strip() or type(turn)!=int or turn<0:
        raise ValueError('请选择资料。')
    rows = []
    transcript = lru_cache(maxsize=1)(_transcript)
    for word in _words(s,PERSONAL):
        target = _focus(word,turn,source,transcript)
        if target:
            rows.append(dict(word=entries.word_caption(word),ipa=entries.pronunciation(word),
                             cue=target['cue'],meaning=target['meaning']))
    return dict(total=len(rows),rows=[] if data.get('count_only') else rows)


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
    if book==PERSONAL and data.get('newest'):
        words = reversed(words)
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
                      study_order=getattr(s,'study_order','review_first'),
                      memory_mode=p['memory_mode'],retry_gap=p.get('retry_gap',4))


def _revision(word):
    return hashlib.sha256(store.dump(_details(word)).encode()).hexdigest()


def _study_label(kind, state):
    if kind == 'new':
        return '新词'
    if kind == 'retry' or (state or {}).get('streak', 0):
        return '重考'
    return '复习'


def _issue(s, engine, item):
    s.dirty = True
    s.p['cursors'][s.p['book']] = engine.cursor
    if not item:
        s.issued = None
        return dict(_status(s),card=None)
    word = item['w']
    content = _revision(word)
    focus = None
    if getattr(s, 'context_review', True) and len(word.get('senses') or []) > 1:
        focus = _focus(word,item['expected_state_revision'])
    if (not s.issued or s.issued['presentation']!=item['presentation_id']
            or (s.p['study_mode']=='brush' and s.issued['mode']!='brush')
            or s.issued['content']!=content or s.issued.get('focus')!=focus):
        mode = s.p['study_mode']
        opts = {'options':[], 'correct':None}
        if mode == 'choice':
            try:
                opts = catalogue.load().options(s.p['book'],word)
                if focus:
                    # Distractors are filtered against all known meanings of the word.
                    opts['options'][opts['correct']] = focus['meaning']
            except ValueError:
                # A personal entry without three distinct distractors still has a self-rating.
                mode = 'brush'
        s.issued = dict(token=uuid4().hex,presentation=item['presentation_id'],
                        content=content,mode=mode,focus=focus,**opts)
    card = dict(token=s.issued['token'],kind=item['kind'],mode=s.issued['mode'],
                word=entries.word_caption(word),ipa=entries.pronunciation(word),
                options=s.issued['options'],study_label=_study_label(item['kind'], item['st']))
    if card['mode']=='brush':
        card.update(_details(word))
    if focus:
        card['cue'] = focus['cue']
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
    details = _details(word)
    if getattr(s, 'context_review', True):
        if event.get('focus'):
            details['focus'] = event['focus']
        elif len(details['senses'])==1:
            # Keep the single-meaning front fast, but show a complete example after rating.
            details['focus'] = _focus(word,event['expected_state_revision'])
    return dict(_status(s),result=dict(details,review_id=event['review_id'],
                 feedback=event['ui_feedback'],correct=event.get('correct_index'),due=state.get('due'),
                 study_label=_study_label(event['queue_before']['current']['kind'], event['state_before']),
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
    if issued.get('focus'):
        request['focus'] = issued['focus']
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


@contextmanager
def _review_scope(s, data):
    """Use the collected words without replacing the imported book or its preferences."""
    if data.get('scope') != 'personal':
        yield
        return
    if data.get('op','status') not in ('status','next','browse','answer','correct','undo','sourceWords','preferences'):
        raise ValueError('这里只复习已收录的单词。')
    preferences = _preferences(s)
    s.study_order = preferences['study_order']
    s.context_review = False
    defaults = dict(book=PERSONAL, study_mode='brush', memory_mode=preferences['memory_mode'])
    saved = {k:s.p[k] for k in defaults}
    s.p.update(defaults)
    try:
        yield
    finally:
        s.p.update(saved)


def dispatch(data):
    op = data.get('op','status')
    if data.get('scope')=='personal':
        data = dict(data,book=PERSONAL)
    if op == 'quiz':
        # Construct the immutable measurement bank before taking a write lock.
        bank = catalogue.load().assessment()
    with _db(force=op=='sync') as s, _review_scope(s,data):
        if op=='preferences' and data.get('scope')=='personal':
            return _save_preferences(s,data)
        if op in ('status','sync'):
            return _status(s)
        if op=='books':
            return dict(books=[catalogue.personal_meta(len(s.words)),*catalogue.load().summaries],book=s.p['book'])
        if op=='browse':
            return _browse(s,data)
        if op=='sourceWords':
            return _source_words(s,data)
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
