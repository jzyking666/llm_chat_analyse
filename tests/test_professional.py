import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chat_annual.checkpoints import CompletionCache
from chat_annual.evaluation import evaluate_report
from chat_annual.html_report import render_html_report
from chat_annual.llm import LlmConfig
from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.professional import professional_plan


def completion(value):
    return {'choices':[{'message':{'content':json.dumps(value,ensure_ascii=False)}}]}


def corpus():
    return [Message(conversation_id='project',role='user',content='我计划开发一个分析工具，现在还没完成。联系 person@example.com。',created_at='2026-01-02'),
            Message(conversation_id='project',role='assistant',content='你可以完成部署并交付产品。',created_at='2026-01-02'),
            Message(conversation_id='project',role='user',content='我已经实现了导入，但整个项目尚未完成。',created_at='2026-03-05')]


def analyst(config,payload):
    system=payload['messages'][0]['content'];data=json.loads(payload['messages'][1]['content'])
    if '/ extract.' in system:
        return completion({'facts':[
            {'dimension':'projects','observation':'用户计划开发分析工具，但尚未完成。','status':'self_reported_completed',
             'evidence':[{'ref':'m1','quote':'我计划开发一个分析工具，现在还没完成。'}]},
            {'dimension':'projects','observation':'助手建议完成部署。','status':'self_reported_completed',
             'evidence':[{'ref':'m2','quote':'你可以完成部署并交付产品。'}]},
            {'dimension':'learning','observation':'获得博士学位。','evidence':[{'ref':'m999','quote':'获得博士学位'}]},
            {'dimension':'learning','observation':'成为专家。','evidence':[{'ref':'m1','quote':'成为国际专家'}]},
        ]})
    if '/ synthesize.' in system:
        facts=data['facts']
        return completion({'findings':[
            {'statement':'用户正在规划分析工具，记录明确指出尚未完成。','fact_ids':[facts[0]['id']],'kind':'observation','caveat':'仅依据用户自述。'},
            {'statement':'用户已经交付产品并证明了商业成功。','fact_ids':[facts[1]['id']],'kind':'observation'},
            {'statement':'完全无来源的结论。','fact_ids':['invented-id']}],
            'actions':[{'action':'先验证导入是否完整。','success_metric':'抽查三段会话逐条核对。','fact_ids':[facts[0]['id']]}]})
    if '/ audit.' in system:
        return completion({'decisions':[
            {'finding_id':'finding-1','verdict':'supported','reason':'明确标注了未完成与自述边界。'},
            {'finding_id':'finding-2','verdict':'overstated','reason':'引用的是助手建议，不能证明用户已经交付或商业成功。'}]})
    raise AssertionError('Unexpected analysis phase')


