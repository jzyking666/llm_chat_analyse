import json
import unittest
from unittest.mock import patch
from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.html_report import render_html_report
from chat_annual.report import render_markdown_report


class AnnualRecapTests(unittest.TestCase):
    def corpus(self):
        return [Message(conversation_id='a',platform='deepseek',role='user',content='解释 Python 代码为什么报错？',created_at='2026-01-01',title='<script>项目</script>'),
            Message(conversation_id='a',platform='deepseek',role='assistant',content='你已成功毕业并开公司。'),
            Message(conversation_id='a',platform='deepseek',role='user',content='继续修复 Python 错误，给我详细解释。',created_at='2026-01-02'),
            Message(conversation_id='b',role='user',content='翻译这篇文章，润色写作。',created_at='2026-02-01'),
            Message(conversation_id='x',role='user',content='我已经毕业',metadata={'role_inferred':True})]

    def test_recap_links_user_evidence_and_tracks_changes_without_network(self):
        messages=self.corpus()
        with patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network')):
            analysis,insights=build_report(messages)
        recap=insights['annual_recap']
        self.assertEqual(recap['eligible_user_messages'],3)
        self.assertEqual(recap['revisited'][0]['days'],2)
        self.assertEqual(len(recap['shifts']),1)
        self.assertNotIn('毕业',json.dumps(recap,ensure_ascii=False))
        for ref in insights['evidence_refs']:
            self.assertEqual(messages[int(ref[1:])-1].role,'user')
            self.assertIn(ref,insights['evidence_index'])
        rendered=render_html_report(analysis,insights)
        self.assertIn('如果由你自己写片尾词',rendered)
        self.assertNotIn('<script>项目</script>',rendered)
        self.assertIn('值得回看的对话时刻',render_markdown_report(analysis,llm_insights=insights))

    def test_undated_assistant_only_and_substring_do_not_create_personal_facts(self):
        for messages in ([Message(conversation_id='a',role='assistant',content='你是编程大师')],
                         [Message(conversation_id='a',role='user',content='capital city')]):
            analysis,insights=build_report(messages)
            self.assertEqual(insights['annual_recap']['timeline'],[])
            report = render_html_report(analysis, insights)
            self.assertIn('发言构成', report)
            self.assertIn('按收录的消息角色绘制', report)
            self.assertEqual(insights['annual_recap']['shifts'],[])
            self.assertNotIn('大师',json.dumps(insights,ensure_ascii=False))
            self.assertEqual(analysis['topic_categories'],[] if messages[0].role=='assistant' else [('其他 / 未识别',1)])

    def test_snippets_are_redacted_and_references_remain_exact(self):
        _,insights=build_report([Message(conversation_id='a',role='user',content='写作联系 me@example.com')])
        self.assertNotIn('me@example.com',json.dumps(insights,ensure_ascii=False))
        self.assertEqual(insights['evidence_index']['m1']['conversation_id'],'a')
