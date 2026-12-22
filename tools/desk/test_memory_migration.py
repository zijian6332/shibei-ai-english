"""Optional offline parity check. Pass an explicit backup folder to run.

    python test_memory_migration.py <backup-userdata>

No data is loaded unless invoked explicitly. All review mutations occur in a
temporary copy. This compares existing active cards, not newly minted card IDs.
"""
import argparse
from contextlib import closing
import copy
import json
from pathlib import Path
import random
import shutil
import sqlite3
import sys
import tempfile
import time
from unittest.mock import patch
import uuid

import memory
from vocab_core import DATA, study_queue


def verify(backup, target):
    # The original application is never started. Compare its pure Python queue
    # and its stable catalogue with the isolated SQLite API, under one clock.
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(DATA.parent),str(DATA.parent/'app')]
    from app import (scheduler as legacy, study_queue as original, books, entries,
                     linguaclip_book, school_knowledge, book_meanings)
    source = target/'copy'
    source.mkdir()
    for f in ('progress.json','linguaclip.json'):
        shutil.copyfile(backup/f,source/f)
    memory.SOURCE = source
    memory.BOOK = source/'linguaclip.json'
    memory.DB = target/'learning.sqlite'
    p = json.loads((source/'progress.json').read_text(encoding='utf-8-sig'))
    words = json.loads(memory.BOOK.read_text(encoding='utf-8-sig'))['words']
    result = memory.init(source)
    with closing(sqlite3.connect(memory.DB)) as c:
        row = c.execute('SELECT progress,words FROM vocab_progress').fetchone()
        restored = json.loads(row[0])
        restored['review_log'] = [json.loads(r[0]) for r in c.execute('SELECT event FROM vocab_log ORDER BY seq')]
        assert restored == p, '学习记录迁移存在差异'
        assert list(json.loads(row[1]).values()) == words, '词书迁移存在差异'
    print('Verified all progress fields, queues, events and personal words:',result)

    bank = json.loads((DATA/'bank.json').read_text(encoding='utf8'))
    bank.extend(json.loads((DATA/'phrases.json').read_text(encoding='utf8')))
    lookup = {e['w']:e for e in bank}
    profiles = book_meanings.load(DATA)
    now = max([time.time()]+[legacy.utc(e['fsrs_card']['last_review']).timestamp()
              for e in p['states'].values() if e.get('fsrs_card')])+1
    trials = 0
    for key,record in p['study_records'].items():
        if key==memory.PERSONAL:
            rows = linguaclip_book.ClipBook(source).entries
        else:
            spec = books.get(key)
            profile = profiles.get(book_meanings.profile_for(spec),{})
            rows = [book_meanings.apply(lookup[k],profile,profiles.get('general',{})) for k in spec['words']]
        order = p['orders'].get(key,{})
        if order.get('mode')=='shuffle':
            random.Random(order.get('seed')).shuffle(rows)
        elif order.get('mode')=='reverse':
            rows.reverse()
        for mode in ('fsrs','simple'):
            for feedback in ('known','fuzzy','unknown'):
                memory.DB = target/f'trial-{trials}.sqlite'
                memory.init(source)
                current = memory.dispatch(dict(op='status'))
                memory.dispatch(dict(op='settings',revision=current['revision'],book=key,
                                     mode='brush',memory_mode=mode))
                queue = original.StudyQueue(rows,copy.deepcopy(p['states']),copy.deepcopy(record),
                    known=set(p.get('prediction_state',{}).get('selected',[])),
                    excluded=school_knowledge.words(p.get('school_knowledge')),
                    memory_mode=mode,retry_gap=p.get('retry_gap',4))
                fixed = uuid.uuid4()
                with patch.object(original,'uuid4',return_value=fixed), \
                     patch.object(study_queue,'uuid4',return_value=fixed), patch.object(time,'time',return_value=now):
                    old = queue.next(now)
                    q = memory.dispatch(dict(op='next'))['card']
                    assert old and old['kind']=='review', '需要至少一张到期的旧卡片作为对照'
                    assert q['key']==old['w']['w'] and q['kind']==old['kind']
                    assert q['ipa']==entries.pronunciation(old['w'])
                    assert q['meaning']==entries.meaning(old['w'])
                    assert q['word']==entries.word_caption(old['w'])
                    with memory._db() as db:
                        assert db.p['study_records'][key]==queue.record
                    state = queue.answer(old,feedback,now,memory_mode=mode)
                    answer = memory.dispatch(dict(op='answer',token=q['token'],feedback=feedback))
                    with memory._db() as db:
                        assert db.p['study_records'][key]==queue.record
                        assert db.p['states']==queue.states
                        assert answer['result']['due']==state['due']
                    trials+=1
    print('Verified original and integrated question, grade, whole memory state, due and queue:',trials)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup',type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        verify(args.backup,Path(temp))
