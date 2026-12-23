"""Read vocab-app's packaged dictionary, plus the learner's own local additions."""
from functools import lru_cache
import json
import re
import os
from pathlib import Path

import library as lib
import clip_sync
import study
from word_forms import base_form, suggested_pos


@lru_cache(maxsize=1)
def _bank(path):
    if not path.exists():
        return {}
    return {row['w'].casefold(): row for row in json.loads(path.read_text(encoding='utf-8-sig'))}


def _entry(lemma,meaning,ipa,source,positions=()):
    if not positions:
        positions=re.findall(r'(?:^|[;；\n])\s*([a-zA-Z]+\.)',meaning)
    pos={study.clean_pos(p) for p in positions} - {''}
    return dict(lemma=lemma,meaning=meaning,ipa=study.clean_ipa(ipa),source=source,
                pos=next(iter(pos)) if len(pos)==1 else '')


def _init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS user_dictionary(
        word TEXT NOT NULL COLLATE NOCASE, pos TEXT NOT NULL, meaning TEXT NOT NULL,
        ipa TEXT NOT NULL, PRIMARY KEY(word,pos,meaning))""")


def _personal(forms):
    with lib.db() as c:
        _init(c)
        marks=','.join('?' for _ in forms)
        rows=c.execute(f'SELECT * FROM user_dictionary WHERE word IN ({marks}) ORDER BY rowid',forms)
        by_word={}
        for r in rows:
            by_word.setdefault(r['word'].casefold(),[]).append(r)
    return by_word


# Fill gaps in the packaged exam dictionary without editing it, the personal
# dictionary or the meanings already chosen by the reader.
_SUPPLEMENTS={
    'architecture':'n.架构', 'mechanism':'n.机制', 'alignment':'n.对齐',
    'implementation':'n.实现', 'generalization':'n.泛化', 'prompt':'n.提示词',
    'dataset':'n.数据集', 'bank':'n.河岸', 'model':'v.建模',
}
_TECHNICAL=re.compile(
    r'\b(?:AI|ML|LLMs?|GPT|neural|networks?|attention|transformers?|datasets?|'
    r'models?|software|hardware|systems?|computer|learning|agents?|algorithms?|'
    r'training|inference|framework|code|parameters?|evaluation|architecture)\b',re.I)


def _dictionary(form,row,word,text,occurrence):
    meaning=row.get('s','')
    extra=_SUPPLEMENTS.get(form,'')
    positions=list(row.get('pos') or [])
    if extra and extra.split('.',1)[1] not in meaning:
        meaning=meaning+'；'+extra
        positions.append(extra.partition('.')[0]+'.')
    entry=_entry(form,meaning,row.get('ipa',''),'bank',positions)
    if not isinstance(text,str) or not text or len(text)>4000:
        return entry
    # Keep the full dictionary string stable. The UI ranks just the current
    # occurrence, so two instances of a homograph need not share a default.
    if len(set(positions))>1:
        entry['suggested_pos']=suggested_pos(word,text,occurrence)
    if extra:
        try:
            _,match=study._selected_word(word,text,occurrence)
        except ValueError:
            return entry
        vicinity=text[max(0,match.start()-70):match.start()]+' '+text[match.end():match.end()+70]
        if form=='bank':
            before=text[:match.start()]
            after=text[match.end():]
            prefer=re.search(r'\b(?:river|stream|lake)\s*$',before,re.I) or re.match(
                r'\s+of\s+(?:the\s+|a\s+)?(?:river|stream|lake)\b',after,re.I)
        else:
            prefer=form=='dataset' or _TECHNICAL.search(vicinity)
        if prefer:
            entry['suggested']=extra
    return entry


def lookup(word, text='', occurrence=1, *, exact=False):
    word=word.strip().strip("’'")
    key=word.casefold()
    data=Path(os.getenv('SHIBEI_VOCAB_DATA',lib.HERE.parent/'desktop/bin/data'))
    bank=_bank(data/'bank.json' if (data/'bank.json').exists() else clip_sync.APP.parent/'_internal/data/bank.json')
    lemma=word if exact else base_form(word,text,occurrence,positions=bank.get(key,{}).get('pos') or ())
    forms=list(dict.fromkeys([lemma.casefold(),key]))
    personal={} if forms[0] in bank else _personal(forms)
    for form in forms:
        if form in bank:
            return _dictionary(form,bank[form],word,text,occurrence)
        if form in personal:
            rows=personal[form]
            return _entry(rows[0]['word'],'；'.join(r['pos']+r['meaning'] for r in rows),
                          next((r['ipa'] for r in rows if r['ipa']),''),'personal',[r['pos'] for r in rows])
    # Include unknown words collected before the personal dictionary was introduced.
    if clip_sync.BOOK.is_file():
        entries=json.loads(clip_sync.BOOK.read_text(encoding='utf-8-sig')).get('words',[])
        for form in forms:
            for item in entries:
                if item['word'].casefold()==form and item.get('meaning'):
                    return _entry(item['word'],item['meaning'],item.get('ipa',''),'review')
    return _entry(lemma,'','','missing')


def context(entry,word,text,occurrence,*,cache_only):
    result=study.in_context(word,text,cache_only=cache_only,occurrence=occurrence,
                            need_ipa=not entry['ipa'],lemma=entry['lemma'],local_pos=entry['pos'])
    return {**result,'ipa':entry['ipa'] or result['ipa'],'pos':result['pos'] or entry['pos']}


def has_context(word,text,occurrence):
    """An isolated token is not sentence context, even if it has punctuation."""
    if not isinstance(text,str) or not 1<=len(text)<=4000:
        return False
    try:
        study.context_word(word,text,occurrence)
    except ValueError:
        return False
    return len(re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*",text))>1


def encounters(saved,row=None):
    """Keep unconfirmed examples local and out of the FSRS and writing collections."""
    term=saved['word'].casefold()
    confirmed=[c for s in clip_sync.senses_for(saved) for c in s.get('contexts',[])]
    def known(r):
        return any(clip_sync.same_context(r,c) for c in confirmed)
    with lib.db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS word_encounters(
            lemma TEXT NOT NULL, location TEXT NOT NULL, example TEXT NOT NULL,
            PRIMARY KEY(lemma,location))""")
        if row and not known(row):
            marker=lib.identity(lib.dump([*clip_sync.context_key(row),row['raw'].casefold()]))
            c.execute('INSERT OR IGNORE INTO word_encounters VALUES(?,?,?)',
                      (term,marker,lib.dump(row)))
        rows=c.execute('SELECT example FROM word_encounters WHERE lemma=? ORDER BY rowid DESC',(term,))
        return [item for item in (json.loads(r[0]) for r in rows) if not known(item)]


def add(word,meaning,pos,ipa):
    """Only personal entries are writable. The built-in exam vocabulary stays intact."""
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z'’-]{0,69}", word) or not meaning or len(meaning)>300:
        raise ValueError('请检查词形和释义。')
    entry=lookup(word,exact=True)
    if entry['source']=='bank':
        return entry
    word=entry['lemma']
    pos=study.clean_pos(pos)
    ipa=study.clean_ipa(ipa)
    with lib.db() as c:
        _init(c)
        c.execute("""INSERT INTO user_dictionary(word,pos,meaning,ipa) VALUES(?,?,?,?)
            ON CONFLICT(word,pos,meaning) DO UPDATE SET ipa=excluded.ipa
            WHERE user_dictionary.ipa='' AND excluded.ipa!=''""",(word,pos,meaning,ipa))
    return lookup(word,exact=True)
