import importlib.util
import json
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qsl

from chat_annual.browser_login import BrowserHistorySession, captured_login, login_rejection
from chat_annual.sync.providers import sync_history, SyncOptions


class LoginRecognitionTests(unittest.TestCase):
    def test_google_rejected_login_has_supported_fallback(self):
        message=login_rejection('chatgpt','https://accounts.google.com/v3/signin/rejected?client_id=SECRET')
        self.assertIn('Safari',message);self.assertIn('ZIP',message);self.assertNotIn('SECRET',message)
        self.assertIsNone(login_rejection('chatgpt','https://accounts.google.com/v3/signin/identifier'))
        self.assertIsNone(login_rejection('chatgpt','https://accounts.google.com.evil.example/v3/signin/rejected'))
    def payload(self):
        return {'status_code':0,'downlink_body':{'pull_recent_conv_chain_downlink_body':{'cells':[],'has_more':False}}}
    def test_anonymous_device_cookie_is_not_login_even_for_valid_empty_history(self):
        for cookie in ['ttwid=guest; web_id=device','sessionid=; ttwid=guest','other_sessionid=fake']:
            self.assertIsNone(captured_login('doubao','https://www.doubao.com/im/chain/recent_conv',200,
                                             {'Cookie':cookie},self.payload()))
        self.assertIsNotNone(captured_login('doubao','https://www.doubao.com/im/chain/recent_conv',200,
                                             {'Cookie':'sessionid=logged-in'},self.payload()))
    def test_business_error_is_not_login_despite_http_200(self):
        payload=self.payload();payload['status_code']=7
        self.assertIsNone(captured_login('doubao','https://www.doubao.com/im/chain/recent_conv',200,
                                         {'Cookie':'sessionid=logged-in'},payload))
    def test_browser_fetch_requires_fixed_origin_and_read_only_path(self):
        fake=object.__new__(BrowserHistorySession);fake.provider='doubao';fake.request_timeout=1
        page=type('Page',(),{'url':'https://evil.example/'})()
        with self.assertRaisesRegex(RuntimeError,'离开'):fake._fetch(page,'/im/chain/single',{}, {}, {}, {})
        with self.assertRaises(ValueError):fake._fetch(page,'/im/conversation/delete',{}, {}, {}, {})

    def test_error_reports_numeric_code_and_stage_without_provider_text(self):
        fake=object.__new__(BrowserHistorySession);fake.provider='doubao';fake.request_timeout=1
        class Page:
            url='https://www.doubao.com/chat/'
            def evaluate(self,*args):return {'status':200,'payload':{'status_code':7,'message':'PRIVATE_TOKEN'}}
        with self.assertRaisesRegex(RuntimeError,'会话正文.*状态码 7') as error:
            fake._fetch(Page(),'/im/chain/single',{}, {}, {}, {})
        self.assertNotIn('PRIVATE_TOKEN',str(error.exception))


