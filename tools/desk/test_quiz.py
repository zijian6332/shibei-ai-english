"""Isolated comprehension tests. All sources and the model are fixtures."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zlib

import library as lib
import newspaper
import offline
import papers
import quiz
import sentences
import study


TEXT = ('A robot was trained to carry books to the reading room. '
        'On its first trip, it missed the turn near the stairs. '
        'The engineers added a green stripe to the floor to help the robot find the turn. '
        'It followed the new marker and delivered the books on time.')
QUESTION = dict(stem='What did the engineers add?', options=['A red flag', 'A green stripe',
                'A new door', 'A traffic light'], answer='B', evidence=[3], why='工程师在地面增加了绿色标记。')


def response(result):
    r = Mock()
    r.json.return_value = dict(choices=[dict(finish_reason='stop', message=dict(content=lib.dump(result)))])
    return r


class QuizTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        for module, name, value in [(lib, 'DB', root/'tmp.db'), (lib, 'FRONT', root/'front'),
                                    (lib, 'ROOT', root), (sentences, 'CACHE', root/'cache')]:
            change = patch.object(module, name, value)
            change.start()
            self.addCleanup(change.stop)
        with lib.db() as c:
            c.execute('CREATE TABLE items(id TEXT PRIMARY KEY, data TEXT)')
            newspaper.setup(c)
        (root/'config').mkdir()
        (root/'config/daily.json').write_text(lib.dump({'ai': {
            'enabled': True, 'model': 'quiz-fixture', 'endpoint': 'https://example.invalid',
            'key_env': 'QUIZ_FIXTURE_KEY'}}), encoding='utf8')
        key = patch.dict(os.environ, QUIZ_FIXTURE_KEY='test-only')
        key.start()
        self.addCleanup(key.stop)
        self.post = Mock(return_value=response(dict(questions=[QUESTION])))
        ai = patch.object(study.requests, 'post', self.post)
        ai.start()
        self.addCleanup(ai.stop)
        self.article = dict(id='a'*24, kind='博客', title='Delivery robots', url='https://example.invalid')
        self.path = offline.path_for(self.article)
        self.path.parent.mkdir(parents=True)
        self.path.write_text(TEXT+'\n'+TEXT, encoding='utf8')
        with lib.db() as c:
            lib.upsert(c, self.article)

    def request(self, **kwargs):
        if not kwargs:
            kwargs['id'] = self.article['id']
        source = quiz.dispatch(dict(op='source', **kwargs))
        return dict(count=1, level='入门', version=source['version'], **kwargs)

    def test_grading_uses_only_validated_cache(self):
        request = self.request()
        with self.assertRaisesRegex(ValueError, '缓存'):
            quiz.dispatch(dict(op='grade', picks=[0], **request))
        self.post.assert_not_called()
        first = quiz.dispatch(dict(op='start', **request))
        self.assertFalse(first['cached'])
        self.assertEqual(set(first['questions'][0]), {'stem', 'options', 'anchor'})
        self.assertEqual(first['questions'][0]['anchor'], 2)
        self.assertTrue(quiz.dispatch(dict(op='start', **request))['cached'])
        self.assertEqual(quiz.dispatch(dict(op='grade', picks=[1], **request))['score'], 1)
        wrong = quiz.dispatch(dict(op='grade', picks=[0], **request))
        self.assertEqual(wrong['score'], 0)
        self.assertEqual(wrong['questions'][0]['proof'], [2])
        self.assertEqual(wrong['questions'][0]['why'], QUESTION['why'])
        self.post.assert_called_once()
        provider = self.post.call_args.kwargs['json']
        self.assertEqual(provider['thinking'], {'type': 'disabled'})
        self.assertEqual(provider['response_format']['type'], 'json_object')
        self.assertNotIn('example.invalid', lib.dump(provider))
        for change in ({'level':'挑战'}, {'edition':2}):
            self.assertFalse(quiz.dispatch(dict(request, op='start', **change))['cached'])
        self.path.write_text(TEXT.replace('books','bookshelves')+'\n'+TEXT, encoding='utf8')
        with self.assertRaisesRegex(ValueError,'变动'):
            quiz.dispatch(dict(op='grade', picks=[1], **request))

    def test_invalid_inputs_never_call_model(self):
        request = self.request()
        for bad in ({'count':0},{'count':True},{'count':6},{'level':'hard'},{'edition':-1},
                    {'op':'grade','picks':[]},{'op':'grade','picks':[True]},{'op':'grade','picks':[4]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                quiz.dispatch({**request, 'op':'start', **bad})
        self.path.unlink()
        with self.assertRaisesRegex(ValueError,'正文'):
            self.request()
        self.post.assert_not_called()

    def test_invalid_answers_are_never_cached(self):
        request = dict(self.request(), op='start')
        bad = response(dict(questions=[dict(QUESTION, evidence=[99])]))
        self.post.side_effect = [bad, bad, bad, response(dict(questions=[QUESTION]))]
        with self.assertRaisesRegex(ValueError,'原文'):
            quiz.dispatch(request)
        self.assertFalse(quiz.dispatch(request)['cached'])
        self.assertTrue(quiz.dispatch(request)['cached'])
        self.assertEqual(self.post.call_count,4)

    def test_invalid_questions(self):
        data = dict(count=1, kind='博客', lines=[{}, {}, {}])
        for bad in ({'stem':'中文题干'}, {'options':['a','b','c']}, {'options':['Red','RED.','green','blue']},
                    {'answer':'AB'}, {'why':'No explanation'}, {'evidence':[]}, {'evidence':[True]},
                    {'evidence':[0]}, {'evidence':[3,3]}, {'evidence':[2,1]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                quiz.validate(dict(questions=[dict(QUESTION, **bad)]), data)
        with self.assertRaises(ValueError):
            quiz.validate(dict(questions=[QUESTION, QUESTION]),dict(data,count=2))

    def test_newspaper_sources_have_real_ids_and_cannot_mix(self):
        day='2026-12-22'
        stories=[dict(item=k*24, title='Delivery '+k, deck=TEXT) for k in 'bc']
        with lib.db() as c:
            c.execute('INSERT INTO newspaper VALUES(?,?,?)', (day,1,lib.dump(stories)))
        ref=dict(unit='press',day=day,number=1)
        source=quiz.dispatch(dict(op='source',**ref))
        self.assertEqual([row['id'] for row in source['rows']], [k*24 for k in 'bbcc'])
        quiz.dispatch(dict(op='start', **self.request(**ref)))
        payload=json.loads(self.post.call_args.kwargs['json']['messages'][1]['content'])
        self.assertEqual([line['story'] for line in payload['lines']], [1,1,2,2])
        with self.assertRaisesRegex(ValueError,'不同报道'):
            quiz.validate(dict(questions=[dict(QUESTION,evidence=[2,3])]),payload)

    def test_media_retains_original_timestamps(self):
        for kind in ('视频','播客'):
            path=self.root/'dummy.en.srt'
            path.write_text('1\n00:00:04,000 --> 00:00:24,000\n'+TEXT+'\n',encoding='utf8')
            item=dict(id='b'*24, kind=kind, title='How robots deliver books', sub=str(path))
            with lib.db() as c:
                lib.upsert(c,item)
            rows=quiz.dispatch(dict(op='source',id=item['id']))['rows']
            self.assertEqual(rows[0]['start'],4)
            self.assertEqual(rows[-1]['end'],24)
            self.assertEqual(' '.join(row['text'] for row in rows),TEXT)
            with self.assertRaisesRegex(ValueError,'不连续'):
                quiz.validate(dict(questions=[dict(QUESTION,evidence=[1,3])]),
                              dict(kind=kind,count=1,lines=[dict(cue=i) for i in range(3)]))
        self.post.assert_not_called()

    def test_paper_does_not_change_page_or_send_history(self):
        papers.init()
        key='pdf-'+'d'*64
        with lib.db() as c:
            c.execute('INSERT INTO papers VALUES(?,?,?,?,?,?,?)',(key,'private-title',3,None,2,100,'private-history'))
            ocr=lib.dump(dict(blocks=[dict(text=TEXT)])).encode()
            c.execute('INSERT INTO paper_ocr VALUES(?,?,?)',(key,2,zlib.compress(ocr)))
        with patch.object(papers,'source',return_value=self.root/'dummy.pdf'), \
             patch.object(papers,'_texts',return_value=[TEXT+'\n\nWe scale each product by 1 .\n\n√dk','scan','References\n\nprivate-reference']):
            request=self.request(id=key)
            rows=quiz.dispatch(dict(op='source',id=key))['rows']
            self.assertEqual([r['page'] for r in rows],[1]*4+[2]*4)
            quiz.dispatch(dict(op='start',**request))
        self.assertNotIn('private-',lib.dump(self.post.call_args.kwargs['json']))
        self.assertEqual(papers.get(key)['page'],2)
        self.assertEqual(papers.get(key)['touched'],100)

    def test_unsupported_paper_formula_or_number_is_rejected(self):
        data=dict(kind='论文',count=1,lines=[dict(text=TEXT)]*3)
        for claim in ('Why did the authors scale scores by 1/√dk?', 'Why did the team use 38 robots?'):
            with self.assertRaisesRegex(ValueError,'公式或数字'):
                quiz.validate(dict(questions=[dict(QUESTION,stem=claim)]),data)

    def test_paper_keeps_sentences_across_blocks_and_page_numbers(self):
        papers.init()
        item=dict(id='pdf-'+'a'*64)
        pages=['We chose the method because it worked better\n\nduring training. '
               'The network performs well when the sequence\n\n1',
               'length is short enough for the model.']
        with patch.object(papers,'source',return_value=self.root/'dummy.pdf'), \
             patch.object(papers,'_texts',return_value=pages):
            rows=list(quiz._paper_rows(item))
        self.assertEqual(len(rows),2)
        self.assertTrue(rows[0]['text'].endswith('better during training.'))
        self.assertIn('the sequence length is short',rows[1]['text'])
        self.assertEqual((rows[1]['page'],rows[1]['endPage']),(1,2))

    def test_sampling_is_bounded_and_keeps_provenance(self):
        rows=[dict(text=TEXT,page=n) for n in range(700)]
        selected,sampled=quiz._passages(rows)
        self.assertTrue(sampled)
        self.assertLessEqual(sum(len(r['text']) for r in selected),20000)
        self.assertEqual(selected[0]['page'],0)
        self.assertGreater(selected[-1]['page'],600)


if __name__=='__main__':
    unittest.main()
