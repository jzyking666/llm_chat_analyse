import base64
import json
import re
import tempfile
import threading
import time
from unittest.mock import patch
from chat_annual.models import Conversation
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from chat_annual.webapp import make_server


class WebAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.store = Path(cls.temp.name)/'messages.jsonl'
        cls.server = make_server(cls.store, 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        cls.page = cls.opener.open(cls.base).read().decode()
        cls.token = re.search("const sessionToken='([^']+)'", cls.page).group(1)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def post(self, path, value, token=None, origin=None):
        headers = {'Content-Type': 'application/json', 'X-Session-Token': token or self.token}
        if origin:
            headers['Origin'] = origin
        request = urllib.request.Request(self.base+path, data=json.dumps(value).encode(), headers=headers)
        return json.loads(self.opener.open(request).read())

    def get(self, path, token=None):
        request = urllib.request.Request(self.base+path, headers={'X-Session-Token': token or self.token})
        return json.loads(self.opener.open(request).read())

    def finish_job(self, job):
        until=time.monotonic()+5
        while time.monotonic()<until:
            value=self.get('/api/jobs/'+job['id'])
            if value['state'] in {'completed','failed','cancelled'} and not self.server.jobs.active:
                return value
            time.sleep(.02)
        self.fail('Background job did not finish')

    def test_async_analysis_and_result_survive_a_new_request(self):
        content=Path('examples/sample_conversations.json').read_bytes()
        self.post('/api/import',{'files':[{'name':'sample.json','data':base64.b64encode(content).decode()}]})
        job=self.post('/api/analysis-jobs',{'mode':'local','api_key':'NEVER_PERSIST_THIS_KEY'})
        self.assertEqual(self.finish_job(job)['state'],'completed')
        result=self.get('/api/jobs/'+job['id']+'/result')
        self.assertEqual(result['report']['analysis']['total_messages'],6)
        jobs=self.get('/api/jobs')['jobs']
        self.assertIn(job['id'],[j['id'] for j in jobs])
        self.assertNotIn('NEVER_PERSIST_THIS_KEY',json.dumps(jobs))
        with self.assertRaises(urllib.error.HTTPError) as exc:
            self.get('/api/jobs',token='bad')
        self.assertEqual(exc.exception.code,403)
        self.assertIn('pollJobs',self.opener.open(self.base+'/app.js').read().decode())

    def test_async_sync_commits_messages_without_saving_credentials(self):
        conv=Conversation(id='synced',platform='deepseek')
        conv.add_message('user','测试网页同步')
        summary={'provider':'deepseek','messages':1,'conversations':1,'warnings':['实验性同步']}
        with patch('chat_annual.jobs.sync_history',return_value=([conv],summary)) as call:
            job=self.post('/api/sync',{'provider':'deepseek','credential':'PRIVATE_WEB_TOKEN'})
            self.assertEqual(self.finish_job(job)['state'],'completed')
        self.assertEqual(call.call_args.args[:2],('deepseek','PRIVATE_WEB_TOKEN'))
        result=self.get('/api/jobs/'+job['id']+'/result')
        self.assertEqual(result['sync']['messages'],1)
        self.assertNotIn('PRIVATE_WEB_TOKEN', ''.join(p.read_text() for p in Path(self.temp.name).rglob('*.json')))

    def test_platform_catalog_capture_bundle_and_mapped_import(self):
        catalog=self.get('/api/platforms')['platforms']
        self.assertGreaterEqual(len(catalog),30)
        self.assertIn('gemini',[p['id'] for p in catalog])
        raw=self.opener.open(self.base+'/browser-extension.zip').read()
        self.assertTrue(raw.startswith(b'PK'))
        content=json.dumps({'data':[{'id':'mapped','turns':[{'who':'me','text':'测试字段映射'}]}]}).encode()
        result=self.post('/api/import',{'files':[{'name':'custom.json','data':base64.b64encode(content).decode()}],
            'mapping':{'platform':'custom','conversations':'data','conversation_id':'id','messages':'turns','role':'who','content':'text','role_map':{'me':'user'}}})
        self.assertGreater(result['messages'],0)
        plan=self.post('/api/plan',{'mode':'professional'})
        self.assertGreaterEqual(plan['requests'],15)

    def test_professional_background_report_with_source_evidence_and_reviewer(self):
        from test_professional import analyst
        content=Path('examples/sample_conversations.json').read_bytes()
        # Use a separate job snapshot; factual extraction is scripted against these explicit messages.
        from test_professional import corpus
        self.server.jobs.store_lock.acquire()
        try:
            from chat_annual.store import save_messages
            save_messages(corpus(),self.store)
        finally:
            self.server.jobs.store_lock.release()
        reviewer={'base_url':'https://review.example/v1','model':'reviewer','api_key':'PRIVATE_REVIEW_KEY'}
        with patch('chat_annual.professional._chat_completion',side_effect=analyst):
            job=self.post('/api/analysis-jobs',{'mode':'professional','consent':True,
                'base_url':'https://model.example/v1','model':'analyst','api_key':'PRIVATE_ANALYSIS_KEY','reviewer':reviewer})
            self.assertEqual(self.finish_job(job)['state'],'completed')
        result=self.get('/api/jobs/'+job['id']+'/result')
        self.assertEqual(result['report']['insights']['quality_checks']['retained_findings'],1)
        evidence=self.get('/api/jobs/'+job['id']+'/evidence/m1')
        self.assertIn('计划开发',evidence['message']['content'])
        metadata=json.dumps(self.get('/api/jobs'))
        self.assertNotIn('PRIVATE_REVIEW_KEY',metadata);self.assertNotIn('PRIVATE_ANALYSIS_KEY',metadata)

    def test_page_and_upload_analyze_download_payload(self):
        self.assertIn('每一次提问', self.page)
        content = Path('examples/sample_conversations.json').read_bytes()
        payload = {'files': [{'name': 'sample.json', 'data': base64.b64encode(content).decode()}]}
        self.assertGreaterEqual(self.post('/api/import', payload)['messages'], 6)
        self.assertGreaterEqual(self.post('/api/import', payload)['messages'], 6)
        result = self.post('/api/analyze', {'mode': 'local'})
        self.assertIn('<!doctype html>', result['html'])
        self.assertIn('# Chat Annual', result['markdown'])
        self.assertGreaterEqual(result['report']['analysis']['total_messages'], 6)
        self.assertNotIn('fonts.googleapis.com', result['html'])
        self.assertGreaterEqual(self.post('/api/plan', {})['messages'], 6)

    def test_cross_origin_and_missing_token_are_rejected(self):
        for token, origin in [('wrong', None), (self.token, 'https://other.example')]:
            with self.assertRaises(urllib.error.HTTPError) as exc:
                self.post('/api/import', {}, token, origin)
            self.assertEqual(exc.exception.code, 403)

    def test_bad_import_keeps_existing_store(self):
        before = self.store.read_bytes() if self.store.exists() else None
        with self.assertRaises(urllib.error.HTTPError):
            self.post('/api/import', {'files':[{'name':'bad.zip','data':base64.b64encode(b'bad').decode()}]})
        self.assertEqual(self.store.read_bytes() if self.store.exists() else None, before)

    def test_content_sharing_requires_consent(self):
        for mode in ['sample', 'full', 'professional']:
            with self.assertRaises(urllib.error.HTTPError) as exc:
                self.post('/api/analyze', {'mode': mode})
            self.assertEqual(exc.exception.code, 400)


if __name__ == '__main__':
    unittest.main()
