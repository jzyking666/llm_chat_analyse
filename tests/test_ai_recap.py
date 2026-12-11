import json
import tempfile
import unittest
from unittest.mock import patch

from chat_annual.ai_recap import ai_plan, checked_findings, prepare
from chat_annual.checkpoints import CompletionCache
from chat_annual.llm import LlmConfig
from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.professional import professional_plan


def fifty_threads():
    result = []
    for i in range(50):
        for j in range(3):
            date = f'2025-{i % 12 + 1:02}-{j + 1:02}'
            result.extend([
                Message(str(i), 'user', f'第{i}个方案，第{j}轮。先验证离线可用，再比较价格。' + '保留原始记录，方便回头检查。' * 6, created_at=date),
                Message(str(i), 'assistant', '助手专用标记。' + '这里展开若干个备选方案。' * 70, created_at=date)])
    return result


def finding(evidence, lens='pattern'):
    return {'lens':lens, 'headline':'选择前先验一次', 'body':'两次选择都要求先检查，再比价格。',
            'boundary':'两个样本都关乎离线使用。', 'experiment':'下次选择时先记录离线测试结果，再看价格是否改变决定。',
            'evidence':evidence}


class TestAIRecap(unittest.TestCase):
    def setUp(self):
        self.config = LlmConfig('fake', 'https://provider.invalid/v1', 'model')

    def test_fifty_threads_bounded_calls_and_reuse(self):
        messages = fifty_threads()
        plan = ai_plan(messages)
        self.assertEqual(plan['sampled_threads'], 50)
        self.assertLessEqual(plan['input_chars'], 12000)
        self.assertGreater(professional_plan(messages)['requests'], 15)
        def model(cfg, payload):
            self.assertEqual(payload['max_tokens'], 2400)
            self.assertEqual(sum(len(m['content']) for m in payload['messages']),plan['input_chars'])
            self.assertNotIn('助手专用标记', payload['messages'][1]['content'])
            rows = [json.loads(line) for line in payload['messages'][1]['content'].splitlines()[1:]]
            citations = [{'ref':r['ref'],'quote':'先验证离线可用'} for r in rows[:2]]
            value = {'findings':[finding(citations), finding([{'ref':'m1','quote':'并不存在的总结'}])]}
            return {'choices':[{'message':{'content':json.dumps(value)}}], 'usage':{'prompt_tokens':321,'completion_tokens':123}}
        with tempfile.TemporaryDirectory() as tmp, patch('chat_annual.ai_recap._chat_completion', side_effect=model) as request:
            kwargs = dict(mode='ai', config=self.config, cache=CompletionCache(tmp))
            _, first = build_report(messages, **kwargs)
            _, replay = build_report(messages, **kwargs)
            self.assertEqual(request.call_count, 1)
            self.assertEqual(len(first['editorial']['findings']), 1)
            self.assertEqual(first['coverage']['usage']['completion_tokens'],123)
            self.assertEqual(replay['coverage']['requests'],0)
            self.assertEqual(replay['coverage']['usage'],{})
            self.assertEqual(first['model_evidence_refs'], replay['model_evidence_refs'])

    def test_unsupported_scope_quote_and_speaker(self):
        messages = [Message('a','user','先确认离线可用'), Message('a','user','先测价格是否超标'),
                    Message('b','user','没有标记角色的导入内容',metadata={'role_inferred':True})]
        _, rows, _ = prepare(messages)
        self.assertNotIn('m3',rows)
        citations=[{'ref':ref,'quote':r['text']} for ref,r in rows.items()]
        self.assertFalse(checked_findings([finding(citations),finding(citations,'change')], rows,messages))
        self.assertEqual(len(checked_findings([finding(citations,'episode')],rows,messages)),1)
        with patch('chat_annual.ai_recap._chat_completion') as network:
            _, result = build_report(messages[-1:],mode='ai',config=self.config)
            self.assertEqual(result['coverage']['requests'],0)
            network.assert_not_called()

    def test_deepseek_truncation_preserves_usage_without_retry(self):
        from chat_annual.model_transport import normalize_model_response
        self.config.base_url = 'https://api.deepseek.com'
        def truncated(cfg, payload):
            self.assertEqual(payload['thinking'], {'type':'disabled'})
            return normalize_model_response(cfg, {'choices':[{'finish_reason':'length'}], 'usage':{'completion_tokens':91}})
        with patch('chat_annual.ai_recap._chat_completion',side_effect=truncated) as call:
            _, result=build_report([Message('a','user','一个具体问题')],mode='ai',config=self.config)
            call.assert_called_once()
            self.assertIn('截断', result['narrative_summary'])
            self.assertEqual(result['coverage']['usage']['completion_tokens'],91)

    def test_inadequate_answer_has_no_second_charge(self):
        response={'choices':[{'message':{'content':'malformed'}}], 'usage':{'completion_tokens':95}}
        with patch('chat_annual.ai_recap._chat_completion',return_value=response) as call:
            _, result=build_report([Message('a','user','看看这条消息')],mode='ai',config=self.config)
            call.assert_called_once()
            self.assertEqual(result['editorial']['findings'],[])
            self.assertEqual(result['coverage']['usage']['completion_tokens'],95)