@unittest.skipUnless(importlib.util.find_spec('playwright'), 'Optional Playwright dependency not installed')
class BrowserContextIntegrationTests(unittest.TestCase):
    def test_guest_stays_open_then_login_list_and_selected_read_share_browser(self):
        calls=[];guest_seen=threading.Event();login_seen=threading.Event();logged_pages=[];single_reads=[]
        website_query={'aid':'497858','device_platform':'web','version_code':'20800','web_tab_id':'private-tab',
                       'future_site_parameter':'required','blank':''}
        def prepare(session,browser):
            context=browser.new_context()
            context.add_cookies([{'name':'ttwid','value':'guest','url':'https://www.doubao.com'}])
            def respond(route):
                path=route.request.url.split('?')[0].removeprefix('https://www.doubao.com')
                headers=route.request.all_headers();calls.append((path,headers.get('cookie',''),threading.get_ident()))
                if path=='/chat/':
                    route.fulfill(content_type='text/html',body='''<!doctype html><script>
                    const body=JSON.stringify({cmd:3200,site_envelope:'retain-me',uplink_body:{
                     pull_recent_conv_chain_uplink_body:{conv_version:0,option:{future_option:true}}}});
                    const url='/im/chain/recent_conv?aid=497858&device_platform=web&version_code=20800&web_tab_id=private-tab&future_site_parameter=required&blank=';
                    const headers={'x-doubao-client':'official-client','Content-Type':'application/json; encoding=utf-8'};
                    async function run(){await fetch(url,{method:'POST',body,headers});
                     setTimeout(async()=>{await fetch('/test-login');await fetch(url,{method:'POST',body,headers})},900)}
                    run();</script>''')
                elif path=='/test-login':
                    login_seen.set();route.fulfill(headers={'Set-Cookie':'sessionid=synthetic-login; Secure; Path=/'},body='ok')
                elif path=='/im/chain/recent_conv':
                    if headers.get('content-type')!='application/json; encoding=utf-8':
                        route.fulfill(content_type='application/json',body='{"status_code":712012002,"status_desc":"不支持编码类型"}');return
                    logged='sessionid=synthetic-login' in headers.get('cookie','')
                    if not logged:guest_seen.set()
                    params=dict(parse_qsl(urlsplit(route.request.url).query,keep_blank_values=True))
                    body=route.request.post_data_json
                    cursor=body['uplink_body']['pull_recent_conv_chain_uplink_body']['conv_version']
                    if logged:logged_pages.append(cursor)
                    if params!=website_query or headers.get('x-doubao-client')!='official-client' or body.get('site_envelope')!='retain-me' or not body['uplink_body']['pull_recent_conv_chain_uplink_body']['option'].get('future_option'):
                        route.fulfill(content_type='application/json',body='{"status_code":7}');return
                    payload={'status_code':0,'downlink_body':{'pull_recent_conv_chain_downlink_body':{
                        'cells':[{'conversation':{'conversation_id':'a' if cursor==0 else 'b','name':'浏览器会话'}}] if logged else [],
                        'has_more':logged and cursor==0,'next_conv_version':77}}}
                    route.fulfill(content_type='application/json',body=json.dumps(payload))
                elif path=='/im/chain/single':
                    if headers.get('content-type')!='application/json; encoding=utf-8':
                        route.fulfill(content_type='application/json',body='{"status_code":712012002,"status_desc":"不支持编码类型"}');return
                    assert 'sessionid=synthetic-login' in headers.get('cookie','')
                    params=dict(parse_qsl(urlsplit(route.request.url).query,keep_blank_values=True))
                    assert params==website_query
                    assert headers.get('x-doubao-client')=='official-client'
                    single_reads.append(route.request.post_data_json)
                    if len(single_reads)==1:
                        route.fulfill(content_type='application/json',body='{"status_code":7}');return
                    route.fulfill(content_type='application/json',body=json.dumps({'status_code':0,'downlink_body':{
                        'pull_singe_chain_downlink_body':{'messages':[{'message_id':'m1','user_type':1,
                            'index_in_conv':1,'content':'{"text":"所选会话的正文"}'}],'has_more':False}}}))
                else:route.fulfill(status=404,body='not found')
            context.route('**/*',respond)
            return context
        session=None
        with patch.object(BrowserHistorySession,'_new_context',prepare):
            try:
                session=BrowserHistorySession('doubao',headless=True,login_timeout=8,request_timeout=3)
                self.assertTrue(guest_seen.wait(8),session.error)
                self.assertFalse(session.ready.is_set(),'Anonymous empty list must not close or authenticate the window')
                session.wait_ready()
                self.assertTrue(login_seen.is_set())
                self.assertFalse(session.stopped.is_set())
                sessions,_=sync_history('doubao','',transport=session,list_only=True,options=SyncOptions(request_interval=0))
                self.assertEqual([s['id'] for s in sessions],['a','b'])
                self.assertEqual(logged_pages,[0,77],'Reuse the website first page, then advance the cursor')
                with self.assertRaisesRegex(RuntimeError,'会话正文.*状态码 7'):
                    sync_history('doubao','',transport=session,session_items=sessions[:1],options=SyncOptions(request_interval=0))
                self.assertFalse(session.stopped.is_set(),'Business errors must preserve the logged-in browser')
                convs,_=sync_history('doubao','',transport=session,session_items=sessions[:1],options=SyncOptions(request_interval=0))
                self.assertEqual(convs[0].messages[0].content,'所选会话的正文')
                self.assertEqual(convs[0].title,'浏览器会话')
                self.assertTrue(session.thread.is_alive())
                self.assertEqual(len({tid for path,cookie,tid in calls}),1,'All browser operations must stay on the owner thread')
            finally:
                if session:
                    session.close();session.thread.join(5)
            self.assertFalse(session.thread.is_alive())


if __name__=='__main__':unittest.main()
