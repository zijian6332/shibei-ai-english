"""One-way, validated import. Only SQLite is ever written here."""
from contextlib import contextmanager, closing
import json
from pathlib import Path
import sqlite3

from . import PERSONAL, scheduler as sch, books


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def _source(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError) as exc:
        raise ValueError('无法读取旧记录 ' + path.name + '，未覆盖数据。') from exc
    raise ValueError('旧记录格式不正确，未覆盖数据。')


def _progress(source):
    path = source / 'progress.json'
    if not path.is_file() and path.with_suffix('.json.bak').exists():
        raise ValueError('旧记录缺少主文件，请先核对备份。')
    p = _source(path) if path.is_file() else {}
    schema = p.get('memory_schema')
    if (schema not in (None, 2, sch.SCHEMA)
            or schema != sch.SCHEMA and any(p.get(k) for k in ('states','study_records','review_log'))):
        raise ValueError('复习记录版本不兼容，未导入。')
    if p.get('scheduler_config', sch.MODEL.to_dict()) != sch.MODEL.to_dict():
        raise ValueError('复习参数不兼容，未导入。')
    for k in ('states', 'study_records', 'orders', 'cursors'):
        if not isinstance(p.setdefault(k, {}), dict):
            raise ValueError('旧版学习进度格式不正确，未导入。')
    try:
        for state in p['states'].values():
            sch.validate_state(state)
        for record in p['study_records'].values():
            if not isinstance(record, dict) or not isinstance(record.get('pending', {}), dict):
                raise ValueError()
        log = p.pop('review_log', [])
        if not isinstance(log, list) or not all(isinstance(e,dict) and e.get('review_id')
                                                and type(e.get('effective')) is bool for e in log):
            raise ValueError()
        if not isinstance(p.get('history', []), list):
            raise ValueError()
        if p.setdefault('memory_mode', 'fsrs') not in sch.MEMORY_MODES:
            raise ValueError()
        if p.setdefault('study_mode', 'brush') not in ('brush', 'choice'):
            raise ValueError()
        book = p.get('book') or PERSONAL
        if not isinstance(book, str):
            raise ValueError()
        p['book'] = books.LEGACY.get(book, book)
        if p['book'] != book:
            for name in ('orders', 'cursors', 'study_records'):
                if book in p[name]:
                    p[name].setdefault(p['book'], p[name][book])
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, OSError) as exc:
        raise ValueError('原学习记录未通过校验，未导入。') from exc
    p.update(memory_schema=sch.SCHEMA, scheduler_config=sch.MODEL.to_dict())
    return p, log


def _merge(words, path, combine):
    data = _source(path)
    if data.get('schema') != 1 or not isinstance(data.get('words'), list):
        raise ValueError('个人词书版本不兼容。')
    changed = False
    for w in data['words']:
        if not isinstance(w,dict) or any(not isinstance(w.get(k),str) or not w[k].strip() for k in ('word','meaning')):
            raise ValueError('个人词书格式错误，未覆盖原数据。')
        key = 'linguaclip:' + w['word'].strip().casefold()
        old = words.get(key)
        if old != w:
            row = combine(old, w) if old else w
            if row != old:
                words[key] = row
                changed = True
    return changed


