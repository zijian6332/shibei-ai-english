"""Word forms and single-selection translations. No live API or learner data."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import server as s
from word_forms import base_form


class Inflections(unittest.TestCase):
    def test_technical_and_irregular(self):
        for word,sentence,want in [
                ('Coding','Coding agents are tasked with producing applications.','code'),
                ('using','They are using data.','use'),
                ('trained','They trained the model.','train'),
                ('studied','Researchers studied the models.','study'),
                ('built','We built a website.','build'),
                ('written','He has written two papers.','write'),
                ('applications','We use these applications.','application'),
                ('datasets','We collect two complementary datasets.','dataset'),
                ('embeddings','These embeddings are useful.','embedding'),
                ('LLMs','They are fine-tuning LLMs.','LLM'),
                ('fine-tuning','They are fine-tuning LLMs.','fine-tune'),
                ('largest','We observed the largest improvements.','large'),
                ('better','The new method is better than the old one.','good'),
                ('data','Training data is expensive.','data'),
                ('advanced','They used an advanced method.','advanced'),
                ('sophisticated','They produce sophisticated interactive applications.','sophisticated'),
                ('full-duplex','This model supports full-duplex video.','full-duplex'),
                ('ChatGPT','They used ChatGPT.','ChatGPT')]:
            with self.subTest(word=word):
                self.assertEqual(base_form(word,sentence),want)

    def test_context(self):
        for word,sentence,want in [
                ('learning','Machine learning is effective.','learning'),
                ('Learning','Learning improves over time.','learning'),
                ('learning','We are learning from data.','learn'),
                ('Training','Training data is expensive.','training'),
                ('training','We are training a model.','train')]:
            with self.subTest(sentence=sentence):
                self.assertEqual(base_form(word,sentence),want)
        self.assertEqual(base_form('saw','He saw a saw.',1),'see')
        self.assertEqual(base_form('saw','He saw a saw.',2),'saw')

    def test_without_tagger(self):
        with patch('word_forms._tagger',return_value=None):
            self.assertEqual(base_form('using','I am using Python.'),'use')
            self.assertEqual(base_form('learning','I study machine learning.'),'learning')
            self.assertEqual(base_form('embeddings','These are embeddings.'),'embedding')


class IsolatedBook(unittest.TestCase):
    passage=('we collect two complementary datasets: 6,858 pairs of applications with human preferences '
             'and corresponding agent traces, and 222 applications with human-verified requirement labels.')

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        (root/'logs').mkdir()
        cfg=root/'config'
        cfg.mkdir()
        model=dict(model='offline',enabled=True,key_env='TEST_LOCAL_KEY',endpoint='https://example.invalid')
        (cfg/'daily.json').write_text(json.dumps(dict(ai=model)),encoding='utf-8')
        self.enterContext(patch.multiple(s.lib,ROOT=root,DB=cfg/'test.sqlite'))
        self.enterContext(patch.multiple(s.clip_sync,ROOT=root,BOOK=root/'book.json',ARCHIVE=root/'backup.json'))
        self.enterContext(patch.dict(os.environ,TEST_LOCAL_KEY='fixture'))
        self.enterContext(patch.object(s,'study_item',return_value=dict(title='Example')))
        self.enterContext(patch.object(s.papers,'get',return_value=dict(title='Example',pages=2)))
        self.post=self.enterContext(patch.object(s.requests,'post'))
        self.client=s.app.test_client()

    def answer(self,**data):
        self.post.return_value=Mock(**{'json.return_value':dict(choices=[dict(finish_reason='stop',
            message=dict(content=json.dumps(data)))])})

    def api(self,route,**data):
        r=self.client.post('/api/'+route,base_url=s.BASE,json=data,headers={'Origin':s.BASE,'X-Study':'1'})
        self.assertEqual(r.status_code,200,r.json)
        return r.json

    def test_lemma_saved_once(self):
        query=dict(id='example',word='embeddings',text='Word embeddings are useful.',occurrence=1)
        entry=self.api('lookup',**query)
        self.assertEqual((entry['lemma'],entry['source']),('embedding','missing'))
        self.post.assert_not_called()
        self.answer(meaning='嵌入向量',pos='n.',ipa='ɪmˈbedɪŋ',why='这里是一个复数名词。')
        sense=self.api('context',**query)
        payload=self.post.call_args.kwargs['json']
        self.assertEqual(payload['thinking'],{'type':'disabled'})
        selection=json.loads(payload['messages'][1]['content'])
        self.assertEqual((selection['selected'],selection['lemma']),('embeddings','embedding'))
        self.assertEqual(self.api('addToDictionary',**query)['lemma'],'embedding')
        self.assertFalse(s.clip_sync.BOOK.exists())
        for word in ('embedding','embeddings'):
            self.api('word',**dict(query,word=word,raw=query['word'],meaning=sense['result'],
                                   pos=sense['pos'],ipa=sense['ipa'],source='ai'))
        again=self.api('lookup',**query)
        self.assertEqual((again['lemma'],again['choice']),('embedding','嵌入向量'))
        self.post.assert_called_once()
        book=json.loads(s.clip_sync.BOOK.read_text(encoding='utf8'))['words']
        self.assertEqual([row['word'] for row in book],['embedding'])
        contexts=book[0]['senses'][0]['contexts']
        self.assertEqual([x['text'] for x in contexts],[query['text']])

    def test_paper_translation(self):
        q=dict(id='pdf-test',page=1,op='bilingual',selection=self.passage)
        self.assertIsNone(self.api('paper',**q,cache_only=True)['result'])
        self.post.assert_not_called()
        self.answer(zh=['我们收集了两个互补的数据集，','其中有 6,858 对应用和 222 个应用。'])
        expected=['我们收集了两个互补的数据集，其中有 6,858 对应用和 222 个应用。']
        self.assertEqual(self.api('paper',**q)['result'],expected)
        self.assertEqual(self.api('paper',**q),dict(result=expected,cached=True))
        self.post.assert_called_once()
        self.assertFalse(s.clip_sync.BOOK.exists())
        self.answer(zh='整段译文')
        self.assertEqual(self.api('paper',**dict(q,selection='One more sentence.'))['result'],['整段译文'])

    def test_error_and_timed_subtitles(self):
        for raw in ('{}','null','{"zh": [""]}','{"zh": 1}', 'not json'):
            with self.assertRaisesRegex(ValueError,'收到完整的译文') as error:
                s.study._translation_result(raw,1)
            self.assertNotIn('字幕',str(error.exception))
        with self.assertRaisesRegex(ValueError,'字幕'):
            s.study._translation_result('{"zh": ["一个结果"]}',2)
        self.assertEqual(s.study._translation_result('{"zh":["一","二"]}',2),['一','二'])

    def test_existing_translation(self):
        self.answer(zh=['旧版译文'])
        source=dict(title='Example',cues=[self.passage])
        s.study.ask('old prompt',source)
        cached=s.study.translate_selection(source,'old prompt')
        self.assertEqual(cached,dict(result=['旧版译文'],cached=True))
        self.post.assert_called_once()


if __name__=='__main__':
    unittest.main()
