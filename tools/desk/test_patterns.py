"""Exercise the local writing shelf with disposable data only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import patterns


def call(op, item=None, **fields):
    return patterns.dispatch(dict(op=op, **fields), item)


def matches(q):
    return call('recommend', q=q)['rows']


class Patterns(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.db = Path(root) / 'learning.sqlite'
        self.enterContext(patch.object(patterns.memory, 'DB', self.db))
        self.enterContext(patch('requests.sessions.Session.request', side_effect=AssertionError('must stay offline')))

    def test_only_opted_in_text_is_eligible(self):
        # None of these sources may be considered for writing suggestions.
        text = 'We introduce a dataset for translation.'
        with closing(sqlite3.connect(self.db)) as c, c:
            for table in ('sentence_cards', 'vocab_progress', 'papers', 'study_cache'):
                c.execute(f'CREATE TABLE {table}(text)')
                c.execute(f'INSERT INTO {table} VALUES(?)', (text,))
        self.assertTrue(call('preview', text=text)['intent'])
        self.assertFalse(call('status', text=text)['saved'])
        self.assertEqual(matches('介绍数据集'), [])
        self.assertEqual(call('browse')['total'], 0)
        other = call('save', text='We present a novel model.', source='Translation dataset',
                     pattern='We present [数据集].')['row']
        self.assertEqual(matches('介绍数据集'), [])
        self.assertEqual(matches('translation'), [])
        entry = call('save', text=text)['row']
        self.assertEqual(matches('介绍数据集'), [entry])
        self.assertEqual(matches('DATASET'), [entry])
        status = call('remove', key=entry['key'])
        self.assertFalse(status['saved'])
        self.assertEqual(matches('介绍数据集'), [])
        self.assertEqual(matches('dataset'), [])
        self.assertEqual(call('browse')['rows'], [other])
        with self.assertRaises(ValueError):
            call('update', key=entry['key'], pattern='Restore unselected item')
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute('SELECT text FROM sentence_cards').fetchall(), [(text,)])

    def test_source_identity_and_saved_edits(self):
        doc = dict(id='pdf-123', title='A paper', pages=15)
        source = dict(id=doc['id'], page=3, text='We propose a system to index books.')
        saved = call('save', doc, **source, locator={'unit':'paper','from':1,'to':4})
        self.assertFalse(saved['existing'])
        self.assertEqual(saved['row']['src']['title'], 'A paper')
        self.assertEqual(saved['row']['src']['page'], 3)
        self.assertEqual(saved['row']['pattern'], 'We propose [方法] to [目的].')
        revised = call('update', key=saved['key'], intent='撰写索引', pattern='We propose [系统] to index books.',
                       source='Do not change the original source')['row']
        self.assertEqual(revised['src'], saved['row']['src'])
        self.assertEqual(revised['text'], source['text'])
        source['text'] = source['text'].replace('a system', 'a\n  system')
        self.assertEqual(call('status', **source)['row'], revised)
        repeated = call('save', doc, **source, locator={'unit':'excerpt'})
        self.assertTrue(repeated['existing'])
        self.assertEqual(repeated['row'], revised)
        self.assertEqual(matches('索引'), [revised])
        self.assertEqual(matches('index books'), [revised])
        source['page'] = 4
        self.assertFalse(call('status', **source)['saved'])
        self.assertEqual(call('save', doc, **source)['total'], 2)

    def test_manual_pattern_and_independent_edits(self):
        pattern = 'We compare [方法 A] with [方法 B].'
        self.assertEqual(call('preview', text='We compare pipelines with classifiers.')['pattern'], pattern)
        saved = call('save', pattern=pattern, source='实验手记')
        first = saved['row']
        self.assertEqual(first['text'], pattern)
        self.assertEqual(first['pattern'], pattern)
        self.assertEqual(matches('对比两种方法的效果'), [first])
        revised = call('update', key=first['key'], intent='补充消融实验', source='我的笔记')['row']
        self.assertEqual(matches('消融'), [revised])
        self.assertEqual(revised['src']['title'], '我的笔记')
        self.assertEqual(call('status', key=first['key'])['row'], revised)
        self.assertTrue(call('save', text=pattern)['existing'])
        self.assertFalse(call('remove', key=first['key'])['saved'])
        self.assertEqual(call('remove', key=first['key'])['total'], 0)
        self.assertEqual(matches('消融'), [])

    def test_preview_and_unrelated_intents(self):
        rows = [
            ('We demonstrate that our model can improve both verification and generation.',
             'We demonstrate that [方法] can improve both [任务 A] and [任务 B].', '我们的方法在两个方面都有提升'),
            ('While A covers all cases, current methods primarily focus on quality.',
             'While [现状], [现有方法] primarily focus on [关注点].', '指出现有方法的不足'),
            ('To this end, we collect two datasets: applications with scores and tags, and examples.',
             'To this end, we collect two datasets: [数据集 A] and [数据集 B].', '介绍数据集'),
            ('Relative to A, we find that B improves C in terms of recall and precision.',
             'Relative to [基线方法], we find that [方法] improves [评估任务] in terms of [指标 A] and [指标 B].',
             '对比实验结果'),
            ('This issue can cause models to fail.', 'This [问题] can cause [对象] to [后果].', '说明问题的影响'),
        ]
        for sentence, pattern, _ in rows:
            self.assertEqual(call('preview', text=sentence)['pattern'], pattern)
            call('save', text=sentence)
        for original, pattern, intent in rows:
            with self.subTest(intent=intent):
                self.assertEqual([r['text'] for r in matches(intent)], [original])
        self.assertEqual(call('preview', text='The moon is full.')['pattern'], '')
        self.assertEqual(call('preview', text='We propose a classifier for motion detection [3].')['pattern'],
                         'We propose [方法] for [目的].')
        for query in ('', '   ', 'prospective randomized oncology trials', '天文观测', 'future work', 'the'):
            self.assertEqual(matches(query), [])

    def test_video_time_and_duplicates(self):
        video = dict(id='video', title='Context')
        source = dict(id='video', start=2.5, text='In future work, we will study this effect.')
        with ThreadPoolExecutor(max_workers=5) as pool:
            replies = list(pool.map(lambda _: call('save', video, **source), range(7)))
        self.assertEqual(sum(not r['existing'] for r in replies), 1)
        self.assertEqual(len({r['key'] for r in replies}), 1)
        self.assertEqual(matches('展望未来工作')[0]['src']['start'], 2.5)
        source['start'] = 7.5
        self.assertFalse(call('status', **source)['saved'])

    def test_paging_and_limit(self):
        for i in range(6):
            call('save', text=f'We propose algorithm {i} to label images.', source=f'Paper {i}')
        self.assertEqual(len(matches('介绍方法')), 3)
        self.assertEqual(len(matches('label images')), 3)
        self.assertEqual(matches('data'), [])
        page = call('browse', offset=3, limit=2)
        self.assertEqual(page['total'], 6)
        self.assertEqual(page['rows'], call('browse')['rows'][3:5])
        filtered = call('browse', q='Paper 2')
        self.assertEqual(filtered['matched'], 1)
        self.assertIn('algorithm 2', filtered['rows'][0]['text'])

    def test_invalid_input(self):
        for invalid in (dict(text='   '), dict(text='x'*2601), dict(text='a', pattern='y'*1301),
                        dict(text='a', intent='x'*71), dict(text=['a']), dict(text='x', id='no source')):
            with self.subTest(invalid=list(invalid)), self.assertRaises(ValueError):
                call('save', **invalid)
        with self.assertRaises(ValueError):
            call('save', dict(id='a',title='x'), id='a', text='x', start=-1)
        with self.assertRaises(ValueError):
            call('save', dict(id='a', title='x', pages=5), id='a', text='x', page=6)
        with self.assertRaises(ValueError):
            call('status', id='a', text='x', start=[1])
        with self.assertRaises(ValueError):
            call('browse', limit=-1)
        self.assertEqual(call('status')['total'], 0)


if __name__ == '__main__':
    unittest.main()
