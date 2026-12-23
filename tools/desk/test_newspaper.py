"""Publication invariants on an isolated SQLite database. No API or internet."""
import concurrent.futures
import datetime as dt
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import library as lib
import news_editor
import newspaper as press
import server


class Newspaper(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(lib,'DB',Path(temp.name)/'news.db'))
        self.enterContext(patch.object(lib,'FRONT',Path(temp.name)/'front'))
        self.today=dt.date.today()
        with lib.db() as c:
            c.executescript("""
            CREATE TABLE feeds(id INTEGER PRIMARY KEY,source TEXT,kind TEXT);
            INSERT INTO feeds VALUES(1,'Daily','资讯');
            CREATE TABLE items(id TEXT PRIMARY KEY,data TEXT NOT NULL);
            CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT);
            """)
            for n in range(16):
                lib.upsert(c,dict(id=f'{n:024x}',title=f'AI discovery {n}',feed=1,
                                  url=f'https://example.org/{n}',kind='资讯',date=self.today.isoformat()))
        self.select=self.enterContext(patch.object(news_editor,'edit',side_effect=self.edit))

    @staticmethod
    def edit(day,candidates,history,less,size=6):
        return [dict(item=x['id'],title=x['title'],topic='Science',reason='新发现',deck='A public report.',
                     ai=True,related_ids=[f'{15:024x}'] if x['id']==f'{0:024x}' else []) for x in candidates[:size]]

    def test_saved_pages_and_related_reports(self):
        page=press.dispatch(dict(op='front'))
        self.assertEqual(len(page['stories']),6)
        press.dispatch(dict(op='less',topic='Science',enabled=True))
        with lib.db() as c:
            lib.upsert(c,dict(id=page['stories'][0]['item'],title='Changed next morning'))
        old=press.dispatch(dict(op='front'))
        self.assertEqual(old['stories'],page['stories'])
        self.assertEqual(old['less'],['Science'])
        self.assertEqual(self.select.call_count,1)
        self.assertEqual(press.dispatch(dict(op='preferences'))['count'],6)
        self.assertTrue(press.dispatch(dict(op='next',day=page['day'],number=1))['limited'])
        self.assertEqual(self.select.call_count,1)
        press.dispatch(dict(op='preferences',count=9))
        second=press.publish(self.today+dt.timedelta(days=1))
        self.assertEqual(self.select.call_args.args[-1],['Science'])
        self.assertEqual(len(self.select.call_args.args[1]),9)
        self.assertEqual(second['number'],1)
        self.assertEqual(len(second['stories']),9)
        self.assertEqual(len(press.dispatch(dict(op='archive'))['issues']),2)
        self.assertTrue(press.publish(self.today+dt.timedelta(days=1),after=1)['exhausted'])
        self.assertEqual(len(press.dispatch(dict(op='archive'))['issues']),2)
        self.assertEqual(press.dispatch(dict(op='less',topic='Science',enabled=False))['less'],[])

    def test_daily_size_applies_to_next_edition_and_preserves_archive(self):
        first=press.dispatch(dict(op='front'))
        self.assertEqual(len(first['stories']),6)
        press.dispatch(dict(op='preferences',count=3))
        self.assertEqual(press.dispatch(dict(op='front')),first)
        second=press.publish(self.today+dt.timedelta(days=1))
        self.assertEqual(len(second['stories']),3)
        self.assertFalse(set(s['item'] for s in first['stories'])&set(s['item'] for s in second['stories']))
        self.assertEqual(self.select.call_count,2)
        self.assertEqual(press.dispatch(dict(op='front')),first)
        self.assertEqual(len(press.dispatch(dict(op='archive'))['issues']),2)
        for count in (0,5,10,True,'3'):
            with self.assertRaises(ValueError):
                press.dispatch(dict(op='preferences',count=count))
        self.assertEqual(press.dispatch(dict(op='preferences'))['count'],3)

    def test_concurrent_initial_load(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            pages=list(pool.map(lambda _:press.publish(),range(4)))
        self.assertTrue(all(p==pages[0] for p in pages))
        self.select.assert_called_once()

    def test_no_empty_issue_or_date_jump(self):
        self.select.side_effect=None
        self.select.return_value=[]
        self.assertTrue(press.publish()['exhausted'])
        self.assertFalse(press.dispatch(dict(op='archive'))['issues'])
        for data in [dict(op='next',day='2000-01-01'),dict(op='next',number=3),
                     dict(op='get',number=False),dict(op='less',topic='Other',enabled=True)]:
            with self.assertRaises(ValueError):
                press.dispatch(data)

    def lesson(self, data):
        return server.app.test_client().post('/api/lesson',json=data,base_url=server.BASE,
            headers={'Origin':server.BASE,'X-Study':'1'})

    def test_press_lesson_uses_frozen_copy_and_cache_without_opening(self):
        page=press.publish()
        story=page['stories'][0]
        data=dict(unit='press',day=page['day'],number=1,id=story['item'],mode='grammar',index=1,text='public')
        with lib.db() as c:
            lib.upsert(c,dict(id=story['item'],title='The feed has changed.'))
        root=lib.DB.parent
        (root/'config').mkdir()
        cfg=dict(enabled=True,key_env='TEST_NEWS_KEY',model='test',endpoint='https://example.org')
        (root/'config/daily.json').write_text(json.dumps({'ai':cfg}),encoding='utf8')
        self.enterContext(patch.object(lib,'ROOT',root))
        self.enterContext(patch.dict(os.environ,TEST_NEWS_KEY='test'))
        post=self.enterContext(patch.object(server.study.requests,'post'))
        download=self.enterContext(patch.object(press.offline,'ensure'))
        read=self.enterContext(patch.object(press.reader,'reading'))

        def answer(payload):
            post.return_value.json.return_value={'choices':[{'finish_reason':'stop','message':{'content':payload}}]}

        def sent():
            return json.loads(post.call_args.kwargs['json']['messages'][1]['content'])

        self.assertIsNone(self.lesson(dict(data,cache_only=True)).json['result'])
        post.assert_not_called()
        answer(json.dumps(dict(parts=[[story['deck'],'主干','一份公开报告','']],meaning='一份公开报告',link='')))
        result=self.lesson(data).json
        self.assertFalse(result['cached'])
        self.assertEqual(sent(),dict(sentence=story['deck'],focus='public'))
        for cached in (self.lesson(dict(data,cache_only=True)),self.lesson(data)):
            self.assertEqual(cached.json,dict(result=result['result'],cached=True))
        post.assert_called_once()
        answer(json.dumps(dict(zh=['一项发现'])))
        title=dict(data,index=0,mode='bilingual',text=story['title'])
        self.assertEqual(self.lesson(title).json['result'],['一项发现'])
        self.assertEqual(sent(),dict(title=story['title'],cues=[story['title']],deck=story['deck']))
        answer('公开的')
        self.assertEqual(self.lesson(dict(data,mode='explain')).json['result'],'公开的')
        self.assertEqual(sent()['focus'],'public')
        self.assertIn(story['title'],sent()['nearby'])
        self.assertIn(story['deck'],sent()['nearby'])
        self.assertEqual(press.publish()['opened'],[])
        download.assert_not_called()
        read.assert_not_called()

    def test_press_lesson_requires_exact_saved_story_and_field(self):
        page=press.publish()
        story=page['stories'][0]
        data=dict(unit='press',day=page['day'],number=1,id=story['item'],mode='grammar',index=0,text=story['title'])
        with patch.object(server.study,'ask') as ask:
            for change in (dict(day=None),dict(day='2000-01-01'),dict(number=True),dict(number=2),
                           dict(id=f'{12:024x}'),dict(index=False),dict(index=1),dict(index=2),
                           dict(text=''),dict(text=None),dict(text='injected'),dict(text=story['title'].lower()),
                           dict(mode='unrecognized'),dict(mode='bilingual',text='a different sentence'),
                           dict(mode='explain',text=story['deck'])):
                with self.subTest(change=change):
                    self.assertEqual(self.lesson(dict(data,**change)).status_code,400)
            ask.assert_not_called()
        self.assertEqual(press.publish()['opened'],[])

    def test_only_download_on_demand_and_retry_invalid_text(self):
        key=f'{0:024x}'
        def store(x,path):
            path.write_text('A new AI discovery reported today. '*24,encoding='utf8')
        with patch.object(press.offline,'article',side_effect=store) as download:
            press.publish()
            download.assert_not_called()
            x=dict(id=key,kind='资讯')
            path=press.offline.path_for(x)
            path.parent.mkdir(parents=True)
            path.write_text('Just a moment...',encoding='utf8')
            for _ in range(2):
                self.assertEqual(press.dispatch(dict(op='open',id=key))['article']['label'],'英文正文')
            download.assert_called_once()
            self.assertEqual(press.publish()['opened'],[key])


if __name__=='__main__':
    unittest.main()
