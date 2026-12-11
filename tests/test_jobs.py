import json
import tempfile
import time
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from chat_annual.analyzer import analyze_messages
from chat_annual.checkpoints import CompletionCache, AnalysisCancelled, atomic_json
from chat_annual.deep_analysis import generate_full_insights, full_analysis_plan
from chat_annual.jobs import JobManager
from chat_annual.llm import LlmConfig
from chat_annual.models import Message, Conversation
from chat_annual.site_reader import ConversationReadError, NOTE


def completion(raw):
    return {'choices':[{'message':{'content':json.dumps(raw)}}]}


class JobTests(unittest.TestCase):
    def config(self):
        return LlmConfig('DO_NOT_PERSIST_KEY','https://provider.example/v1','test')
    def messages(self):
        return [Message(conversation_id='c',role='user',content='学习 Python 并研究数据分析。'*6000)]
    def finish(self, manager, job):
        limit=time.monotonic()+5
        while time.monotonic()<limit:
            if not manager.active:
                return manager.get(job['id'])
            time.sleep(.01)
        self.fail('Job did not finish')

    def test_failed_full_analysis_resumes_without_repeating_paid_calls(self):
        messages=self.messages()
        plan=full_analysis_plan(messages,4000)
        responses=[completion({'summary':'学习与开发','evidence_refs':['m1']}),RuntimeError('temporary failure')]
        with tempfile.TemporaryDirectory() as temp:
            cache=CompletionCache(Path(temp)/'cache')
            with patch('chat_annual.deep_analysis._chat_completion',side_effect=responses) as first:
                with self.assertRaisesRegex(RuntimeError,'temporary'):
                    generate_full_insights(analyze_messages(messages),messages,self.config(),max_chars=4000,cache=cache)
            self.assertEqual(first.call_count,2)
            def answer(config,payload):
                if 'statistics' in payload['messages'][1]['content']:
                    return completion({'narrative_summary':'你在持续学习。','deep_dive':[], 'evidence_refs':['m1']})
                return completion({'summary':'学习与开发','evidence_refs':['m1']})
            with patch('chat_annual.deep_analysis._chat_completion',side_effect=answer) as second:
                result=generate_full_insights(analyze_messages(messages),messages,self.config(),max_chars=4000,cache=cache)
            self.assertEqual(result['coverage']['requests'], second.call_count)
            self.assertLess(second.call_count,plan['requests'])
            first_payload=first.call_args_list[0].args[1]
            self.assertNotIn(first_payload,[c.args[1] for c in second.call_args_list])
            self.assertNotIn('DO_NOT_PERSIST_KEY',''.join(p.read_text() for p in Path(temp).rglob('*.json')))
            with patch('chat_annual.deep_analysis._chat_completion') as third:
                generate_full_insights(analyze_messages(messages),messages,self.config(),max_chars=4000,cache=cache)
            third.assert_not_called()

    def test_background_local_job_is_durable(self):
        with tempfile.TemporaryDirectory() as temp:
            manager=JobManager(Path(temp)/'jobs',Path(temp)/'messages.jsonl')
            job=manager.create_analysis(self.messages(),{'mode':'local'},self.config())
            finished=self.finish(manager,job)
            self.assertEqual(finished['state'],'completed')
            self.assertIn('<!doctype html>',manager.result(job['id'])['html'])
            self.assertNotIn('DO_NOT_PERSIST_KEY',''.join(p.read_text() for p in Path(temp).rglob('*.json')))
            reopened=JobManager(Path(temp)/'jobs',Path(temp)/'messages.jsonl')
            self.assertEqual(reopened.get(job['id'])['state'],'completed')

    def test_restart_marks_interrupted_and_does_not_resume_without_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            job_id='a'*32
            atomic_json(Path(temp)/'jobs'/job_id/'job.json',{'id':job_id,'kind':'analysis','state':'running',
                'parameters':{'mode':'full','base_url':'https://provider.example/v1','model':'test'}})
            manager=JobManager(Path(temp)/'jobs',Path(temp)/'messages.jsonl')
            self.assertEqual(manager.get(job_id)['state'],'interrupted')
            with self.assertRaises(ValueError):
                manager.resume(job_id)
            with self.assertRaises(ValueError):
                manager.resume(job_id,config=LlmConfig('key','https://other.example','m'))

    def test_cancel_prevents_another_model_request(self):
        with tempfile.TemporaryDirectory() as temp:
            manager=JobManager(Path(temp)/'jobs',Path(temp)/'messages.jsonl')
            started=threading.Event(); release=threading.Event()
            def answer(*args):
                started.set();release.wait(3)
                return completion({'summary':'学习','evidence_refs':['m1']})
            with patch('chat_annual.deep_analysis._chat_completion',side_effect=answer) as call:
                job=manager.create_analysis(self.messages(),{'mode':'full','max_chars':4000},self.config())
                self.assertTrue(started.wait(2))
                manager.cancel(job['id']);release.set()
                finished=self.finish(manager,job)
            self.assertEqual(finished['state'],'cancelled')
            self.assertEqual(call.call_count,1)

    def test_review_credentials_are_not_serialized_and_resume_needs_original_reviewer(self):
        with tempfile.TemporaryDirectory() as temp:
            manager=JobManager(Path(temp)/'jobs',Path(temp)/'messages.jsonl')
            reviewer=LlmConfig('PRIVATE_REVIEW_KEY','https://review.example/v1','reviewer')
            with patch('chat_annual.jobs.build_report',side_effect=RuntimeError('failed')):
                job=manager.create_analysis(self.messages(),{'mode':'professional'},self.config(),review_config=reviewer)
                finished=self.finish(manager,job)
            self.assertEqual(finished['state'],'failed')
            self.assertEqual(finished['parameters']['reviewer']['model'],'reviewer')
            self.assertNotIn('PRIVATE_REVIEW_KEY',''.join(p.read_text() for p in Path(temp).rglob('*.json')))
            with self.assertRaises(ValueError):manager.resume(job['id'],config=self.config())

    def test_sync_failure_does_not_write_store_or_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            manager=JobManager(Path(temp)/'jobs',Path(temp)/'messages.jsonl')
            with patch('chat_annual.jobs.sync_history',side_effect=RuntimeError('invalid MY_COOKIE_SECRET')):
                job=manager.create_sync('doubao','MY_COOKIE_SECRET')
                finished=self.finish(manager,job)
            self.assertEqual(finished['state'],'failed')
            self.assertNotIn('MY_COOKIE_SECRET',json.dumps(finished))
            self.assertFalse((Path(temp)/'messages.jsonl').exists())
            self.assertNotIn('MY_COOKIE_SECRET',''.join(p.read_text() for p in Path(temp).rglob('*.json')))

    def test_web_selection_checkpoints_survive_login_loss_and_disclose_unread_threads(self):
        calls=[]
        class Reader:
            def read(self, sessions, check, progress):
                cid=sessions[0]['id']
                calls.append(cid)
                if cid=='b' and calls.count('b')==1:
                    raise RuntimeError('请完成官网验证')
                if cid=='c':
                    raise ConversationReadError('无法确认所选正文')
                conversation=Conversation(id=cid,platform='qwen',title=cid)
                conversation.add_message('user','帮我核对这个例子。')
                return [conversation], {'warnings':[NOTE,'仅有用户提问']}
        with tempfile.TemporaryDirectory() as temp:
            manager=JobManager(Path(temp)/'jobs',Path(temp)/'store')
            reader=Reader()
            source={'provider':'qwen','credential':'','visible_only':True,'transport':reader,
                    'sessions':[{'id':x,'title':x} for x in 'abc']}
            job=manager.create_account_analysis(source,{'mode':'local'},LlmConfig())
            failed=self.finish(manager,job)
            self.assertEqual(failed['state'],'failed')
            self.assertEqual([s['id'] for s in manager.pending_sessions(job['id'],source)],['b','c'])
            self.assertFalse((manager.path(job['id'])/'input.jsonl').exists())
            manager.resume(job['id'],transport=reader)
            finished=self.finish(manager,job)
            self.assertEqual(finished['state'],'completed',finished['message'])
            self.assertEqual(calls,['a','b','b','c'])
            result=manager.result(job['id'])
            read=result['report']['insights']['coverage']['account_read']
            self.assertEqual((read['read'],read['selected']),(2,3))
            self.assertEqual([r['id'] for r in read['unread']],['c'])
            self.assertEqual([r['id'] for r in read['warnings']],['a','b'])
            self.assertEqual(result['report']['analysis']['total_messages'],2)
            self.assertIn('无法确认所选正文',result['markdown'])
            self.assertIn('无法确认所选正文',result['html'])
            self.assertEqual(list((manager.path(job['id'])/'threads').glob('*.json')),[])
            copy=self.finish(manager,manager.rebuild_local(job['id']))
            self.assertEqual(copy['state'],'completed',copy['message'])
            self.assertEqual(manager.result(copy['id'])['report']['insights']['coverage']['account_read'],read)
            self.assertEqual(calls,['a','b','b','c'])

    def test_wholly_unread_selection_does_not_call_model_or_create_report(self):
        class Reader:
            def read(self,*args):
                raise ConversationReadError('无法确认用户角色')
        with tempfile.TemporaryDirectory() as temp, patch('chat_annual.jobs.build_report') as build:
            manager=JobManager(Path(temp)/'jobs',Path(temp)/'store')
            job=manager.create_account_analysis({'provider':'kimi','visible_only':True,
                'transport':Reader(),'credential':'','sessions':[{'id':'x','title':'x'}]},
                {'mode':'ai'},self.config())
            finished=self.finish(manager,job)
            self.assertEqual(finished['state'],'failed')
            self.assertIn('均未读到正文',finished['message'])
            self.assertFalse((manager.path(job['id'])/'input.jsonl').exists())
            build.assert_not_called()


if __name__=='__main__':
    unittest.main()
