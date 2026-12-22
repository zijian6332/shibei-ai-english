"""Read vocab-app's packaged dictionary, plus the learner's own local additions."""
from functools import lru_cache
import json
import re
import os
from pathlib import Path

import library as lib
import clip_sync
import study
from word_forms import base_form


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
            r=bank[form]
            return _entry(form,r.get('s',''),r.get('ipa',''),'bank',r.get('pos'))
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
