"""Grammar cards must not consume words, duplicate schedules or charge on collection."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import json
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import grammar_review as gr
import memory

TEXT="The tools we built can read files."
LESSON=dict(units=[
    dict(t="The tools",role="主语",anchor="tools",main=True,tip="谁在读文件？",to=None),
    dict(t="we built",role="定语从句",main=False,tip="限定是哪一批工具。",to=0),
    dict(t="can read",role="谓语",main=True,tip="能读",to=None),
    dict(t="files.",role="宾语",main=True,tip="读什么？",to=None)],
    rows=[[0,1,2,3]],meaning="我们开发的工具可以读取文件。")


class Grammar(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        for key,path in dict(DB=root/'learning.sqlite',SOURCE=root,BOOK=root/'words.json').items():
            patcher=patch.object(memory,key,path)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher=patch.object(gr.study,'_grammar_lesson',return_value={'result':LESSON,'cached':True})
        self.cached=patcher.start()
        self.addCleanup(patcher.stop)
        memory.init()
        self.item=dict(title='Reading')
        self.key=self.save()['key']

    def save(self,**kwargs):
        return gr.dispatch(dict(op='save',id='news',text=TEXT,**kwargs),self.item)

    def call(self,op,**kwargs):
        return gr.dispatch(dict(op=op,**kwargs))

    def test_separate_collection(self):
        self.assertTrue(self.save()['existing'])
        self.assertTrue(self.cached.call_args.args[1])
        self.assertNotEqual(self.key,self.save(page=3)['key'])
        self.assertEqual(self.call('status')['due'],2)
        task=self.call('next')['card']['task']
        self.assertEqual((task['focus'],task['answer']),(1,0))
        self.assertIn('tools',task['why'])

    def test_concurrent_answer_once(self):
        token=self.call('next')['card']['token']
        with ThreadPoolExecutor(4) as pool:
            results=list(pool.map(lambda _:self.call('answer',token=token,rating='Hard'),range(4)))
        self.assertEqual(len({r['due'] for r in results}),1)
        self.assertEqual(self.call('status')['due'],0)
        self.assertEqual(self.call('next')['card'],None)
        with closing(sqlite3.connect(memory.DB)) as c:
            self.assertEqual(c.execute('select count(*) from sentence_reviews').fetchone()[0],1)
            self.assertEqual(c.execute('select count(*) from vocab_log').fetchone()[0],0)
        self.save()
        self.assertEqual(self.call('status')['due'],0)
        self.call('correct',token=token,rating='Again')
        self.call('undo',token=token)
        self.assertNotEqual(self.call('next')['card']['token'],token)
        with self.assertRaises(ValueError):
            self.call('answer',token=token,rating='Good')

    def test_source_and_no_lesson(self):
        self.cached.return_value={'result':None}
        key=self.save(start=3.4,locator={'unit':'sentence','index':2})['key']
        card=self.call('next',key=key)['card']
        self.assertEqual(card['src']['start'],3.4)
        self.assertIsNone(card['task'])
        self.cached.return_value={'result':LESSON}
        ready=self.call('prepare',key=key)
        self.assertEqual(ready['task']['answer'],0)
        self.assertNotEqual(card['token'],ready['token'])
        self.assertEqual(self.call('status')['due'],2)

    def test_find_predicate_when_no_link(self):
        task=gr.exercise({'units':[LESSON['units'][i] for i in [0,2,3]]},None)
        self.assertEqual(task['answer'],1)
        self.assertIn('谓语',task['question'])

    def test_pattern_no_grade(self):
        with patch.object(gr.study,'ask',return_value={'result':"The books they wrote explain trees."}):
            self.assertIn('task',self.call('pattern',key=self.key))
        self.assertEqual(self.call('status')['due'],1)

    def test_personal_window_uses_fsrs_even_with_imported_simple_setting(self):
        before=memory.dispatch({'op':'status'})
        memory.dispatch(dict(op='settings',revision=before['revision'],memory_mode='simple'))
        self.call('answer',scope='personal',token=self.call('next')['card']['token'],rating='Good')
        with closing(sqlite3.connect(memory.DB)) as c:
            state=json.loads(c.execute('select state from sentence_cards').fetchone()[0])
        self.assertEqual(state['memory_mode'],'fsrs')
        self.assertEqual(memory.dispatch({'op':'status'})['memory_mode'],'simple')

    def test_schedule_changes_are_prospective(self):
        before=memory.dispatch({'op':'status'})
        memory.dispatch(dict(op='settings',revision=before['revision'],memory_mode='simple'))
        record=self.call('answer',token=self.call('next')['card']['token'],rating='Again')
        with closing(sqlite3.connect(memory.DB)) as c:
            state=json.loads(c.execute('select state from sentence_cards').fetchone()[0])
        self.assertEqual(state['memory_mode'],'simple')
        self.assertEqual(record['due'],state['due'])


if __name__=='__main__':
    unittest.main()