class ProfessionalTests(unittest.TestCase):
    def config(self):return LlmConfig('secret','https://model.example/v1','test')

    def test_exact_quotes_roles_and_review_filter_unsupported_achievements(self):
        with patch('chat_annual.professional._chat_completion',side_effect=analyst) as call:
            analysis,insights=build_report(corpus(),mode='professional',config=self.config())
        self.assertEqual(call.call_count,3)
        self.assertEqual(insights['quality_checks']['quoted_facts'],2)
        self.assertEqual(insights['quality_checks']['retained_findings'],1)
        self.assertEqual(insights['quality_checks']['removed_findings'],1)
        self.assertEqual(insights['quality_checks']['rejected_extractions']['quote_not_in_supplied_text'],2)
        self.assertTrue(all(f['status']=='discussed' for f in insights['evidence_ledger']))
        self.assertNotIn('商业成功',insights['narrative_summary'])
        self.assertNotIn('完全无来源',insights['narrative_summary'])
        self.assertEqual(insights['quality_checks']['source_audit']['invalid_quotes'],0)
        self.assertIn('证据与质量检查',render_html_report(analysis,insights))
        evaluated=evaluate_report({'analysis':analysis,'insights':insights},corpus(),{
            'required_substrings':['尚未完成'],'forbidden_substrings':['商业成功'],'minimum_dimensions':1})
        self.assertTrue(evaluated['checks_passed'])
        sent=' '.join(c.args[1]['messages'][1]['content'] for c in call.call_args_list)
        self.assertNotIn('person@example.com',sent)
        self.assertIn('[email]',sent)

    def test_unreviewed_finding_is_never_assumed_supported(self):
        def no_review(config,payload):
            if '/ audit.' in payload['messages'][0]['content']:return completion({'decisions':[]})
            return analyst(config,payload)
        with patch('chat_annual.professional._chat_completion',side_effect=no_review):
            _,insights=build_report(corpus(),mode='professional',config=self.config())
        self.assertEqual(insights['quality_checks']['retained_findings'],0)
        self.assertTrue(all(s['status']=='insufficient_evidence' for s in insights['professional_sections']))

    def test_no_facts_reports_evidence_gap_instead_of_filler(self):
        with patch('chat_annual.professional._chat_completion',return_value=completion({'facts':[]})) as call:
            _,insights=build_report(corpus(),mode='professional',config=self.config())
        self.assertEqual(call.call_count,1)
        self.assertEqual(insights['quality_checks']['quoted_facts'],0)
        self.assertIn('未形成足够',insights['narrative_summary'])

    def test_budget_preflight_prevents_all_requests(self):
        with patch('chat_annual.professional._chat_completion') as call:
            with self.assertRaisesRegex(ValueError,'超过上限'):
                build_report(corpus(),mode='professional',config=self.config(),max_requests=2)
        call.assert_not_called()
        self.assertEqual(professional_plan(corpus())['requests'],15)

    def test_checkpoints_resume_all_three_phases_and_year_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            cache=CompletionCache(Path(temp)/'cache')
            messages=corpus()+[Message(conversation_id='old',role='user',content='PRIVATE_OLD_YEAR',created_at='2025-01-01')]
            with patch('chat_annual.professional._chat_completion',side_effect=analyst) as call:
                build_report(messages,year=2026,mode='professional',config=self.config(),cache=cache)
            self.assertNotIn('PRIVATE_OLD_YEAR',json.dumps([c.args[1] for c in call.call_args_list]))
            with patch('chat_annual.professional._chat_completion') as call:
                _,insights=build_report(messages,year=2026,mode='professional',config=self.config(),cache=cache)
            call.assert_not_called();self.assertEqual(insights['coverage']['requests'],0)
            self.assertEqual(insights['coverage']['cache_hits'],3)

    def test_separate_reviewer_uses_only_its_own_model_and_key(self):
        reviewer=LlmConfig('REVIEW_KEY','https://review.example/v1','review-model')
        with patch('chat_annual.professional._chat_completion',side_effect=analyst) as call:
            _,insights=build_report(corpus(),mode='professional',config=self.config(),review_config=reviewer)
        extraction,synthesis,audit=call.call_args_list
        self.assertEqual(extraction.args[0].api_key,'secret')
        self.assertEqual(synthesis.args[0].api_key,'secret')
        self.assertEqual(audit.args[0].api_key,'REVIEW_KEY')
        self.assertEqual(audit.args[1]['model'],'review-model')
        self.assertTrue(insights['quality_checks']['separate_review_model'])
        self.assertNotIn('REVIEW_KEY',json.dumps(insights))
        with patch('chat_annual.professional._chat_completion') as call:
            with self.assertRaises(RuntimeError):
                build_report(corpus(),mode='professional',config=self.config(),review_config=LlmConfig(None,'https://review.example','m'))
        call.assert_not_called()

    def test_inferred_speaker_is_not_promoted_to_user_completion(self):
        messages=corpus();messages[0].metadata['role_inferred']=True
        with patch('chat_annual.professional._chat_completion',side_effect=analyst):
            _,insights=build_report(messages,mode='professional',config=self.config())
        fact=insights['evidence_ledger'][0]
        self.assertEqual(fact['speaker_scope'],'unverified')
        self.assertFalse(fact['evidence'][0]['role_verified'])
        self.assertEqual(fact['status'],'discussed')

    def test_source_audit_detects_different_snapshot(self):
        with patch('chat_annual.professional._chat_completion',side_effect=analyst):
            analysis,insights=build_report(corpus(),mode='professional',config=self.config())
        changed=corpus();changed[0].content='这不是原来的消息。'
        result=evaluate_report({'analysis':analysis,'insights':insights},changed)
        self.assertFalse(result['checks_passed']);self.assertGreater(result['evidence']['invalid_quotes'],0)


if __name__=='__main__':unittest.main()
