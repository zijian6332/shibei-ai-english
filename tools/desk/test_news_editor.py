"""Selection tests with deterministic article metadata; no API key needed."""
import datetime as dt
import json
import unittest
from unittest.mock import patch

import news_editor as ed

DAY = dt.date(2026,12,22)


def article(i, **changes):
    base = dict(id=str(i), date=DAY.isoformat(), title=f"New AI model version {i} released",
                kind='资讯', source=f"Source {i}", summary="The release reduces training costs for model developers.",
                url=f'https://example.org/news/{i}')
    return dict(base, **changes)


def choice(i, score=88, **changes):
    base = dict(n=i, value=score, title=f"Developers try AI model {i}", deck="Developers have access to the new release.",
                topic=ed.TOPICS[i % len(ed.TOPICS)], reason="新模型的训练成本降低了。")
    return dict(base, **changes)


def response(picks):
    return dict(result=json.dumps(dict(picks=picks)))


class Edition(unittest.TestCase):
    def test_reject_papers_old_and_published(self):
        rows = [article(0,kind='论文'), article(1,arxiv='1111.2222'),
                article(2,url='https://example.org/raw.PDF?p=9'), article(3,url='file:///p'),
                article(4,date='2026-01-02'),article(5,date='2026-12-23'),article(6,title='新发布的人工智能模型'),
                article(7),article(8,url='http://www.example.org/news/7/?utm_source=weekly'),
                article(9,title=article(7)['title']), article(10,kind='播客'),article(11,custom=True),
                article(12,manual=True),article(13,url='http://127.0.0.1/open'),
                article(14,url='http://docs.internal/news'),article(15,url='https://192.168.1.8/news')]
        with patch.object(ed.study,'ask') as ask:
            self.assertEqual(ed.edit(DAY,rows,[article(7)],[]),[])
            ask.assert_not_called()

    def test_same_version_only_and_independent_sources(self):
        rows = [article(0,title='Lab introduces new Claude 5.1 model for coding'),
                article(1,title='Lab launches Claude 5.1 model for coding'),
                article(2,source='Source 1',title='Lab launches Claude 5.1 model for coding'),
                article(3,title='Lab launches Claude 5.1 model for coding',date='2026-12-21'),
                article(4,title='Lab launches Claude 5.2 model for coding'),
                article(5,title='Lab launches Claude 5.1 model for coding',date='2026-12-01')]
        pool=ed._pool(DAY,rows,[])
        self.assertEqual([g['x']['id'] for g in pool],['0','4'])
        self.assertEqual(ed._heat(DAY,pool[0],[]),3)

    def test_combined_reports_hidden_next_issue(self):
        rows=[article(i) for i in range(3)]+[article(3,title=article(1)['title'])]
        with patch.object(ed.study,'ask',return_value=response([choice(0,also=[1]),choice(1)])):
            lead=ed.edit(DAY,rows,[],[])[0]
        self.assertEqual(lead['related_ids'],['1','3'])
        self.assertEqual([g['x']['id'] for g in ed._pool(DAY,rows,[lead])],['2'])
        self.assertEqual(len(ed._related({'x':rows[0],'copies':[article(i) for i in range(22)]},[])),12)

    def test_semantic_copies_and_preferences(self):
        entries=[choice(0,95,topic='Policy',also=[1,2]),choice(1,92),choice(2,91),choice(3,90)]
        with patch.object(ed.study,'ask',return_value=response(entries)) as ask:
            rows=[article(i) for i in range(4)]
            first=ed.edit(DAY,rows,[],[])
            args=ask.call_args
            second=ed.edit(DAY,rows,[],['Policy'])
            self.assertEqual(ask.call_args,args)
            self.assertEqual([s['item'] for s in first],['0','3'])
            self.assertEqual([s['item'] for s in second],['3','0'])
            self.assertTrue(all(s['ai'] for s in first))

    def test_public_payload_and_edition_limit(self):
        rows=[article(i,notes='private',summary='Long text '*200) for i in range(70)]
        history=[article(90),article(91,url='http://127.0.0.1/private')]
        with patch.object(ed.study,'ask',return_value=response([choice(i) for i in range(9)])) as ask:
            result=ed.edit(DAY,rows,history,[])
            self.assertEqual(len(result),6)
            ask.assert_called_once()
            data=ask.call_args.args[1]
            self.assertEqual(data['published'],[article(90)['title']])
            self.assertEqual(len(data['stories']),48)
            for s in data['stories']:
                self.assertEqual(set(s),{'n','date','source','title','summary'})
                self.assertLessEqual(len(s['summary']),280)
            self.assertEqual(len(ed.edit(DAY,rows,history,[],size=3)),3)
            self.assertEqual(len(ed.edit(DAY,rows,history,[],size=9)),9)

    def test_do_not_turn_a_goal_into_a_result(self):
        item = article(0,summary='A trial brings the team closer to building a better robot.')
        deck, _ = ed._copy(item, 'The team built a better robot.', '说明。')
        self.assertEqual(deck,item['summary'])
        item = article(1,summary='',source='Guest Forum')
        deck, reason = ed._copy(item, 'Guest Forum reports faster AI inference.', '端侧推理。')
        self.assertEqual(deck,'Faster AI inference.')
        self.assertIn('仅据标题',reason)

    def test_outlet_balance_and_no_injected_row(self):
        rows=[article(1,source='Big'),article(2,source='Big'),article(3)]
        # Source rotation moves source 3 ahead of the second "Big" story.
        picks=[choice(0,99),choice(2,98),choice(1,93),choice(0,100),choice(99,100),choice(False)]
        with patch.object(ed.study,'ask',return_value=response(picks)):
            result=ed.edit(DAY,rows,[],[])
        self.assertEqual([p['item'] for p in result],['1','3','2'])
        self.assertEqual([p['source'] for p in result],['Big','Source 3','Big'])

    def test_ai_offline_recovery_and_no_filler(self):
        rows=[article(1),article(2,title='Dining tips',summary='Lunch specials.')]
        for broken in (ValueError('offline'),OSError(),json.JSONDecodeError('invalid','X',0)):
            with patch.object(ed.study,'ask',side_effect=broken),self.assertLogs(level='WARNING'):
                result=ed.edit(DAY,rows,[],[])
                self.assertEqual([p['item'] for p in result],['1'])
                self.assertFalse(result[0]['ai'])
        with patch.object(ed.study,'ask',return_value=response([])):
            self.assertEqual(ed.edit(DAY,rows,[],[]),[])


if __name__=='__main__':
    unittest.main()
