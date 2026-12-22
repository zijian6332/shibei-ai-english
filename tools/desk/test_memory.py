"""Isolated vocabulary tests. Use only generated profiles and the read-only base lexicon."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import copy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import memory as m
from vocab_core import scheduler as sch, store


def request(op='status',**kw):
    return m.dispatch(dict(op=op,**kw))


def save(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8')


class Memory(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        source = root/'source'
        source.mkdir()
        self.enterContext(patch.multiple(m, DB=root/'learning.sqlite', SOURCE=source, BOOK=root/'personal.json'))
        self.legacy = source/'progress.json'
        self.book = source/'linguaclip.json'
        self.words = [dict(word='Bridge',meaning='桥',text='Cross the bridge.',media_id='film',start=7),
                      dict(word='model',meaning='模型'),dict(word='attention',meaning='注意力')]
        save(self.book,dict(schema=1,words=self.words))
        self.progress = dict(memory_schema=sch.SCHEMA, memory_mode='fsrs', study_mode='brush',
                             scheduler_config=sch.MODEL.to_dict(),app_version='1.5.1',book=m.PERSONAL,
                             study_records={},orders={},states={},cursors={},review_log=[])
        save(self.legacy,self.progress)

    def stored(self):
        with closing(sqlite3.connect(m.DB)) as c:
            p = json.loads(c.execute('SELECT progress FROM vocab_progress').fetchone()[0])
            p['review_log'] = [json.loads(e[0]) for e in c.execute('SELECT event FROM vocab_log ORDER BY seq')]
            return p

    def test_lossless_one_time_import(self):
        state,_ = sch.apply_rating(sch.new_state(),sch.Rating.Good,time.time()-86400,memory_mode='fsrs')
        key = 'linguaclip:model'
        self.progress['states'][key] = state
        self.progress['review_log'].append(dict(review_id='past',effective=True,state_after=state))
        self.progress['study_records'][m.PERSONAL] = dict(cursor=2,new_count=7,pending={},custom='stored')
        self.progress['unknown_metadata'] = [1,2,3]
        save(self.legacy,self.progress)
        old = self.legacy.read_bytes(),self.book.read_bytes()
        with closing(sqlite3.connect(m.DB)) as c:
            c.execute('CREATE TABLE unrelated(id INTEGER)')
        self.assertEqual(m.init(m.SOURCE)['states'],1)
        self.assertEqual(self.stored(),self.progress)
        rows = copy.deepcopy(self.words)
        self.assertEqual(m.personal(rows)['due'],1)
        self.assertEqual(rows[1]['due'],state['due'])
        self.assertEqual(request('next')['card']['word'],'model')
        self.assertEqual(old,(self.legacy.read_bytes(),self.book.read_bytes()))
        save(self.legacy,dict(memory_schema=-1))
        self.assertEqual(m.init()['states'],1)
        self.assertEqual(self.stored()['states'][key],state)
        with closing(sqlite3.connect(m.DB)) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM unrelated').fetchone()[0],0)

    def test_incompatible_import_cannot_overwrite_or_create_partial_profile(self):
        bad = [dict(scheduler_config={}),dict(memory_schema=42),dict(study_mode='wrong'),
               dict(memory_mode='other'),dict(states={'word':{'due':2,'st':'fsrs_active'}}),
               dict(review_log=[{'word':'bad'}])]
        for change in bad:
            with self.subTest(change=change):
                save(self.legacy,dict(self.progress,**change))
                with self.assertRaises(ValueError):
                    m.init()
        self.legacy.write_text('invalid json',encoding='utf8')
        with self.assertRaises(ValueError):
            m.init()
        save(self.legacy,self.progress)
        self.assertEqual(m.init()['words'],3)

    def test_later_sync_keeps_previous_senses_and_schedule(self):
        card = request('next')['card']
        self.assertEqual(card['senses'][0]['contexts'][0]['start'],7)
        result = request('answer',token=card['token'],feedback='known')['result']
        before = self.stored()
        save(m.BOOK,dict(schema=1,words=[dict(word='BRIDGE',meaning='连接',text='Bridge the gap.'),
                                         dict(word='result',meaning='结果')]))
        self.assertEqual(request('sync')['total'],4)
        row = request('browse',q='bridge')['rows'][0]
        self.assertEqual(row['due'],result['due'])
        self.assertEqual([x['meaning'] for x in row['senses']],['桥','连接'])
        self.assertEqual(self.stored(),before)
        revision = request()['revision']
        self.assertEqual(request('sync')['revision'],revision)

    def test_changed_card_cannot_submit_previous_gloss(self):
        card = request('next')['card']
        save(m.BOOK,dict(schema=1,words=[dict(word='bridge',meaning='连接')]))
        with self.assertRaises(ValueError):
            request('answer',token=card['token'],feedback='known')
        again = request('next')['card']
        self.assertNotEqual(card['token'],again['token'])
        self.assertIn('连接',again['meaning'])
        self.assertEqual(self.stored()['states'],{})

    def test_same_question_concurrent_answers(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            cards = list(pool.map(lambda _:request('next')['card'],range(4)))
            self.assertTrue(all(c==cards[0] for c in cards))
            token = cards[0]['token']
            outputs = list(pool.map(lambda _:request('answer',token=token,feedback='known'),range(4)))
        self.assertTrue(all(x==outputs[0] for x in outputs))
        self.assertEqual(len(self.stored()['review_log']),1)
        self.assertEqual(self.stored()['states'][cards[0]['key']]['seen'],1)
        with self.assertRaises(ValueError):
            request('answer',token=token,feedback='unknown')
        with self.assertRaises(ValueError):
            request('settings',mode='choice',revision=0)

    def test_correct_undo_and_stale_tokens(self):
        card = request('next')['card']
        a = request('answer',token=card['token'],feedback='fuzzy')
        self.assertEqual(self.stored()['review_log'][-1]['scheduler_rating'],'Hard')
        fix = request('correct',review_id=a['result']['review_id'],revision=a['revision'])
        self.assertFalse(fix['result']['can_correct'])
        state = self.stored()
        self.assertEqual([e['effective'] for e in state['review_log']],[False,True])
        self.assertEqual(state['states'][card['key']]['seen'],1)
        self.assertEqual(state['states'][card['key']]['lapse'],1)
        undo = request('undo',review_id=fix['result']['review_id'],revision=fix['revision'])
        self.assertEqual(undo['card']['key'],card['key'])
        self.assertNotEqual(undo['card']['token'],card['token'])
        self.assertEqual(self.stored()['states'],{})
        self.assertFalse(any(e['effective'] for e in self.stored()['review_log']))
        with self.assertRaises(ValueError):
            request('answer',token=card['token'],feedback='fuzzy')

    def test_transaction_rolls_back_if_storage_fails(self):
        card = request('next')['card']
        before = self.stored()
        with patch.object(store.Store,'save',side_effect=OSError('write failed')):
            with self.assertRaises(OSError):
                request('answer',token=card['token'],feedback='known')
        self.assertEqual(before,self.stored())
        self.assertEqual(request('next')['card'],card)
        request('answer',token=card['token'],feedback='known')
        self.assertEqual(len(self.stored()['review_log']),1)

    def test_correct_after_multiple_reviews_preserves_global_history_offsets(self):
        q1 = request('next')['card']
        first = request('answer',token=q1['token'],feedback='known')
        q2 = request('next')['card']
        second = request('answer',token=q2['token'],feedback='known')
        with self.assertRaises(ValueError):
            request('correct',review_id=first['result']['review_id'],revision=second['revision'])
        revised = request('correct',review_id=second['result']['review_id'],revision=second['revision'])
        old = self.stored()['review_log']
        self.assertEqual([r['effective'] for r in old],[True,False,True])
        self.assertEqual(old[-1]['supersedes'],1)
        back = request('undo',review_id=revised['result']['review_id'],revision=revised['revision'])
        request('answer',token=back['card']['token'],feedback='known')
        self.assertEqual([r['effective'] for r in self.stored()['review_log']],[True,False,False,True])

    def test_memory_mode_keeps_original_deadlines(self):
        q = request('next')
        s = request('settings',revision=q['revision'], memory_mode='simple')
        with self.assertRaises(ValueError):
            request('answer',token=q['card']['token'],feedback='known')
        t = time.time()
        card = request('next')['card']
        with patch.object(time,'time',return_value=t):
            a = request('answer',token=card['token'],feedback='unknown')
        due = a['result']['due']
        self.assertAlmostEqual(due,t+60,places=4)  # 原版答“不认识”是 1 分钟后重学。
        old = self.stored()['states']
        request('settings',revision=a['revision'],memory_mode='fsrs')
        self.assertEqual(self.stored()['states'],old)
        with patch.object(time,'time',return_value=due+1):
            q = request('next')['card']
            self.assertEqual(q['kind'],'review')
            self.assertEqual(q['word'],card['word'])
            request('answer',token=q['token'],feedback='known')
        self.assertEqual(self.stored()['states'][card['key']]['memory_mode'],'fsrs')

    def test_choice_grading_and_unanswered_resumption(self):
        request('settings',revision=request()['revision'],mode='choice')
        card = request('next')['card']
        self.assertEqual(len(set(card['options'])),4)
        self.assertNotIn('meaning',card)
        self.assertNotIn('senses',card)
        self.assertNotIn('correct',card)
        self.assertEqual(request('next')['card'],card)
        token = card['token']
        with self.assertRaises(ValueError):
            request('answer',token=token,feedback='known')
        for bad in (True, -1, 4):
            with self.assertRaises(ValueError):
                request('answer',token=token,choice=bad)
        a = request('answer',token=token,choice=card['options'].index('桥'))['result']
        self.assertEqual(a['feedback'],'known')
        self.assertEqual(a['senses'][0]['contexts'][0]['media_id'],'film')
        b = request('answer',token=request('next')['card']['token'],choice=None)
        self.assertEqual(b['result']['feedback'],'unknown')
        self.assertEqual(self.stored()['review_log'][-1]['response_source'],'explicit_unknown')

    def test_full_catalogue_and_switching_preserve_per_book_queues(self):
        personal = request('next')
        catalogue = request('books')['books']
        self.assertGreater(len(catalogue),200)
        self.assertTrue(any(b['id'].startswith('series:') for b in catalogue))
        large = max(catalogue,key=lambda b:b['count'])
        loaded = request('settings',revision=personal['revision'],book=large['id'])
        self.assertEqual(loaded['book']['count'],large['count'])
        rows = request('browse',limit=10,offset=3)
        self.assertEqual(rows['total'],large['count'])
        self.assertEqual(len(rows['rows']),10)
        self.assertGreater(request('browse',q=rows['rows'][0]['word'])['total'],0)
        pending = request('next')['card']
        request('settings',revision=loaded['revision'],book=m.PERSONAL)
        current = request('next')
        self.assertEqual(personal['card']['word'],current['card']['word'])
        request('settings',revision=current['revision'],book=large['id'])
        self.assertEqual(request('next')['card']['word'],pending['word'])
        self.assertEqual(self.stored()['states'],{})

    def test_adaptive_assessment_resume_and_idempotence(self):
        m.init()
        old = self.stored()
        q = request('quiz')
        self.assertEqual(q,request('quiz'))
        self.assertTrue(request('quiz_history')['active'])
        self.assertNotIn('correct',q)
        self.assertEqual(len(set(q['options'])),4)
        for i in range(q['max']):
            token = q['token']
            n = [2,None,0,1][i%4]
            q = request('quiz',token=token,choice=n)
            if i==0 or q['done']:
                self.assertEqual(q,request('quiz',token=token,choice=n))
            if q['done']:
                break
        self.assertTrue(q['done'])
        self.assertGreaterEqual(q['answered'],40)
        self.assertLessEqual(q['low'],q['estimate'])
        self.assertLessEqual(q['estimate'],q['high'])
        self.assertEqual(request('quiz_history')['history'],[q])
        after = self.stored()
        for k in ('states','study_records','review_log'):
            self.assertEqual(after[k],old[k])


if __name__=='__main__':
    unittest.main()
