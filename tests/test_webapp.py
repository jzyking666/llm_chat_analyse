import base64
import json
import importlib.util
import re
import tempfile
import threading
import sys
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

    def test_runtime_reports_loaded_backend_and_retry_requires_live_failed_browser(self):
        runtime=self.get('/api/runtime')
        self.assertEqual(runtime['version'],'0.13.0')
        self.assertEqual(runtime['browser_history_protocol'],5)
        self.assertNotIn('credential',json.dumps(runtime))
        with patch('chat_annual.connections.open_browser_session') as login,patch(
            'chat_annual.connections.sync_history',side_effect=[RuntimeError('会话列表读取失败（状态码 7）'),([{'id':'retry-a'}],{})]):
            login.return_value.stopped.is_set.return_value=False
            connection=self.post('/api/connections',{'provider':'doubao','method':'browser'})
            try:
                for _ in range(100):
                    failed=self.get('/api/connections/'+connection['id'])
                    if failed['state']=='failed':break
                    time.sleep(.01)
                self.assertTrue(failed['can_retry']);login.return_value.close.assert_not_called()
                with self.assertRaises(urllib.error.HTTPError) as exc:
                    self.post('/api/connections/'+connection['id']+'/retry',{},token='wrong')
                self.assertEqual(exc.exception.code,403)
                self.post('/api/connections/'+connection['id']+'/retry',{})
                for _ in range(100):
                    state=self.get('/api/connections/'+connection['id'])
                    if state['state']!='connecting':break
                    time.sleep(.01)
                self.assertEqual(state['state'],'ready');login.assert_called_once()
            finally:self.post('/api/connections/'+connection['id']+'/disconnect',{})

    @unittest.skipUnless(importlib.util.find_spec('playwright'),'Optional Playwright dependency not installed')
    def test_browser_ui_detects_old_backend_and_retries_list_without_relogin(self):
        from playwright.sync_api import sync_playwright,expect
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.goto(self.base)
                expect(page.locator('#runtimeStatus')).to_have_text('服务版本 0.13.0')
                for provider in ['kimi','qwen','glm','wenxin','claude','gemini','grok']:
                    page.locator('#accountProvider').select_option(provider)
                    methods=page.locator('#connectMethod option').evaluate_all('nodes=>nodes.map(n=>n.value)')
                    self.assertEqual(methods,['browser','safari'] if provider=='gemini' and sys.platform=='darwin' else ['browser'])
                    self.assertNotIn('credential',methods)
                    if provider=='gemini':
                        expect(page.locator('#exportGuide')).to_have_attribute('href','https://takeout.google.com/')
                        expect(page.locator('#connectMethod')).to_have_value('safari' if sys.platform=='darwin' else 'browser')
                page.locator('#accountProvider').select_option('chatgpt')
                if sys.platform=='darwin':
                    expect(page.locator('#connectMethod')).to_have_value('safari')
                expect(page.locator('#chatgptLoginHelp')).to_be_visible()
                page.locator('#openFileImport').click()
                self.assertTrue(page.locator('#fileImportPanel').evaluate('(node)=>node.open'))
                page.locator('#accountProvider').select_option('doubao')
                expect(page.locator('#chatgptLoginHelp')).to_be_hidden()
                page.route('**/api/runtime',lambda route:route.fulfill(status=404,content_type='application/json',body='{}'))
                page.locator('#connectAccount').click()
                expect(page.locator('#status')).to_contain_text('后端服务需要重启')
                page.unroute('**/api/runtime')
                with patch('chat_annual.connections.open_browser_session') as login,patch(
                    'chat_annual.connections.sync_history',side_effect=[RuntimeError('会话列表读取失败（状态码 7）'),([{'id':'ui-a','title':'界面重试会话'}],{})]):
                    login.return_value.stopped.is_set.return_value=False
                    page.locator('#connectMethod').select_option('browser')
                    page.locator('#connectAccount').click()
                    expect(page.locator('#retryAccount')).to_be_visible()
                    expect(page.locator('#accountStatus')).to_contain_text('状态码 7')
                    login.return_value.close.assert_not_called()
                    page.locator('#retryAccount').click()
                    expect(page.locator('#conversationList')).to_contain_text('界面重试会话')
                    expect(page.locator('#retryAccount')).to_be_hidden()
                    login.assert_called_once()
                    page.locator('#disconnectAccount').click()
                    expect(page.locator('#accountStatus')).to_contain_text('已断开账号连接')
                    login.return_value.close.assert_called_once()
            finally:browser.close()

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

    @unittest.skipUnless(importlib.util.find_spec('playwright'),'Optional Playwright dependency not installed')
    def test_two_modes_and_standalone_reader(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={'width':390,'height':844}, has_touch=True)
                page.goto(self.base)
                self.assertEqual(page.locator('#mode option').count(), 2)
                page.locator('#mode').select_option('ai')
                expect(page.locator('#consent')).to_be_visible()
                page.locator('#mode').select_option('local')
                expect(page.locator('#api_key')).to_be_hidden()
                page.locator('#fileImportPanel summary').first.click()
                page.locator('#files').set_input_files('examples/demo_conversations.json')
                page.locator('#import').click()
                expect(page.locator('#analysisSource')).to_have_value('local')
                with page.expect_response(lambda r: r.url.endswith('/api/analysis-jobs')) as created:
                    page.locator('#analyze').click()
                job = created.value.json()['id']
                path = '/reports/'+job+'.html'
                with self.assertRaises(urllib.error.HTTPError) as exc:
                    self.opener.open(self.base+path)
                self.assertEqual(exc.exception.code,403)
                link = page.locator('#jobs a[href="'+path+'"]')
                link.click()
                expect(page.locator('h1')).to_be_visible()
                self.assertIn(path, page.url)
                self.assertEqual(page.locator('.slide:visible').count(), 1)
                page.locator('#next').click()
                expect(page.locator('#chapters')).to_have_value('2')
                page.keyboard.press('ArrowRight')
                expect(page.locator('#chapters')).to_have_value('3')
                page.reload()
                expect(page.locator('#chapters')).to_have_value('3')
                active = page.locator('.slide:visible')
                self.assertLessEqual(active.evaluate('(el)=>el.scrollWidth'), 390)
                active.get_by_text('看看依据',exact=True).click()
                expect(active.locator('details[open]')).to_be_visible()
                page.evaluate("""() => {
                  const main=document.querySelector('main');
                  for (const [type,x] of [['touchstart',280],['touchend',40]]) {
                    const event=new Event(type,{bubbles:true});
                    Object.assign(event,{touches:[{clientX:x,clientY:100}],changedTouches:[{clientX:x,clientY:102}]});
                    main.dispatchEvent(event);
                  }
                }""")
                expect(page.locator('#chapters')).to_have_value('4')
                page.keyboard.press('End')
                page.locator('#next').click()
                expect(page.locator('#chapters')).to_have_value('1')
                page.go_back()
                expect(page.locator('#mode')).to_be_visible()
            finally:
                browser.close()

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

    def test_bounded_web_job_plan_report_and_shared_cache(self):
        from test_ai_recap import finding
        with self.server.jobs.store_lock:
            from chat_annual.store import save_messages
            from chat_annual.models import Message
            save_messages([Message('one','user','先做离线验证'),Message('two','user','需要先验证价格')], self.store)
        plan=self.post('/api/plan',{'mode':'ai'})
        self.assertEqual((plan['requests'],plan['sampled_threads'],plan['output_limit']), (1,2,2400))
        answer=finding([{'ref':'m1','quote':'离线验证'},{'ref':'m2','quote':'验证价格'}])
        response={'choices':[{'message':{'content':json.dumps({'findings':[answer]})}}], 'usage':{'prompt_tokens':100,'completion_tokens':80}}
        with patch('chat_annual.ai_recap._chat_completion', return_value=response) as model:
            for expected in [1,0]:
                job=self.post('/api/analysis-jobs',{'mode':'ai','consent':True,'model':'offline-test',
                    'base_url':'https://example.invalid','api_key':'fake'})
                self.assertEqual(self.finish_job(job)['state'],'completed')
                result=self.get('/api/jobs/'+job['id']+'/result')
                self.assertEqual(result['report']['insights']['coverage']['requests'],expected)
                self.assertIn(answer['body'],result['html'])
                self.assertIn(answer['experiment'],result['html'])
                self.assertIn('实际请求 '+str(expected)+' 次',result['html'])
            local=self.post('/api/jobs/'+job['id']+'/rebuild-local',{})
            self.assertEqual(self.finish_job(local)['state'],'completed')
            regenerated=self.get('/api/jobs/'+local['id']+'/result')['report']
            self.assertEqual(regenerated['insights']['coverage']['mode'],'local')
            self.assertEqual(regenerated['analysis']['total_messages'],result['report']['analysis']['total_messages'])
            model.assert_called_once()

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

    def test_connect_select_analyze_only_selected_conversation(self):
        sessions=[{'id':'choose-a','title':'选择这一段'},{'id':'leave-b','title':'不读取这一段'}]
        with patch('chat_annual.connections.sync_history',return_value=(sessions,{
            'pagination_complete':False,'warnings':['列表不完整，可能遗漏较早记录。']})) as listing:
            connection=self.post('/api/connections',{'provider':'doubao','credential':'PRIVATE_ACCOUNT_COOKIE'})
            until=time.monotonic()+3
            state=connection
            while state['state']=='connecting' and time.monotonic()<until:
                time.sleep(.01);state=self.get('/api/connections/'+connection['id'])
        self.assertTrue(listing.call_args.kwargs['list_only'])
        self.assertEqual(state['state'],'ready')
        self.assertIn('列表不完整',state['message'])
        self.assertNotIn('PRIVATE_ACCOUNT_COOKIE',json.dumps(state))
        conv=Conversation(id='choose-a',platform='doubao',title='选择这一段');conv.add_message('user','只读取选中的内容')
        with patch('chat_annual.jobs.sync_history',return_value=([conv],{'messages':1})) as reading:
            job=self.post('/api/analysis-jobs',{'connection_id':connection['id'],'selected_ids':['choose-a'],'mode':'local'})
            self.assertEqual(self.finish_job(job)['state'],'completed')
        self.assertEqual(reading.call_args.kwargs['session_items'],[{'id':'choose-a','title':'选择这一段','updated_at':None,'created_at':None}])
        report=self.get('/api/jobs/'+job['id']+'/result')['report']
        self.assertEqual(report['analysis']['total_messages'],1)
        self.assertEqual(report['analysis']['total_conversations'],1)
        self.assertFalse(report['insights']['coverage']['listing_complete'])
        self.assertIn('未确认完整',report['insights']['coverage']['note'])
        self.assertIn('选择这一段',json.dumps(report,ensure_ascii=False))
        for selected in ([],['unknown-id']):
            with self.assertRaises(urllib.error.HTTPError):
                self.post('/api/analysis-jobs',{'connection_id':connection['id'],'selected_ids':selected,'mode':'local'})
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.get('/api/connections/'+connection['id'],token='bad')
        self.assertEqual(error.exception.code,403)
        self.post('/api/connections/'+connection['id']+'/disconnect',{})
        with self.assertRaises(urllib.error.HTTPError):self.get('/api/connections/'+connection['id'])
        self.assertNotIn('PRIVATE_ACCOUNT_COOKIE',''.join(p.read_text() for p in Path(self.temp.name).rglob('*.json')))

    def test_page_and_upload_analyze_download_payload(self):
        self.assertIn('你的对话放映室', self.page)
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
        for mode in ['ai', 'sample', 'full', 'professional']:
            with self.assertRaises(urllib.error.HTTPError) as exc:
                self.post('/api/analyze', {'mode': mode})
            self.assertEqual(exc.exception.code, 400)


if __name__ == '__main__':
    unittest.main()
