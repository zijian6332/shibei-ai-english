"""Self-contained tests using an artificial Zotero profile and attachment store."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import paper_zotero as z


class ZoteroTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        profile = root / 'Zotero/Zotero/Profiles/default'
        profile.mkdir(parents=True)
        (profile.parents[1] / 'profiles.ini').write_text(
            '[Profile0]\nPath=Profiles/unrelated\n[Profile1]\nDefault=1\nPath=Profiles/default\n',
            encoding='utf8')
        env = patch.dict(os.environ, APPDATA=str(root))
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(z._snapshot.cache_clear)
        data, self.linked = root / '数据', root / 'links'
        self.linked.mkdir()
        self.db = data / 'zotero.sqlite'
        self.file = data / 'storage/KEY1/测试.pdf'
        self.file.parent.mkdir(parents=True)
        self.file.touch()
        (self.linked / 'sub').mkdir()
        (self.linked / 'sub/other.PDF').touch()
        (root / 'private.pdf').touch()
        prefs = dict(dataDir=str(data), useDataDir=True, baseAttachmentPath=str(self.linked))
        (profile / 'prefs.js').write_text(''.join(
            f'user_pref("extensions.zotero.{name}", {json.dumps(value)});\n'
            for name, value in prefs.items()), encoding='utf8')
        # Keep this connection open with uncheckpointed WAL contents.
        self.con = sqlite3.connect(self.db)
        self.addCleanup(self.con.close)
        self.con.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA locking_mode=EXCLUSIVE;
            CREATE TABLE itemAttachments(itemID,parentItemID,linkMode,path);
            CREATE TABLE items(itemID,key,libraryID,dateAdded);
            CREATE TABLE fields(fieldID,fieldName);
            CREATE TABLE itemData(itemID,fieldID,valueID);
            CREATE TABLE itemDataValues(valueID,value);
            CREATE TABLE deletedItems(itemID);
            INSERT INTO fields VALUES (1,'title'),(2,'date');
            INSERT INTO itemData VALUES (100,1,1),(100,2,2);
            INSERT INTO itemDataValues VALUES (1,'Sample Paper'),(2,'2025-01-01');
            INSERT INTO deletedItems VALUES (5),(101);
        """)
        self.con.executemany("INSERT INTO items VALUES (?,?,1,'today')",
                             [(i, 'KEY' + str(i)) for i in range(1,9)])
        self.con.executemany('INSERT INTO itemAttachments VALUES (?,?,?,?)', [
            (1, 100, 0, 'storage:测试.pdf'), (2, None, 2, 'attachments:sub/other.PDF'),
            (3, None, 2, str(root / 'private.pdf')), (4, None, 1, 'storage:unsynced.pdf'),
            (5, None, 0, 'storage:deleted.pdf'), (6, 101, 0, 'storage:parent-deleted.pdf'),
            (7, None, 2, 'attachments:../private.pdf'), (8, None, 2, 'attachments:note.md')])
        self.con.commit()

    def test_search_and_resolution(self):
        before = z._stamp(self.db)
        self.assertEqual(len(z.search()), 5)
        self.assertEqual(len(z.search(limit=1)), 1)
        self.assertEqual(z.search('2025 saMPle'), [dict(
            key='1:KEY1', filename='测试.pdf', title='Sample Paper', year='2025', available=True)])
        self.assertEqual(z.resolve('1:KEY1'), self.file)
        self.assertEqual(z.resolve('1:KEY2'), self.linked / 'sub/other.PDF')
        self.assertEqual(z.resolve('1:KEY3'), self.linked.parent / 'private.pdf')
        self.assertFalse(z.search('unsynced')[0]['available'])
        for key in ['1:KEY4', '1:KEY5', '1:KEY6', '1:KEY7', '1:KEY8', '2:KEY1', str(self.file)]:
            with self.assertRaises(ValueError):
                z.resolve(key)
        self.assertEqual(before, z._stamp(self.db))

    def test_cache_invalidates(self):
        self.assertTrue(z.search('sample')[0]['available'])
        self.file.unlink()
        self.assertFalse(z.search('sample')[0]['available'])
        self.con.execute('INSERT INTO deletedItems VALUES (1)')
        self.con.commit()
        self.assertFalse(z.search('sample'))


if __name__ == '__main__':
    unittest.main()
