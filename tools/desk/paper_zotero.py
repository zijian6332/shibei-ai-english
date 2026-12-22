"""Read local Zotero PDF metadata. Never connect SQLite to the live profile."""
from configparser import ConfigParser, Error as ConfigError
from contextlib import closing
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory


def _locations():
    default = Path.home() / 'Zotero'
    config = Path(os.environ.get('APPDATA', Path.home() / 'AppData/Roaming')) / 'Zotero/Zotero'
    ini = ConfigParser(interpolation=None)
    ini.read(config / 'profiles.ini', encoding='utf-8-sig')
    profiles = [ini[s] for s in ini.sections() if s.startswith('Profile') and 'Path' in ini[s]]
    if not profiles:
        return default, None
    profile = next((p for p in profiles if p.get('Default') == '1'), profiles[0])
    folder = Path(profile['Path'])
    if profile.get('IsRelative', '1') == '1':
        folder = config / folder
    prefs = {}
    file = folder / 'prefs.js'
    if file.is_file():
        for line in file.read_text(encoding='utf-8-sig').splitlines():
            m = re.fullmatch(r'user_pref\("extensions\.zotero\.(useDataDir|dataDir|baseAttachmentPath)",\s*(.*)\);', line.strip())
            if m:
                prefs[m[1]] = json.loads(m[2])
    data = prefs.get('dataDir') if prefs.get('useDataDir', True) else None
    base = prefs.get('baseAttachmentPath')
    return Path(data) if data else default, Path(base) if base else None


_QUERY = """
SELECT i.libraryID, i.key, a.path, title.value, published.value
FROM itemAttachments a JOIN items i ON i.itemID=a.itemID
LEFT JOIN itemData t ON t.itemID=COALESCE(a.parentItemID,a.itemID)
    AND t.fieldID=(SELECT fieldID FROM fields WHERE fieldName='title')
LEFT JOIN itemDataValues title ON title.valueID=t.valueID
LEFT JOIN itemData d ON d.itemID=COALESCE(a.parentItemID,a.itemID)
    AND d.fieldID=(SELECT fieldID FROM fields WHERE fieldName='date')
LEFT JOIN itemDataValues published ON published.valueID=d.valueID
WHERE a.linkMode IN (0,1,2) AND a.path LIKE '%.pdf'
  AND NOT EXISTS (SELECT 1 FROM deletedItems z WHERE z.itemID IN (a.itemID,a.parentItemID))
ORDER BY i.dateAdded DESC, i.itemID DESC
"""


def _stamp(db):
    # Include committed changes that have not been checkpointed into the main file.
    def stamp(file):
        try:
            stat = file.stat()
            return stat.st_size, stat.st_mtime_ns, stat.st_ino
        except FileNotFoundError:
            return None
    return tuple(stamp(Path(str(db) + suffix)) for suffix in ('', '-wal', '-journal'))


@lru_cache(maxsize=1)
def _snapshot(db, stamp):
    if stamp[2] and stamp[2][0]:
        raise ValueError('Zotero 正在保存数据，请稍后再试。')
    # A running Zotero may hold an exclusive lock. Copy only the DB and WAL,
    # never its shared memory; SQLite rebuilds the index in our temporary dir.
    with TemporaryDirectory(prefix='shiting-zotero-') as tmp:
        copy = Path(tmp) / db.name
        shutil.copyfile(db, copy)
        if stamp[1] and stamp[1][0]:
            shutil.copyfile(str(db) + '-wal', str(copy) + '-wal')
        if _stamp(db) != stamp:
            raise ValueError('Zotero 正在更新，请稍后重试。')
        with closing(sqlite3.connect(copy.as_uri() + '?mode=ro', uri=True)) as conn:
            conn.execute('PRAGMA query_only=ON')
            conn.execute('PRAGMA trusted_schema=OFF')
            return conn.execute(_QUERY).fetchall()


def _entries():
    try:
        root, base = _locations()
        db = root / 'zotero.sqlite'
        if not db.is_file():
            raise ValueError('未找到本机 Zotero 数据库。可以直接选择本地 PDF。')
        rows = _snapshot(db, _stamp(db))
    except (OSError, sqlite3.Error, ConfigError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError('暂时无法读取 Zotero。请稍后重试，或直接选择本地 PDF。') from exc
    for library, key, raw, title, date in rows:
        if not re.fullmatch('[A-Za-z0-9]+', key):
            continue
        name = Path(raw.removeprefix('storage:').removeprefix('attachments:')).name
        year = re.search(r'\b[12]\d{3}\b', str(date or ''))
        yield dict(key=f'{library}:{key}', title=str(title or Path(name).stem),
                   filename=name, year=year[0] if year else ''), root, base, key, raw


def _file(root, base, key, raw):
    try:
        if raw.startswith(('storage:', 'attachments:')):
            kind, relative = raw.split(':', 1)
            folder = root / 'storage' / key if kind == 'storage' else base
            if not folder or Path(relative).anchor or '..' in Path(relative).parts:
                return None
            file = folder / relative
        else:
            folder, file = None, Path(raw)
        if not file.is_absolute() or str(file).startswith(('\\\\', '//')):
            return None
        file = file.resolve()
        if folder and not file.is_relative_to(folder.resolve()):
            return None
        if file.suffix.lower() == '.pdf' and file.is_file():
            return file
    except (RuntimeError, OSError, ValueError):
        pass
    return None


def search(query='', limit=60):
    """Most recently added attachments first. Never expose full paths to JS."""
    tokens = str(query or '').casefold().split()
    result = []
    for meta, *args in _entries():
        if len(result) >= limit:
            break
        if all(t in ' '.join(meta.values()).casefold() for t in tokens):
            result.append(dict(meta, available=_file(*args) is not None))
    return result


def resolve(key):
    return attachment(key)[0]


def attachment(key):
    """Resolve the opaque result id again, including current file availability."""
    for meta, *args in _entries():
        if meta['key'] == key:
            path = _file(*args)
            if not path:
                raise ValueError('这个 PDF 在本机不可用。请先在 Zotero 下载或重新关联附件。')
            return path,meta
    raise ValueError('没找到这份 Zotero 附件，请重新搜索。')
