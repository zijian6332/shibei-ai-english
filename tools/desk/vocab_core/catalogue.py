"""Read-only VocabApp catalogue. No Qt or current-working-directory assumptions."""
from functools import lru_cache
import json
from pathlib import Path
import threading

from . import DATA, PERSONAL, books, entries, level_meanings, book_meanings
from . import vocabulary_test as test
from .study_options import OptionPool, make_options


def read(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        return json.load(stream)


def personal_entries(words):
    return [dict(w=k, display_w=row['word'], s=row['meaning'], ipa=row.get('ipa') or '',
                 senses=row.get('senses') or [dict(meaning=row['meaning'], contexts=[
                     {k:row[k] for k in ('text','example','video','media_id','start','page','locator','occurrence') if k in row}
                 ])],
                 context='\n'.join(filter(None, (row.get('text') or row.get('example'), row.get('video')))))
            for k, row in words.items()]


def describe(book):
    return dict(id=book['id'], name=book.get('display') or book['name'],
                path=book['path'], count=len(book['words']), union=bool(book.get('is_union')))


def personal_meta(size):
    return dict(id=PERSONAL, name='拾贝生词本', path=['个人词书'], count=size, union=False)


class Catalogue:
    def __init__(self, root):
        data = books._load(root)
        if data.get('schema') != 2:
            raise ValueError('当前词书版本不兼容。')
        self.by_id, _, groups = books._build(data)
        for group in groups.values():
            for series in group['series']:
                key = 'series:' + group['id'] + ':' + series
                keys = list(dict.fromkeys(w for b in group['items'] if b['series'] == series
                                          for w in b['words']))
                self.by_id[key] = dict(group['union'], words=keys, id=key, display=series + '（全选）')
        self.bank = read(root / 'bank.json')
        self.phrases = read(root / 'phrases.json')
        self.lookup = {e['w']:e for e in self.bank + self.phrases}
        if any(key not in self.lookup for meta in self.by_id.values() for key in meta['words']):
            raise ValueError('词书与词典版本不一致，未修改学习进度。')
        self.levels = level_meanings.load(root / 'level_meanings.json')
        self.profiles = book_meanings.load(root)
        self.summaries = [describe(b) for b in self.by_id.values()]
        self._testing = None
        self._lock = threading.Lock()

    def assessment(self):
        with self._lock:
            if self._testing is None:
                self._testing = test.FrequencyBank(self.bank)
            return self._testing

    def meta(self, book):
        if book not in self.by_id:
            raise ValueError('当前词库中没有这本词书，请重新选择。')
        return self.by_id[book]

    @lru_cache(maxsize=8)
    def words(self, book):
        meta = self.meta(book)
        stage = level_meanings.stage_for_main(meta['main'])
        source = (self.lookup[key] for key in meta['words'])
        if stage:
            return [level_meanings.decorate(w, self.levels.get(stage, {})) for w in source]
        profile = self.profiles.get(book_meanings.profile_for(meta), {})
        return [book_meanings.apply(w, profile, self.profiles.get('general', {})) for w in source]

    @lru_cache(maxsize=4)
    def excluded(self, level):
        count = {'primary':1, 'middle':2, 'high':3}.get(level, 0)
        return frozenset(k for b in ('xx-dg', 'zk-dg', 'gk-dg')[:count] for k in self.meta(b)['words'])

    @lru_cache(maxsize=8)
    def pool(self, kind, book=None):
        if book:
            return OptionPool(self.words(book))
        if kind in ('primary', 'middleschool'):
            keys = dict.fromkeys(k for b in self.by_id.values()
                                 if level_meanings.stage_for_main(b['main']) == kind
                                 for k in b['words'])
            return OptionPool(level_meanings.decorate(self.lookup[k], self.levels.get(kind, {})) for k in keys)
        rows = {'phrase':self.phrases, 'word':self.bank, 'all':self.lookup.values()}[kind]
        general = self.profiles.get('general', {})
        return OptionPool(book_meanings.apply(w, {}, general) for w in rows)

    def options(self, book, word):
        stage = None if book == PERSONAL else level_meanings.stage_for_main(self.meta(book)['main'])
        if stage:
            try:
                return make_options(word, self.pool(stage, book))
            except ValueError:
                return make_options(word, self.pool(stage))
        try:
            return make_options(word, self.pool('phrase' if entries.is_phrase(word) else 'word'))
        except ValueError:
            return make_options(word, self.pool('all'))


_lock = threading.Lock()


@lru_cache(maxsize=1)
def _read(root):
    try:
        return Catalogue(root)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ValueError('无法载入内置词书，请检查 SHIBEI_VOCAB_DATA 词库路径和版本。') from exc


def load():
    with _lock:
        return _read(DATA)
