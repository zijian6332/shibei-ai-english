"""Offline grammar-card tests. No application configuration or user data is used."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import study


SENTENCE = 'The tools we built can read and write files.'
ANSWER = dict(units=[
    dict(t='The tools', role='主语', main=True, tip='说明谁执行这两个动作。'),
    dict(t='we built', role='定语从句', to='tools', tip='限定是哪一组工具。'),
    dict(t='can read and write', role='并列谓语', peers=['read','write'], shared='can'),
    dict(t='files.', role='宾语', main=True, tip='是两个动作共同的对象。')
], meaning='我们开发的工具可以读写文件。', link='we built 修饰 tools。', restore='')


def analyze(units):
    return study.grammar_result(' '.join(u['t'] for u in units), dict(units=units,meaning='译文'))


class GrammarCards(unittest.TestCase):
    def test_original_and_legacy_offsets(self):
        sentence = '  The  tools we built\ncan read and write files.  '
        result = study.grammar_result(sentence, ANSWER)
        self.assertEqual(''.join(p[0] for p in result['parts']), sentence)
        self.assertEqual(result['units'][0]['anchor'], 'tools')
        self.assertEqual(result['units'][1]['to'], 0)
        self.assertEqual(result['targets'], ['', 'tools', '', ''])
        self.assertEqual(result['units'][2]['peers'], ['read','write'])
        self.assertFalse(result['object'])
        self.assertEqual(sum(result['rows'],[]),list(range(4)))
        for u,p in zip(result['units'],result['parts']):
            self.assertIs(type(u['main']), bool)
            self.assertEqual([u['t'],u['role'],u['tip']], [p[0].strip(),*p[1:]])

    def test_nested_and_typographic_quotes(self):
        units = [dict(t='ChatGPT', role='主语'),
                 dict(t='can listen, speak, and see', role='并列谓语',
                      peers=['listen','speak','see'], shared='ChatGPT can'),
                 dict(t='with the same natural back-and-forth', role='方式状语', to=1, groupEnd=3),
                 dict(t="you're used to with earlier models.", role='定语从句', to='back-and-forth')]
        text = ' '.join(u['t'] for u in units).replace("'", '’')
        result = study.grammar_result(text, dict(units=units,meaning='译文'))
        self.assertEqual(' '.join(u['t'] for u in result['units']), text)
        self.assertEqual(result['units'][2]['anchor'], 'back-and-forth')
        self.assertEqual(result['units'][2]['groupEnd'], 3)
        self.assertEqual(result['units'][3]['to'], 2)

    def test_shared_noun_and_clause(self):
        units = [dict(t='We', role='主语'), dict(t='demonstrate',role='谓语'),
                 dict(t='that',role='从属连词',clause=1),dict(t='a judge',role='主语',clause=1),
                 dict(t='can improve', role='谓语',clause=1),
                 dict(t='both evaluation and generation',role='并列宾语',
                      peers=['evaluation','generation'],shared='can improve',clause=1),
                 dict(t='of interactive applications.',role='后置定语',to=5,clause=1)]
        result = analyze(units)
        self.assertEqual(result['rows'], [[0,1],[2,3,4,5,6]])
        self.assertTrue(result['object'])
        self.assertEqual(result['targets'][6], 'both evaluation and generation')

    def test_parallel_clauses(self):
        units = [dict(t='I',role='主语'),dict(t='looked for clues,',role='谓语'),
                 dict(t='and',role='并列连词',parallel=['I looked for clues …','it turns out that …']),
                 dict(t='it',role='形式主语'),dict(t='turns out',role='谓语'),
                 dict(t='that learning is hard.', role='主语从句')]
        result = analyze(units)
        self.assertEqual(result['units'][2]['parallel'], units[2]['parallel'])
        self.assertTrue(all(u['to'] is None for u in result['units']))
        units[2]['parallel'].reverse()
        with self.assertRaises(ValueError):
            analyze(units)

    def test_ambiguous_targets_do_not_guess(self):
        units = [dict(t='Tools',role='主语'),dict(t='build',role='谓语'),
                 dict(t='tools',role='宾语'),dict(t='that last.',role='定语从句',to='tools')]
        self.assertIsNone(analyze(units)['units'][3]['to'])
        units[3]['to'] = 2
        self.assertEqual(analyze(units)['units'][3]['to'], 2)

    def test_examples_qualify_the_noun(self):
        units=[dict(t='We',role='主语'),dict(t='build',role='谓语'),dict(t='applications',role='宾语'),
               dict(t='such as websites and games.',role='同位语',to='applications')]
        result=analyze(units)
        self.assertEqual(result['units'][3]['role'],'后置定语')
        self.assertEqual(result['units'][3]['to'],2)

    def test_optional_links_never_change_the_sentence(self):
        obj=copy.deepcopy(ANSWER)
        obj['units'][0]['to']=2
        obj['units'][2]['peers']=['write','read']
        result=study.grammar_result(SENTENCE,obj,allow_partial_links=True)
        self.assertEqual(result['targets'],['','tools','',''])
        self.assertNotIn('peers',result['units'][2])
        obj['units'][0]['t']='We'
        with self.assertRaises(ValueError):
            study.grammar_result(SENTENCE,obj,allow_partial_links=True)

    def test_malformed_answers(self):
        broken = [(1,dict(t='we invented')), (1,dict(t='we buil-t')), (1,dict(t='we')),
                  (1,dict(role='关系词说明')), (1,dict(role=[])), (1,dict(to='tool')),
                  (1,dict(to=1)), (1,dict(to=True)), (1,dict(to=4)), (1,dict(to=-1)),
                  (1,dict(groupEnd=4)), (0,dict(anchor='tools we')), (0,dict(to=2)),
                  (1,dict(tip='only English')), (3,dict(main='false')),
                  (2,dict(peers=['write','read'])), (2,dict(peers=['read','read'])),
                  (2,dict(peers=['read','files'])), (2,dict(shared='see')), (2,dict(shared='write'))]
        for index,change in broken:
            with self.subTest(change=change):
                obj = copy.deepcopy(ANSWER)
                obj['units'][index].update(change)
                with self.assertRaises(ValueError):
                    study.grammar_result(SENTENCE, obj)
        with self.assertRaisesRegex(ValueError, '成环'):
            analyze([dict(t='far',role='程度状语',to=1),dict(t='away',role='地点状语',to=0)])


class GrammarCache(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cfg = root / 'config'
        cfg.mkdir()
        model = dict(model='offline',enabled=True,key_env='GRAMMAR_TEST_ONLY',endpoint='https://test.invalid')
        (cfg/'daily.json').write_text(json.dumps(dict(ai=model)),encoding='utf-8')
        self.enterContext(patch.multiple(study.lib, ROOT=root, DB=cfg/'test.sqlite'))
        self.enterContext(patch.dict(os.environ,GRAMMAR_TEST_ONLY='fixture'))
        self.post = self.enterContext(patch.object(study.requests,'post'))

    @staticmethod
    def _result(value):
        response = Mock()
        response.json.return_value = dict(choices=[dict(finish_reason='stop',
                                            message=dict(content=json.dumps(value)))])
        return response

    @staticmethod
    def _lesson(cached=False, text=SENTENCE):
        return study.lesson({},[(0,0,text)],dict(mode='grammar',cache_only=cached))

    def test_retry_does_not_store_invalid_result(self):
        self.assertEqual(self._lesson(True),dict(result=None,cached=False))
        self.post.assert_not_called()
        self.post.side_effect = [self._result(dict(units=[])),self._result(ANSWER)]
        first = self._lesson()
        self.assertFalse(first['cached'])
        self.assertEqual(self._lesson(True), dict(result=first['result'],cached=True))
        self.assertEqual(self._lesson(), dict(result=first['result'],cached=True))
        self.assertEqual(self.post.call_count,2)
        for call in self.post.call_args_list:
            self.assertEqual(call.kwargs['json']['thinking'],dict(type='disabled'))
        with study.lib.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM study_cache').fetchone()[0],1)

    def test_legacy_entries_are_read_only(self):
        old = dict(parts=[['The tools ','主语','工具'],['we built ','从句','我们建造的'],
                          ['can read and write ','谓语','能读写'],['files.','宾语','文件']],
                   targets=['','tools','',''],link='说明', meaning='译文',restore='')
        payload = dict(model='offline',thinking=dict(type='disabled'),temperature=.1,max_tokens=1800,
                       messages=[dict(role='system',content=study._OLD_GRAMMAR_GUIDE+study._RETRY),
                                 dict(role='user',content=study.lib.dump(dict(sentence=SENTENCE)))],
                       response_format=dict(type='json_object'))
        key = hashlib.sha256(study.lib.dump(payload).encode()).hexdigest()
        study.lookup(key)
        with study.lib.db() as db:
            db.execute('INSERT INTO study_cache VALUES(?,?)',(key,study.lib.dump(old)))
        for cached in (True,False):
            result = self._lesson(cached)
            self.assertTrue(result['cached'])
            self.assertEqual(result['result']['units'][1]['to'], 0)
        self.assertEqual(study.lookup(key), old)
        self.post.assert_not_called()

    def test_long_sentence(self):
        text = ' '.join([SENTENCE]*30)
        units = copy.deepcopy(ANSWER['units'] * 30)
        units = [dict(u,to=i-1) if i%4==1 else u for i,u in enumerate(units)]
        self.post.return_value = self._result(dict(units=units,meaning='长句示例'))
        result = self._lesson(text=text)['result']
        self.assertGreater(self.post.call_args.kwargs['json']['max_tokens'],1800)
        self.assertEqual(sum(result['rows'],[]),list(range(len(units))))
        self.assertEqual(''.join(p[0] for p in result['parts']),text)
        with self.assertRaises(ValueError):
            self._lesson(text=text*2)
        self.post.assert_called_once()


if __name__ == '__main__':
    unittest.main()
