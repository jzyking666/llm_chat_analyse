import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chat_annual.connectors import import_from_path
from chat_annual.sync.providers import sync_history, SyncOptions, doubao_text
from chat_annual.sync.transport import HistoryTransport, SyncError, checked_payload


class FakeTransport:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []
    def request(self, path, **kw):
        self.calls.append((path, kw))
        result = next(self.responses)
        if isinstance(result, Exception):
            raise result
        return result


def im(key, value):
    return {'downlink_body': {key: value}}


class SyncTests(unittest.TestCase):
    def options(self, **kw):
        return SyncOptions(request_interval=0, **kw)

    def test_deepseek_pinned_and_multiple_pages(self):
        transport = FakeTransport([
            {'chat_sessions': [{'id':'p','title':'置顶'}], 'has_more': False},
            {'chat_sessions': [{'id':'a','title':'A','updated_at':100}], 'has_more':True},
            {'chat_sessions': [{'id':'a','updated_at':100}, {'id':'b','updated_at':90}], 'has_more':False},
            *[{'chat_messages':[{'message_id':1,'role':'USER','inserted_at':1700000000,
                 'fragments':[{'type':'REQUEST','content':'你好'}, {'type':'THINK','content':'excluded'}]}]} for _ in range(3)]])
        convs, summary = sync_history('deepseek','secret',options=self.options(),transport=transport)
        self.assertEqual(len(convs),3)
        self.assertEqual(convs[0].messages[0].content,'你好')
        self.assertEqual(transport.calls[2][1]['query']['lte_cursor.updated_at'],100)
        self.assertTrue(summary['pagination_complete'])
        self.assertFalse(summary['account_complete'])
        self.assertEqual(summary['requests'],6)
        self.assertNotIn('secret', json.dumps(summary))

    def test_deepseek_repeated_page_fails_instead_of_claiming_complete(self):
        page={'chat_sessions':[{'id':'a','updated_at':1}],'has_more':True}
        transport=FakeTransport([page,page])
        with self.assertRaisesRegex(SyncError,'重复'):
            sync_history('deepseek','secret',options=self.options(),transport=transport)

    def test_deepseek_picker_keeps_unique_sessions_and_marks_incomplete(self):
        page={'chat_sessions':[{'id':'a','title':'保留已读会话','updated_at':1}],'has_more':True}
        transport=FakeTransport([page,page])
        sessions,summary=sync_history('deepseek','secret',list_only=True,options=self.options(),transport=transport)
        self.assertEqual([s['id'] for s in sessions],['a'])
        self.assertFalse(summary['pagination_complete']);self.assertTrue(summary['warnings'])
        self.assertEqual(len(transport.calls),2)

    def test_deepseek_picker_without_cursor_preserves_rows_but_never_claims_complete(self):
        sessions,summary=sync_history('deepseek','secret',list_only=True,options=self.options(),transport=FakeTransport([
            {'chat_sessions':[{'id':'a'}],'has_more':True}]))
        self.assertEqual(len(sessions),1);self.assertFalse(summary['pagination_complete'])

    def test_deepseek_history_truncation_rejected(self):
        with self.assertRaisesRegex(SyncError,'后续页'):
            sync_history('deepseek','secret',conversation_ids=['a'],options=self.options(),
                         transport=FakeTransport([{'has_more': True,'chat_messages':[]}]))

    def test_doubao_pagination_and_structured_text(self):
        def row(i, user, text):
            return {'message_id':str(i),'user_type':user,'create_time':'1760000000000','index_in_conv':i,
                    'content_block':[{'block_type':10000,'content':{'text_block':{'text':text}}},
                                     {'block_type':10040,'content':{'thinking_block':{'thinking_content':'private reasoning'}}}]}
        transport=FakeTransport([
            im('pull_recent_conv_chain_downlink_body',{'cells':[{'conversation':{'conversation_id':'a','name':'测试'}}], 'has_more':True,'next_conv_version':'100'}),
            im('pull_recent_conv_chain_downlink_body',{'cells':[], 'has_more':False}),
            im('pull_singe_chain_downlink_body',{'messages':[row(3,2,'回答'),row(2,1,'问题')],'has_more':True}),
            im('pull_single_chain_downlink_body',{'messages':[row(1,1,'第一条')],'has_more':False})])
        convs, summary=sync_history('doubao','sessionid=secret',options=self.options(),transport=transport)
        self.assertEqual([m.content for m in convs[0].messages],['第一条','问题','回答'])
        self.assertEqual(convs[0].messages[0].role,'user')
        self.assertEqual(convs[0].messages[1].role,'user')
        self.assertEqual(convs[0].messages[2].role,'assistant')
        page_body=transport.calls[1][1]['body']['uplink_body']['pull_recent_conv_chain_uplink_body']
        self.assertEqual(page_body['conv_version'],100)
        self.assertEqual(page_body['direction'],1)
        history_body=transport.calls[3][1]['body']['uplink_body']['pull_singe_chain_uplink_body']
        self.assertEqual(history_body['anchor_index'],1)
        self.assertTrue(convs[0].messages[0].created_at.startswith('2025-'))
        self.assertEqual(summary['messages'],3)

    def test_ambiguous_doubao_pagination_is_error(self):
        transport=FakeTransport([im('pull_singe_chain_downlink_body',{'messages':[]})])
        with self.assertRaises(SyncError):
            sync_history('doubao','cookie',conversation_ids=['a'],options=self.options(),transport=transport)

    def test_limits_and_cancel_prevent_next_request(self):
        transport=FakeTransport([])
        def cancelled():
            raise RuntimeError('cancelled')
        with self.assertRaisesRegex(RuntimeError,'cancelled'):
            sync_history('doubao','cookie',options=self.options(),transport=transport,check_cancel=cancelled)
        self.assertEqual(transport.calls,[])
        transport=FakeTransport([{'chat_sessions':[],'has_more':False}])
        with self.assertRaisesRegex(SyncError,'请求次数'):
            sync_history('deepseek','token',options=self.options(max_requests=1),transport=transport)
        self.assertEqual(len(transport.calls),1)

    def test_transport_denies_unapproved_paths_and_bad_credentials(self):
        client=HistoryTransport('deepseek','token')
        with patch.object(client.opener,'open') as call:
            for path in ['/api/v0/chat_session/delete','https://evil.example/history']:
                with self.assertRaises(ValueError):
                    client.request(path)
            call.assert_not_called()
        with self.assertRaises(ValueError):
            HistoryTransport('doubao','cookie\r\nInjected: bad')
        with self.assertRaises(SyncError) as error:
            checked_payload('deepseek', {'code':40003,'msg':'secret-token'})
        self.assertNotIn('secret-token',str(error.exception))

    def test_doubao_im_declares_required_utf8_encoding_on_list_and_message_reads(self):
        client=HistoryTransport('doubao','sessionid=secret')
        with patch.object(client.opener,'open') as opened:
            response=opened.return_value.__enter__.return_value
            response.status=200;response.read.return_value=b'{"status_code":0}'
            for path in ('/im/chain/recent_conv','/im/chain/single'):
                client.request(path,body={'cmd':3200 if path.endswith('recent_conv') else 3100})
                request=opened.call_args.args[0]
                self.assertEqual(request.get_header('Content-type'),'application/json; encoding=utf-8')

    def test_doubao_unsupported_encoding_is_not_reported_as_a_login_failure(self):
        with self.assertRaisesRegex(SyncError,'请求编码.*712012002') as error:
            checked_payload('doubao',{'status_code':712012002,'status_desc':'PRIVATE_PROVIDER_TEXT'})
        self.assertNotIn('登录',str(error.exception))
        self.assertNotIn('PRIVATE_PROVIDER_TEXT',str(error.exception))

    def test_offline_har_only_copies_chat_messages(self):
        payload={'code':0,'data':{'biz_code':0,'biz_data':{'chat_session':{'id':'c','title':'test'},
                 'chat_messages':[{'message_id':1,'role':'USER','content':'hello'}]}}}
        data={'log':{'entries':[{'request':{'url':'https://chat.deepseek.com/api/v0/chat/history_messages?chat_session_id=c',
                   'headers':[{'name':'Authorization','value':'Bearer SHOULD_NOT_BE_SAVED'}]},
                   'response':{'status':200,'content':{'text':base64.b64encode(json.dumps(payload).encode()).decode(),'encoding':'base64'}}}]}}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'history.har'
            path.write_text(json.dumps(data))
            convs=import_from_path(path)
        self.assertEqual(convs[0].messages[0].content,'hello')
        self.assertNotIn('SHOULD_NOT_BE_SAVED',json.dumps(convs[0].to_dict()))
        self.assertEqual(convs[0].messages[0].metadata['sync_scope'],'har-captured-pages-only')


if __name__ == '__main__':
    unittest.main()
