import json
import tempfile
import unittest
from pathlib import Path

from chat_annual.connectors import import_from_path
from chat_annual.connectors.mapped_json import import_mapped_json
from chat_annual.platforms import platform_catalog, platform_for_url
from chat_annual.capture_bundle import extension_zip
from chat_annual.sync.providers import sync_history, SyncOptions
from chat_annual.sync.transport import HistoryTransport
import io
import zipfile


class ExpandedImports(unittest.TestCase):
    def load(self,data,name='export.json'):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/name;path.write_text(json.dumps(data,ensure_ascii=False))
            return import_from_path(path)

    def test_openwebui_tree_preserves_branches_models_and_roles(self):
        convs=self.load([{'id':'ow1','chat':{'title':'OW','history':{'messages':{
            'm1':{'id':'m1','role':'user','content':'hello','timestamp':1760000000},
            'm2':{'id':'m2','role':'assistant','content':'hi','parentId':'m1','model':'local'},
            'm3':{'id':'m3','role':'assistant','content':'alternative','parentId':'m1'}}}}}])
        self.assertEqual(convs[0].platform,'openwebui');self.assertEqual(len(convs[0].messages),3)
        self.assertEqual(convs[0].messages[1].model,'local')

    def test_librechat_recursive_export(self):
        convs=self.load({'conversationId':'lc1','title':'LC','messages':[{'messageId':'u','text':'问','isCreatedByUser':True,
             'children':[{'messageId':'a','text':'答','isCreatedByUser':False}]}]})
        self.assertEqual(convs[0].platform,'librechat')
        self.assertEqual([m.role for m in convs[0].messages],['user','assistant'])

    def test_gemini_activity_response_gaps_are_marked(self):
        convs=self.load([{'products':['Gemini Apps'],'title':'Prompted 如何学习 Python','titleUrl':'https://gemini.google.com/app/c/id1','time':'2026-01-01T10:00:00Z'},
                        {'products':['Gemini Apps'],'title':'Prompted 请解释','titleUrl':'https://gemini.google.com/app/c/id1','time':'2026-01-02T10:00:00Z','safeHtmlItem':'<p>解释内容</p><script>bad()</script>'}])
        self.assertEqual(convs[0].platform,'gemini');self.assertEqual(len(convs[0].messages),3)
        self.assertEqual(convs[0].messages[0].metadata['sync_scope'],'gemini-activity-response-missing')
        self.assertEqual(convs[0].messages[-1].content,'解释内容')

    def test_unknown_json_schema_maps_without_code_or_role_guessing(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'kimi.json';path.write_text(json.dumps({'data':{'threads':[{'uuid':'c','turns':[{'actor':'me','text':'你好'},{'actor':'robot','text':'回复'}]}]}}))
            mapping={'platform':'kimi','conversations':'data.threads','conversation_id':'uuid','messages':'turns','role':'actor','content':'text','role_map':{'me':'user','robot':'assistant'}}
            convs=import_mapped_json(path,mapping)
            self.assertEqual(convs[0].platform,'kimi');self.assertEqual(convs[0].messages[1].role,'assistant')
            mapping['role_map']={}
            with self.assertRaises(ValueError):import_mapped_json(path,mapping)

    def test_openwebui_ndjson_and_extension_metadata_survive_normalization(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'all.jsonl'
            path.write_text(json.dumps({'id':'ow1','chat':{'messages':[{'id':'1','role':'user','content':'hi'}]}})+'\n')
            convs=import_from_path(path)
        self.assertEqual(convs[0].platform,'openwebui')
        convs=self.load({'conversations':[{'id':'cap','platform':'custom','messages':[{'role':'user','content':'captured',
            'metadata':{'sync_scope':'browser-dom-loaded-messages-only'}}]}]})
        self.assertEqual(convs[0].messages[0].metadata['sync_scope'],'browser-dom-loaded-messages-only')

    def test_single_chatgpt_tree_is_auto_detected(self):
        convs=self.load({'id':'c','title':'single','mapping':{'m':{'message':{'author':{'role':'user'},'content':{'parts':['hello']}}}}})
        self.assertEqual(convs[0].platform,'chatgpt')
        self.assertEqual(convs[0].messages[0].content,'hello')

    def test_csv_and_catalogue_do_not_promise_unimplemented_sync(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'chat.csv';path.write_text('role,content,platform,conversation_id\nuser,"你好, 世界",poe,c1\nassistant,回复,poe,c1\n')
            convs=import_from_path(path)
        self.assertEqual(convs[0].messages[0].content,'你好, 世界')
        catalog={p['id']:p for p in platform_catalog()}
        self.assertGreaterEqual(len(catalog),30)
        self.assertFalse(catalog['kimi']['credential_sync'])
        self.assertTrue(catalog['chatgpt']['credential_sync'])
        self.assertEqual(platform_for_url('https://chat.qwen.ai/c/1'),'qwen')
        self.assertEqual(platform_for_url('https://chatgpt.com.evil.example'),'custom')

    def test_browser_bundle_never_requests_cookies_or_background_host_access(self):
        with zipfile.ZipFile(io.BytesIO(extension_zip())) as z:
            manifest=json.loads(z.read('chat-annual-capture/manifest.json'))
            self.assertEqual(set(manifest['permissions']),{'activeTab','scripting'})
            self.assertNotIn('host_permissions',manifest)
            self.assertNotIn('background',manifest)

    def test_chatgpt_token_sync_walks_total_and_reads_only_message_trees(self):
        class Transport:
            def __init__(self):self.calls=[]
            def request(self,path,**kwargs):
                self.calls.append((path,kwargs))
                if path.endswith('/conversations'):
                    offset=kwargs['query']['offset'];return {'items':[{'id':'c'+str(offset)}],'total':2}
                return {'title':'test','mapping':{'m':{'message':{'id':'m','author':{'role':'user'},'content':{'parts':['hello']}}}}}
        transport=Transport()
        convs,summary=sync_history('chatgpt','token',options=SyncOptions(request_interval=0),transport=transport)
        self.assertEqual(len(convs),2);self.assertEqual(summary['requests'],4)
        self.assertEqual(convs[0].platform,'chatgpt')
        client=HistoryTransport('chatgpt','token')
        with self.assertRaises(ValueError):client.request('/backend-api/conversation/../delete')
        with self.assertRaises(ValueError):client.request('/backend-api/conversations',body={})


if __name__=='__main__':unittest.main()
