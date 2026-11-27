import unittest
from chat_annual.llm import LlmConfig
from chat_annual.model_transport import build_model_request, normalize_model_response
from chat_annual.checkpoints import CompletionCache


class ModelFormatTests(unittest.TestCase):
    def payload(self):return {'model':'test-model','temperature':0.15,'messages':[{'role':'system','content':'JSON only'},{'role':'user','content':'data'}]}
    def test_anthropic_native_request_and_response(self):
        config=LlmConfig('secret','https://api.anthropic.com/v1','test-model',api_format='anthropic')
        url,headers,body=build_model_request(config,self.payload())
        self.assertEqual(url,'https://api.anthropic.com/v1/messages');self.assertNotIn('secret',url)
        self.assertEqual(headers['Authorization'],'Bearer secret')
        self.assertEqual(body['system'],'JSON only');self.assertEqual(body['messages'][0]['role'],'user')
        result=normalize_model_response(config,{'content':[{'type':'thinking','thinking':'hidden'},{'type':'text','text':'{}'}]})
        self.assertEqual(result['choices'][0]['message']['content'],'{}')
    def test_gemini_native_request_and_response(self):
        config=LlmConfig('secret','https://generativelanguage.googleapis.com/v1beta','test-model',api_format='gemini')
        url,headers,body=build_model_request(config,self.payload())
        self.assertTrue(url.endswith('/models/test-model:generateContent'));self.assertNotIn('secret',url)
        self.assertEqual(headers['x-goog-api-key'],'secret');self.assertEqual(body['generationConfig']['responseMimeType'],'application/json')
        result=normalize_model_response(config,{'candidates':[{'content':{'parts':[{'text':'hidden','thought':True},{'text':'{}'}]}}]})
        self.assertEqual(result['choices'][0]['message']['content'],'{}')
    def test_native_truncation_does_not_become_successful_json(self):
        for kind,response in [('anthropic',{'stop_reason':'max_tokens'}),('gemini',{'candidates':[{'finishReason':'MAX_TOKENS'}]})]:
            with self.assertRaisesRegex(RuntimeError,'截断'):
                normalize_model_response(LlmConfig('key','https://api.example/v1','m',api_format=kind),response)


if __name__=='__main__':unittest.main()
