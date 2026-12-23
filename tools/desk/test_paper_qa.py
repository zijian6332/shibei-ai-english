"""Offline tests with synthetic pages. No network or personal data."""
import json
import unittest
from unittest.mock import patch

import paper_qa as qa

QUOTE = "Removing the lookup table decreased accuracy from 89% to 62%."
PAGES = ["Abstract. We study a toy model."] + ["Irrelevant details. " * 160] * 10 + [
    "Ablation study. " + QUOTE,
    "Limitations. Our evaluation covered only drawings in a single classroom.",
]


def response(page, quote=QUOTE):
    return dict(result=json.dumps(dict(answer="准确率从 89% 降至 62%。", evidence=[dict(page=page, quote=quote)])))


class PaperQuestions(unittest.TestCase):
    def test_formula_lesson_and_follow_up(self):
        example = ['假设 A 比 B 高一分。', r'$\sigma(1)\approx0.731$']
        lesson = dict(answer='比较两项得分。', example=example, symbols=r'$x$ 是请求。', evidence=[])
        lesson['table'] = [['分差','损失'],[1,0.31],[-1,1.31]]
        with patch.object(qa.study, 'ask', return_value=dict(result=json.dumps(lesson))) as ask:
            first = qa.answer('Study', PAGES, 1, '解释公式', 'f(x)', formula=True)
            self.assertEqual(first['example'], example)
            self.assertEqual(first['symbols'], lesson['symbols'])
            self.assertEqual(first['table'][1], ['1','0.31'])
            self.assertTrue(first['formula'])
            second = qa.answer('Study', PAGES, 1, '为什么？', history=[dict(first, question='解释公式')])
            self.assertIn(example[1], ask.call_args.args[1]['history'][0]['answer'])
            self.assertNotIn('example', second)

    def test_equation_keeps_following_definition_and_verified_page(self):
        tex = r'L(x) = r_{\theta}(x)'
        context = 'L(x) = r_θ(x)'
        definition = 'where x is the user prompt.'
        texts = [QUOTE * 70, 'We estimate a reward. ' + context + '\n2', definition] + PAGES
        with patch.object(qa.study, 'ask', return_value=response(3,definition)) as ask:
            result = qa.answer("Study",texts,2,"请讲解公式",tex,context=context,formula=True)
        guide,payload,mode = ask.call_args.args
        self.assertFalse(mode)
        self.assertIn('上下标',guide)
        self.assertEqual(payload['selection'],tex)
        self.assertIn(context,payload['excerpts'][0]['text'])
        self.assertEqual(payload['excerpts'][1],dict(page=3,text=definition))
        self.assertLessEqual(len(payload['excerpts']),5)
        self.assertEqual(result['pages'],[3])

    def test_chinese_retrieval_and_payload_budget(self):
        with patch.object(qa.study, 'ask', return_value=response(12)) as ask:
            result = qa.answer("Synthetic study", PAGES, 1, "消融实验发现了什么？")
        self.assertEqual(result['pages'], [12])
        self.assertEqual(result['evidence'], [dict(page=12, quote=QUOTE)])
        ask.assert_called_once()
        _, payload, mode = ask.call_args.args
        self.assertFalse(mode)
        self.assertLessEqual(len(payload['excerpts']), 5)
        self.assertLessEqual(sum(len(i['text']) for i in payload['excerpts']), 6000)
        self.assertIn(QUOTE, payload['excerpts'][0]['text'])

    def test_current_page_selection_and_bounded_history(self):
        history = [dict(question=str(n), answer='a' * 1000) for n in range(4)]
        with patch.object(qa.study, 'ask', return_value=response(3)) as ask:
            result = qa.answer("Reading", ["", "", QUOTE], 3, "这句话呢？", QUOTE, history)
        self.assertEqual(result['pages'], [3])
        payload = ask.call_args.args[1]
        self.assertEqual(payload['selection'], QUOTE)
        self.assertEqual([t['question'] for t in payload['history']], ['2', '3'])
        self.assertTrue(all(len(t['answer']) <= 400 for t in payload['history']))

    def test_context_locates_specific_occurrence_in_long_page(self):
        text = "The lookup table was initialized. " * 150 + QUOTE + " A table was introduced." * 150
        with patch.object(qa.study, 'ask', return_value=response(1)) as ask:
            result = qa.answer("Study", [text], 1, "这个词在句中指什么？", "table", context=QUOTE)
        self.assertIn(QUOTE, ask.call_args.args[1]['excerpts'][0]['text'])
        self.assertEqual(QUOTE, ask.call_args.args[1]['selected_sentence'])
        self.assertEqual(result['evidence'], [dict(page=1, quote=QUOTE)])

    def test_corrected_selection_is_not_misattributed_to_pdf(self):
        with patch.object(qa.study, 'ask', return_value=response(1)):
            result = qa.answer("Study", ["OCR is garbled"], 1, "这句话呢？", QUOTE)
            self.assertEqual(result['evidence'], [dict(page=1, quote=QUOTE, selection=True)])
            original = QUOTE.replace(' the ', ' THE\n ')
            result = qa.answer("Study", [original], 1, "这句话呢？", QUOTE)
            self.assertEqual(result['evidence'], [dict(page=1, quote=original)])

    def test_reject_invalid_evidence_even_if_page_exists(self):
        for bad in [response(12, "This sentence is made up."), response(99), response(1)]:
            with patch.object(qa.study, 'ask', return_value=bad) as ask:
                with self.assertRaisesRegex(ValueError, "核实"):
                    qa.answer("Study", PAGES, 1, "消融实验是什么？")
                self.assertEqual(ask.call_count, 2)

    def test_handle_malformed_cached_response(self):
        with patch.object(qa.study, 'ask', side_effect=[dict(result='broken'), response(12)]):
            result = qa.answer("Study", PAGES, 5, "解释第 12 页")
        self.assertEqual(result["pages"], [12])

    def test_no_evidence(self):
        with patch.object(qa.study, 'ask', return_value=dict(result='{"answer":"证据不足","evidence":[]}')):
            self.assertEqual(qa.answer("Study", PAGES, 1, "未知问题")['pages'], [])

    def test_reject_empty_or_unreadable_input_locally(self):
        with patch.object(qa.study, 'ask') as ask:
            for page, q, sel in [(0, "Hi", ""), (1, "", ""), (1, "Hi", ""), (1, "Hi", "x" * 2401)]:
                with self.assertRaises(ValueError):
                    qa.answer("Study", [""], page, q, sel)
            ask.assert_not_called()


if __name__ == "__main__":
    unittest.main()
