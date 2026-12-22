"""Install an already backed-up 1.5.1 profile, only into an empty destination."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile

import clip_sync
import memory
from vocab_core import store


def install(source):
    if not (source/'progress.json').is_file() or not (source/'linguaclip.json').is_file():
        raise ValueError('缺少复习记录或个人词书，请核对备份。')
    db,book=memory.DB,memory.BOOK
    db.parent.mkdir(parents=True,exist_ok=True)
    if db.exists() or book.exists():
        raise FileExistsError('已存在学习库或词书，为保护新进度，未写入。')
    original=json.loads((source/'progress.json').read_text('utf-8-sig'))
    personal=json.loads((source/'linguaclip.json').read_text('utf-8-sig'))['words']
    with tempfile.TemporaryDirectory(dir=db.parent) as folder:
        stage=Path(folder)/'staged.sqlite'
        with store.transaction(stage,source,source/'linguaclip.json',clip_sync.combine_word) as s:
            totals=s.imported
        with closing(sqlite3.connect(stage)) as c:
            if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                raise ValueError('学习库校验失败。')
            p,w=c.execute('SELECT progress,words FROM vocab_progress').fetchone()
            restored=json.loads(p)
            restored['review_log']=[json.loads(e[0]) for e in c.execute('SELECT event FROM vocab_log ORDER BY seq')]
            if restored!=original or list(json.loads(w).values())!=personal:
                raise ValueError('学习记录或词书逐项核对不一致，未切换。')
        temp=stage.with_name('book.json')
        shutil.copyfile(source/'linguaclip.json',temp)
        if temp.read_bytes()!=(source/'linguaclip.json').read_bytes():
            raise ValueError('备份已变化，请重新核对。')
        # On Windows rename fails if the destination has appeared meanwhile.
        book.parent.mkdir(parents=True,exist_ok=True)
        temp.rename(book)
        stage.rename(db)
        return totals


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('backup',type=Path)
    print(install(parser.parse_args().backup.resolve()))
