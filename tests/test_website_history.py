import json
import tempfile
import time
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from chat_annual.connections import AccountConnections
from chat_annual.site_reader import ChromiumWindow, WebsiteReader, SITES, SCRIPT
from chat_annual.jobs import JobManager
from chat_annual.llm import LlmConfig


@unittest.skipUnless(find_spec('playwright'), 'optional browser dependency')
class WebsiteHistoryTests(unittest.TestCase):
    def wait_for(self, get, done):
        until = time.monotonic()+8
        while time.monotonic()<until:
            value=get()
            if done(value):return value
            time.sleep(.05)
        self.fail(value)

    def test_login_list_then_read_one_with_no_sidebar_and_no_rendered_messages(self):
        from playwright.sync_api import sync_playwright
        for provider in ('kimi','qwen','claude','grok'):
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as directory:
                host=SITES[provider][0].split('/')[2]
                origin='https://'+host
                api_origin='https://chat2-api.qianwen.com' if provider=='qwen' else origin
                paths={
                    'kimi':('/apiv2/kimi.chat.v1.ChatService/ListChats','/apiv2/kimi.gateway.chat.v1.ChatService/ListMessages'),
                    'qwen':('/api/v2/session/page/list','/api/v1/session/msg/list?session_id=B'),
                    'claude':('/api/organizations/org/chat_conversations','/api/organizations/org/chat_conversations/B'),
                    'grok':('/rest/app-chat/conversations','/rest/app-chat/conversations/B/load-responses'),
                }
                catalog, detail=paths[provider]
                id_key={'kimi':'id','qwen':'session_id','claude':'uuid','grok':'conversationId'}[provider]
                items=[{id_key:k,'title':'标题'+k} for k in ('A','B')]
                listing={'kimi':{'chats':items},'qwen':{'data':{'list':items}},'claude':items,'grok':{'conversations':items}}[provider]
                rows={'kimi':{'messages':[{'role':'ROLE_ASSISTANT','blocks':[{'text':{'content':'回答 B'}}]},
                                          {'role':'ROLE_USER','blocks':[{'text':{'content':'问题 B'}}]}]},
                      'qwen':{'data':{'list':[{'pos':1700000000000,'request_messages':[{'mime_type':'text/plain','content':'问题 B'}],
                                                       'response_messages':[{'mime_type':'multi_load/iframe','content':'回答 B'}]}]}},
                      'claude':{'chat_messages':[{'sender':'human','text':'问题 B'},{'sender':'assistant','text':'回答 B'}]},
                      'grok':{'responses':[{'sender':'human','message':'问题 B'},{'sender':'assistant','message':'回答 B'}]}}[provider]
                visited=[]
                def route(r):
                    path=urlsplit(r.request.url).path
                    if path in (catalog,detail.split('?')[0]):
                        result=listing if path==catalog else rows
                        r.fulfill(content_type='application/json',headers={'Access-Control-Allow-Origin':origin},
                                  body=json.dumps(result))
                    else:
                        selected=path.endswith('/B')
                        visited.append(path)
                        options=",{method:'POST',body:JSON.stringify({chat_id:'B'}),headers:{'Content-Type':'application/json'}}" if selected and provider=='kimi' else ''
                        js="fetch("+json.dumps(api_origin+(detail if selected else catalog))+options+")"
                        r.fulfill(content_type='text/html',body='<meta charset="utf-8"><button>登录</button><script>'+
                            (js if selected else "document.querySelector('button').onclick=()=>"+js)+'</script>')
                windows=[]
                def open_fixture(window,url):
                    window.engine=sync_playwright().start()
                    window.browser=window.engine.chromium.launch(headless=True)
                    window.context=window.browser.new_context()
                    window.context.on('response',window._observe)
                    window.context.route('**/*',route)
                    window.page=window.context.new_page()
                    window.page.goto(url)
                    windows.append(window)
                manager=AccountConnections()
                try:
                    with patch.object(ChromiumWindow,'_open',open_fixture):
                        obj=manager.connect(provider,method='browser')
                        get=lambda:manager.status(obj['id'])
                        self.wait_for(lambda:len(windows),bool)
                        self.assertNotEqual(get()['state'],'ready')
                        w=windows[0]
                        w.executor.submit(lambda:w.page.locator('button').click(timeout=3000)).result()
                        state=self.wait_for(get,lambda v:v['state'] in {'ready','failed'})
                        self.assertEqual(state['state'],'ready',state)
                        self.assertEqual([r['title'] for r in state['sessions']],['标题A','标题B'])
                        selection=manager.selected(obj['id'],[state['sessions'][1]['id']])
                        jobs=JobManager(Path(directory)/'jobs',Path(directory)/'archive')
                        job=jobs.create_account_analysis(selection,{'mode':'local'},LlmConfig())
                        finished=self.wait_for(lambda:jobs.get(job['id']),lambda j:j['state'] in {'completed','failed'})
                        self.assertEqual(finished['state'],'completed',finished)
                        snap=[json.loads(line) for line in (jobs.path(job['id'])/'input.jsonl').read_text().splitlines()]
                        self.assertEqual([(r['role'],r['content']) for r in snap],[('user','问题 B'),('assistant','回答 B')])
                        self.assertFalse(any(path.endswith('/A') for path in visited))
                finally:
                    manager.close()

    def test_query_links_and_clickable_sidebar_wait_for_correct_thread(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                page=browser.new_page()
                site=WebsiteReader('glm',None).site
                page.route('**/*',lambda r:r.fulfill(content_type='text/html',body="""<aside>
                  <a href="/main/alltoolsdetail?cid=first">First</a>
                  <div class="history-item" role="button" onclick="this.setAttribute('aria-selected','true');setTimeout(()=>document.querySelector('article').innerHTML='<p class=question-wrap>NEW-Q</p><p class=answer-wrap>NEW-A</p>',150)">Second</div>
                  </aside><article><p class=question-wrap>OLD-Q</p><p class=answer-wrap>OLD-A</p></article>"""))
                page.goto('https://chatglm.cn/main/alltoolsdetail?cid=first')
                rows=page.evaluate(SCRIPT,dict(site=site,action='list',marker='m'))['rows']
                self.assertEqual(len(rows),2)
                self.assertTrue(rows[0]['url'].endswith('?cid=first'))
                self.assertEqual(rows[1]['entry'],'Second')
                page.evaluate(SCRIPT,dict(site=site,action='open_entry',entry='Second'))
                read=dict(site=site,action='read',entry='Second')
                self.assertEqual(page.evaluate(SCRIPT,read),{'error':'changed'})
                page.get_by_text('NEW-Q').wait_for()
                self.assertEqual([r['content'] for r in page.evaluate(SCRIPT,read)['turns']],['NEW-Q','NEW-A'])
            finally:browser.close()