class Store:
    def __init__(self, c, source, live, combine, force):
        self.c = c
        c.execute("""CREATE TABLE IF NOT EXISTS vocab_progress(
            id INTEGER PRIMARY KEY CHECK(id=1), schema INTEGER, revision INTEGER,
            progress TEXT, words TEXT, imported TEXT, stamp TEXT, issued TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS vocab_log(
            seq INTEGER PRIMARY KEY, event TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS vocab_replies(
            token TEXT PRIMARY KEY, request TEXT NOT NULL, answer TEXT NOT NULL)""")
        row = c.execute('SELECT * FROM vocab_progress WHERE id=1').fetchone()
        self.dirty = not row
        if row:
            if row['schema'] != 1:
                raise ValueError('拾贝单词数据库版本不兼容。')
            self.p, self.words, self.imported, self.issued = (
                json.loads(row[k]) for k in ('progress','words','imported','issued'))
            if self.p['memory_schema'] != sch.SCHEMA or self.p['scheduler_config'] != sch.MODEL.to_dict():
                raise ValueError('已保存的排期版本或参数不兼容，未修改记录。')
            self.revision, self.stamp = row['revision'], row['stamp']
        else:
            self.p, events = _progress(source)
            self.words, self.issued, self.revision, self.stamp = {}, None, 0, ''
            legacy = source / 'linguaclip.json'
            if legacy.is_file():
                _merge(self.words, legacy, combine)
            self.imported = dict(states=len(self.p['states']), reviews=len(events), words=len(self.words),
                                 books=len(self.p['study_records']), version=self.p.get('app_version'))
            c.executemany('INSERT INTO vocab_log VALUES(?,?)', ((i,dump(e)) for i,e in enumerate(events)))
        if live.is_file():
            stat = live.stat()
            stamp = f'{live}:{stat.st_size}:{stat.st_mtime_ns}'
            if force or stamp != self.stamp:
                if _merge(self.words, live, combine):
                    if self.p['book'] == PERSONAL:
                        self.issued = None
                    self.revision += 1
                self.stamp = stamp
                self.dirty = True

    def save(self):
        if not self.dirty:
            return
        self.c.execute('INSERT OR REPLACE INTO vocab_progress VALUES(1,1,?,?,?,?,?,?)',
                       (self.revision, dump(self.p), dump(self.words), dump(self.imported),
                        self.stamp, dump(self.issued)))

    @contextmanager
    def reviews(self):
        # Only the last effective answer can be revised. Give VocabApp this one
        # event instead of deserializing years of reviews on every button press.
        # Duplicate submissions are checked against vocab_replies before entry.
        row = self.c.execute("""SELECT seq,event FROM vocab_log
            WHERE json_extract(event,'$.effective')=1 ORDER BY seq DESC LIMIT 1""").fetchone()
        before = json.loads(row['event']) if row else None
        log = [before] if row else []
        n = len(log)
        self.p['review_log'] = log
        yield
        self.p.pop('review_log')
        if row and log[0] is not before:
            self.c.execute('UPDATE vocab_log SET event=? WHERE seq=?',(dump(log[0]),row['seq']))
        for event in log[n:]:
            if event.get('supersedes') is not None:
                # The original API uses zero-based event offsets, not row IDs.
                event['supersedes'] = row['seq']
            self.c.execute("""INSERT INTO vocab_log
                SELECT coalesce(max(seq)+1,0),? FROM vocab_log""",(dump(event),))

    def once(self, request, action):
        token = request.get('token')
        if not isinstance(token, str) or not 1 <= len(token) <= 100:
            raise ValueError('请重新取题。')
        row = self.c.execute('SELECT * FROM vocab_replies WHERE token=?',(token,)).fetchone()
        if row:
            if row['request'] != dump(request):
                raise ValueError('这道题已经提交过，请重新取题。')
            answer = json.loads(row['answer'])
            if request['op']=='quiz':
                current = (self.p.get('quiz_session') or {}).get('shibei_token')
                if current != answer.get('token'):
                    raise ValueError('测评进度已更新，请继续最新一题。')
            elif answer['revision'] != self.revision:
                raise ValueError('学习进度已更新，请重新取题。')
            return answer
        result = action()
        self.c.execute('INSERT INTO vocab_replies VALUES(?,?,?)',(token,dump(request),dump(result)))
        return result


@contextmanager
def transaction(path, source, live, combine, force=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path,timeout=15)) as c, c:
        c.row_factory = sqlite3.Row
        c.execute('BEGIN IMMEDIATE')
        store = Store(c, Path(source), Path(live), combine, force)
        yield store
        store.save()
