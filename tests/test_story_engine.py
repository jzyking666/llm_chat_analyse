import json
import unittest
from unittest.mock import patch

from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.story_engine import select_stories
from chat_annual.llm import LlmConfig


def user(text,day=None,cid='a',**kwargs):
    return Message(conversation_id=cid,role='user',content=text,created_at=day,title='测试项目',**kwargs)


class StoryEngineTests(unittest.TestCase):
    def test_decision_requires_both_named_comparison_and_explicit_choice(self):
        before = user('对比 SQLite 和 JSONL。','2025-01-01')
        after = user('这次先保留 JSONL。','2025-01-02')
        story = select_stories([after,before])[0]
        self.assertEqual(story['kind'],'decision')
        self.assertIn('JSONL',story['title'])
        self.assertEqual([r['ref'] for r in story['evidence']],['m2','m1'])
        for text in ['先保留 MySQL。','如果我选 JSONL 会怎样？','先保留 JSONL？']:
            stories = select_stories([before,user(text,'2025-01-02')])
            self.assertFalse(any(s['kind']=='decision' for s in stories))

    def test_keepsake_uses_distinct_threads_and_explicit_redacted_user_lines(self):
        messages = [user('联系 me@example.com。','2025-01-01'),user('这是同一段对话的另一句。'),
                    user('这是另一段独立对话。',cid='b'),user('这个角色其实不明确。',cid='c',metadata={'role_inferred':True})]
        _, insights = build_report(messages)
        lines = insights['editorial']['keepsake']
        self.assertEqual([line['ref'] for line in lines],['m1','m3'])
        self.assertNotIn('me@example.com',str(lines))
        self.assertTrue(all(line['ref'] in insights['evidence_index'] for line in lines))

    def test_summary_depends_on_recurrence_across_distinct_threads(self):
        from chat_annual.story_engine import recurring_intents
        messages=[user('对比两个方案。'),user('请推荐一个版本。'),user('比较各自的优缺点。')]
        self.assertEqual(recurring_intents(messages),[])
        messages.append(user('在另一个项目里也想对比两个方案。',cid='b'))
        signature=recurring_intents(messages)[0]
        self.assertEqual(signature['metric'],'2 / 2')
        self.assertEqual([e['ref'] for e in signature['evidence']],['m1','m4'])
        self.assertIn('4 次命中里有 3 次',signature['body'])
        messages[-1].metadata['role_inferred']=True
        self.assertEqual(recurring_intents(messages),[])

    def test_empty_model_output_does_not_generate_a_fake_personality_or_topic(self):
        from chat_annual.llm import normalize_llm_insights
        result=normalize_llm_insights({}, {'total_messages':5,'total_conversations':2,'top_terms':[('宇宙',10)]})
        self.assertEqual(result['themes'],[])
        self.assertEqual(result['achievements'],[])
        self.assertNotIn('宇宙',result['persona']['description'])
        self.assertIn('没有返回具体',result['narrative_summary'])
    def test_return_story_calculates_gap_and_keeps_both_sides(self):
        messages=[user('开始写 Python。','2026-01-01'),user('继续研究代码。','2026-01-02'),user('我回来了，继续修复。','2026-02-01')]
        stories=select_stories(messages)
        comeback=next(s for s in stories if s['kind']=='return')
        self.assertEqual(comeback['metric'],'30')
        self.assertEqual([e['ref'] for e in comeback['evidence']],['m2','m3'])
        self.assertIn('不能据此判断',comeback['caveat'])
        source_sets=[tuple(sorted(e['ref'] for e in s['evidence'])) for s in stories]
        self.assertEqual(len(source_sets),len(set(source_sets)))

    def test_small_sample_does_not_invent_habits_or_awards(self):
        stories=select_stories([user('你好')])
        self.assertEqual([s['kind'] for s in stories],['opening'])
        self.assertNotIn('人格',stories[0]['body'])
        self.assertEqual(select_stories([Message(conversation_id='a',role='assistant',content='你好')]),[])

    def test_unknown_dates_roles_and_platforms_are_not_merged(self):
        messages=[user('继续',platform='doubao'),user('继续',platform='deepseek'),user('继续',metadata={'role_inferred':True})]
        stories=select_stories(messages)
        self.assertFalse(any(s['kind'] in {'return','busy_day','deep_thread','phrase'} for s in stories))

    def test_tied_monthly_topics_do_not_become_a_pivot(self):
        messages=[user('编写代码，解释数学。','2026-01-01'),user('研究代码，学习数学。','2026-01-02'),
                  user('翻译写作。','2026-02-01'),user('润色文章。','2026-02-02')]
        self.assertFalse(any(s['kind']=='pivot' for s in select_stories(messages)))

    def test_content_is_redacted_and_html_is_escaped(self):
        from chat_annual.html_report import render_html_report
        analysis,insights=build_report([user('联系 private@example.com <script>bad()</script>')])
        self.assertNotIn('private@example.com',json.dumps(insights['editorial']))
        page=render_html_report(analysis,insights)
        self.assertNotIn('<script>bad()</script>',page)
        self.assertIn('看看依据',page)

    def test_only_reviewed_findings_are_promoted(self):
        from test_professional import analyst,corpus
        with patch('chat_annual.professional._chat_completion',side_effect=analyst):
            _,insights=build_report(corpus(),mode='professional',config=LlmConfig('key','https://model.example/v1','model'))
        findings=insights['editorial']['findings']
        self.assertEqual(len(findings),1)
        self.assertNotIn('商业成功',json.dumps(findings,ensure_ascii=False))

    def test_aggregate_request_does_not_send_local_stories_or_quotes(self):
        from test_professional import completion
        with patch('chat_annual.llm._chat_completion',return_value=completion({})) as call:
            _,insights=build_report([user('PRIVATE_STORY_SECRET')],mode='aggregate',config=LlmConfig('key','https://model.example/v1','model'))
        self.assertNotIn('PRIVATE_STORY_SECRET',json.dumps(call.call_args.args[1]))
        self.assertTrue(insights['editorial']['stories'])

    def test_full_analysis_preserves_scenes_and_rejects_invented_scene_sources(self):
        from test_professional import completion
        messages=[user('解释 Python 错误，先检查输入。','2026-01-01'),user('继续修复解析问题。','2026-01-02')]
        responses=[completion({'summary':'用户在排查导入问题。','evidence_refs':['m1'],
            'scenes':[{'subject':'导入调试','observation':'检查输入后继续修复解析','open_question':'解析是否正确？',
                       'evidence_refs':['m2']},{'subject':'伪造','evidence_refs':['m999']}]}),
            completion({'narrative_summary':'用户反复排查导入。','deep_dive':[
                {'name':'从输入走到解析','summary':'后续问题转向解析。','evidence_refs':['m2','m999']}],
                'evidence_refs':['m2','m999']})]
        with patch('chat_annual.deep_analysis._chat_completion',side_effect=responses) as call:
            _,insights=build_report(messages,mode='full',config=LlmConfig('key','https://model.example/v1','model'))
        final_input=json.loads(call.call_args.args[1]['messages'][1]['content'])
        self.assertEqual(final_input['archive_summaries'][0]['scenes'][0]['subject'],'导入调试')
        self.assertNotIn('伪造',json.dumps(final_input,ensure_ascii=False))
        self.assertEqual(insights['model_evidence_refs'],['m2'])
        self.assertEqual(insights['editorial']['findings'][0]['evidence'][0]['ref'],'m2')
        self.assertEqual(call.call_count,2)
