import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from chat_annual.connections import AccountConnections
from chat_annual.jobs import JobManager
from chat_annual.llm import LlmConfig
from chat_annual.models import Conversation
from chat_annual.site_reader import WaitingForVerification
from chat_annual.browser_login import captured_login
from chat_annual.sync.providers import sync_history, SyncOptions


class ConnectionTests(unittest.TestCase):
    def wait(self,manager,cid):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            item=manager.status(cid)
            if item['state']!='connecting':return item
            time.sleep(.01)
        self.fail('connection did not finish')

    def test_list_only_never_reads_message_history(self):
        class Transport:
            def __init__(self):self.paths=[]
            def request(self,path,**kw):
                self.paths.append(path)
                return {'downlink_body':{'pull_recent_conv_chain_downlink_body':{'has_more':False,'cells':[
                    {'conversation':{'conversation_id':'a','name':'选我'}},
                    {'conversation':{'conversation_id':'b','name':'不要读取'}}]}}}
        transport=Transport()
        sessions,summary=sync_history('doubao','cookie',transport=transport,list_only=True,options=SyncOptions(request_interval=0))
        self.assertEqual([s['id'] for s in sessions],['a','b'])
        self.assertEqual(transport.paths,['/im/chain/recent_conv'])

    def test_verification_pauses_until_user_requests_the_same_window_again(self):
        manager=AccountConnections()
        try:
            with patch('chat_annual.connections.open_website') as opened:
                reader=opened.return_value
                reader.stopped.is_set.return_value=False
                reader.list.side_effect=[WaitingForVerification('请手动完成访问验证。'),
                                         ([{'id':'one','title':'已登录后的会话'}],{})]
                cid=manager.connect('glm',method='browser')['id']
                waiting=self.wait(manager,cid)
                self.assertEqual(waiting['state'],'awaiting_verification')
                self.assertTrue(waiting['can_retry'])
                self.assertEqual(reader.list.call_count,1)
                with self.assertRaises(ValueError): manager.selected(cid,['one'])
                manager.retry(cid)
                self.assertEqual(self.wait(manager,cid)['state'],'ready')
                self.assertEqual(opened.call_count,1)
                self.assertEqual(manager.selected(cid,['one'])['provider'],'glm')
        finally:
            manager.close()

    def test_incomplete_listing_is_selectable_with_visible_warning(self):
        manager=AccountConnections()
        try:
            with patch('chat_annual.connections.sync_history',return_value=([{'id':'a','title':'已读取'}],
                {'pagination_complete':False,'warnings':['列表不完整，可能遗漏较早记录。']})):
                connection=manager.connect('deepseek','PRIVATE_TOKEN')
                state=self.wait(manager,connection['id'])
            self.assertEqual(state['state'],'ready');self.assertFalse(state['listing_complete'])
            self.assertIn('列表不完整',state['message'])
            self.assertFalse(manager.selected(connection['id'],['a'])['listing_complete'])
        finally:manager.close()

    def test_connection_retains_credential_only_in_memory_and_restricts_selection(self):
        manager=AccountConnections()
        with patch('chat_annual.connections.sync_history',return_value=([
            {'id':'a','title':'标题','private_profile':'SHOULD_NOT_RETURN'}, {'id':'b','title':'其他'}],{})) as call:
            connection=manager.connect('doubao','sessionid=PRIVATE_COOKIE')
            state=self.wait(manager,connection['id'])
        self.assertTrue(call.call_args.kwargs['list_only'])
        self.assertEqual(state['state'],'ready')
        self.assertNotIn('PRIVATE_COOKIE',json.dumps(state))
        self.assertNotIn('SHOULD_NOT_RETURN',json.dumps(state))
        selected=manager.selected(connection['id'],['a'])
        self.assertEqual(selected['credential'],'sessionid=PRIVATE_COOKIE')
        self.assertEqual([s['id'] for s in selected['sessions']],['a'])
        with self.assertRaises(ValueError):manager.selected(connection['id'],['not-listed'])
        with self.assertRaises(ValueError):manager.selected(connection['id'],[])
        manager.disconnect(connection['id'])
        with self.assertRaises(ValueError):manager.status(connection['id'])

    def test_failed_and_expired_connections_release_credentials(self):
        manager=AccountConnections()
        with patch('chat_annual.connections.sync_history',side_effect=RuntimeError('bad SECRET_COOKIE')):
            connection=manager.connect('doubao','SECRET_COOKIE');state=self.wait(manager,connection['id'])
        self.assertEqual(state['state'],'failed')
        self.assertNotIn('SECRET_COOKIE',json.dumps(state))
        self.assertEqual(manager.connections[connection['id']]['credential'],'')
        manager.connections[connection['id']]['expires']=time.monotonic()-1
        with self.assertRaises(ValueError):manager.status(connection['id'])
        self.assertEqual(manager.connections,{})

    def test_browser_login_auto_collects_without_client_copying_query_parameters(self):
        manager=AccountConnections()
        with patch('chat_annual.connections.open_browser_session') as login,patch(
            'chat_annual.connections.sync_history',return_value=([{'id':'a','title':'自动连接'}],{})) as sync:
            login.return_value.stopped.is_set.return_value=False
            connection=manager.connect('doubao',method='browser');state=self.wait(manager,connection['id'])
        login.assert_called_once();self.assertIs(sync.call_args.kwargs['transport'],login.return_value)
        self.assertNotIn('AUTO_COOKIE',json.dumps(state))
        payload={'downlink_body':{'pull_recent_conv_chain_downlink_body':{'cells':[],'has_more':False}}}
        result=captured_login('doubao','https://www.doubao.com/im/chain/recent_conv?device_id=123&unrelated=private',200,
                              {'Cookie':'sessionid=cookie-value'},payload)
        self.assertEqual(result,('sessionid=cookie-value',{'device_id':'123','unrelated':'private'}))
        self.assertIsNone(captured_login('doubao','https://www.doubao.com.evil.example/im/chain/recent_conv',200,{'Cookie':'x'},payload))
        self.assertIsNone(captured_login('doubao','https://www.doubao.com/im/chain/recent_conv',401,{'Cookie':'x'},payload))

    def test_list_failure_preserves_browser_and_retry_reuses_login(self):
        manager=AccountConnections()
        with patch('chat_annual.connections.open_browser_session') as login,patch(
            'chat_annual.connections.sync_history',side_effect=[RuntimeError('会话列表读取失败（状态码 7）'),([{'id':'a'}],{})]):
            login.return_value.stopped.is_set.return_value=False
            try:
                connection=manager.connect('doubao',method='browser');cid=connection['id']
                failed=self.wait(manager,cid)
                self.assertEqual(failed['state'],'failed');self.assertTrue(failed['can_retry'])
                login.return_value.close.assert_not_called()
                manager.retry(cid)
                self.assertEqual(self.wait(manager,cid)['state'],'ready')
                login.assert_called_once()
                with self.assertRaises(ValueError):manager.retry(cid)
                self.assertIs(manager.selected(cid,['a'])['transport'],login.return_value)
            finally:manager.close()
            login.return_value.close.assert_called_once()

    def test_disconnect_during_listing_does_not_recreate_a_connection(self):
        manager=AccountConnections();started=threading.Event();release=threading.Event()
        def listing(*args,**kwargs):
            started.set();release.wait(2);return [{'id':'a'}],{}
        with patch('chat_annual.connections.sync_history',side_effect=listing):
            connection=manager.connect('doubao','cookie');self.assertTrue(started.wait(1))
            manager.disconnect(connection['id']);release.set();time.sleep(.04)
        self.assertEqual(manager.connections,{})

    def test_selected_account_analysis_excludes_existing_archive_and_keeps_title(self):
        with tempfile.TemporaryDirectory() as temp:
            store=Path(temp)/'messages.jsonl';store.write_text('OLD_ARCHIVE_MUST_NOT_BE_READ')
            jobs=JobManager(Path(temp)/'jobs',store)
            conv=Conversation(id='a',platform='doubao',title='选中的项目')
            conv.add_message('user','只分析这一条。')
            selection={'provider':'doubao','credential':'SECRET_LOGIN','query':{'device_id':'PRIVATE_QUERY'},'sessions':[{'id':'a','title':'选中的项目'}]}
            with patch('chat_annual.jobs.sync_history',return_value=([conv],{'messages':1})) as call:
                job=jobs.create_account_analysis(selection,{'mode':'local'},LlmConfig())
                deadline=time.monotonic()+3
                while jobs.active and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(jobs.get(job['id'])['state'],'completed')
            self.assertEqual(call.call_args.kwargs['session_items'],selection['sessions'])
            self.assertEqual(jobs.result(job['id'])['report']['analysis']['total_messages'],1)
            self.assertEqual(store.read_text(),'OLD_ARCHIVE_MUST_NOT_BE_READ')
            disk=''.join(p.read_text() for p in Path(temp).rglob('*.json'))
            self.assertNotIn('SECRET_LOGIN',disk);self.assertNotIn('PRIVATE_QUERY',disk)

    def test_browser_transport_reaches_background_reader_and_is_never_serialized(self):
        class Transport:
            def __init__(self):self.stopped=threading.Event();self.paths=[]
            def request(self,path,**kwargs):
                self.paths.append(path)
                return {'downlink_body':{'pull_singe_chain_downlink_body':{'messages':[
                    {'message_id':'m1','user_type':1,'index_in_conv':1,'content':'真实浏览器上下文'}],'has_more':False}}}
        transport=Transport()
        with tempfile.TemporaryDirectory() as temp:
            jobs=JobManager(Path(temp)/'jobs',Path(temp)/'store.jsonl')
            job=jobs.create_account_analysis({'provider':'doubao','credential':'','transport':transport,
                'sessions':[{'id':'a','title':'保留会话标题'}]}, {'mode':'local'},LlmConfig())
            deadline=time.monotonic()+3
            while jobs.active and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(jobs.get(job['id'])['state'],'completed')
            self.assertEqual(transport.paths,['/im/chain/single'])
            self.assertEqual(jobs.result(job['id'])['report']['analysis']['total_messages'],1)
            self.assertNotIn('transport',json.dumps(jobs.get(job['id'])))

    def test_unselected_history_response_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            jobs=JobManager(Path(temp)/'jobs',Path(temp)/'store.jsonl')
            conv=Conversation(id='not-selected',platform='doubao');conv.add_message('user','秘密')
            with patch('chat_annual.jobs.sync_history',return_value=([conv],{})):
                job=jobs.create_account_analysis({'provider':'doubao','credential':'COOKIE','sessions':[{'id':'a'}]},
                    {'mode':'local'},LlmConfig())
                deadline=time.monotonic()+3
                while jobs.active and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(jobs.get(job['id'])['state'],'failed')
            self.assertFalse((jobs.path(job['id'])/'input.jsonl').exists())


if __name__=='__main__':unittest.main()
