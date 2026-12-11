import importlib.util
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from chat_annual.connections import AccountConnections
from chat_annual.jobs import JobManager
from chat_annual.llm import LlmConfig
from chat_annual.site_reader import WebsiteReader, ConversationReadError, SITES, SCRIPT
from chat_annual.browser_login import BrowserHistorySession


class WebsiteFlowTests(unittest.TestCase):
    def wait(self, get, states):
        for _ in range(300):
            value=get()
            if value['state'] in states:
                return value
            time.sleep(.01)
        self.fail(value)

    def test_login_gate_list_selection_and_job_snapshot(self):
        class Window:
            def __init__(self):
                self.actions=[]
                self.visits=[]
            def evaluate(self,payload):
                self.actions.append(payload['action'])
                if payload['action']=='list':
                    return {'rows':[{'title':k,'url':'https://www.kimi.com/chat/'+k} for k in ['A','B']]}
                return {'turns':[{'role':'user','content':'选中的 B'},{'role':'assistant','content':'回复'}]}
            def visit(self,url):self.visits.append(url)
            def close(self):pass
        window=Window()
        manager=AccountConnections()
        try:
            with patch('chat_annual.connections.open_website',return_value=WebsiteReader('kimi',window)):
                cid=manager.connect('kimi',method='website')['id']
                get=lambda:manager.status(cid)
                self.wait(get,{'awaiting_login'})
                self.assertEqual(window.actions,[])
                manager.retry(cid)
                state=self.wait(get,{'ready','failed'})
                self.assertEqual(state['state'],'ready',state)
                self.assertFalse(state['listing_complete'])
                self.assertEqual(window.actions,['list'])
                selection=manager.selected(cid,[state['sessions'][1]['id']])
                with tempfile.TemporaryDirectory() as tmp:
                    jobs=JobManager(Path(tmp)/'jobs',Path(tmp)/'store')
                    job=jobs.create_account_analysis(selection,{'mode':'local'},LlmConfig())
                    value=self.wait(lambda:jobs.get(job['id']),{'completed','failed'})
                    self.assertEqual(value['state'],'completed',value)
                    self.assertEqual(window.visits,['https://www.kimi.com/chat/B'])
                    report=jobs.result(job['id'])['report']
                    self.assertEqual(report['analysis']['total_messages'],2)
                    self.assertIn('已显示',report['insights']['coverage']['note'])
        finally:
            manager.close()

    @unittest.skipUnless(importlib.util.find_spec('playwright'),'Optional browser dependency')
    def test_kimi_history_accepts_its_www_links_and_ignores_sidebar_commands(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                page=browser.new_page()
                site=WebsiteReader('kimi',None).site
                page.route('**/*',lambda r:r.fulfill(content_type='text/html',body="""<meta charset="utf-8">
                    <div class="next-sidebar">
                      <a href="/chat/search">查找对话</a>
                      <button class="history-item">查找对话</button>
                      <a href="https://www.kimi.com/chat/c1"><span>PPT排版修正</span><span>PPT排版修正</span></a>
                      <a href="https://other.example/chat/c9">外部</a>
                    </div>
                    <div><a href="https://www.kimi.com/chat/c2">旋转绳索稳态分析</a></div>
                    <main><a href="/chat/unrelated">推荐</a></main>"""))
                page.goto('https://kimi.com/')
                rows=page.evaluate(SCRIPT,dict(action='list',site=site,marker='m'))['rows']
                self.assertEqual(rows,[{'title':'PPT排版修正','url':'https://www.kimi.com/chat/c1'},
                                       {'title':'旋转绳索稳态分析','url':'https://www.kimi.com/chat/c2'}])
                page.goto('https://kimi.com/chat/c1/')
                page.set_content('<div class="segment-user">问题</div><div class="segment-assistant">回复</div>')
                result=page.evaluate(SCRIPT,dict(action='read',site=site,expected=rows[0]['url']))
                self.assertEqual([r['content'] for r in result['turns']],['问题','回复'])
                page.evaluate("document.title='滑动验证页面'")
                self.assertEqual(page.evaluate(SCRIPT,dict(action='list',site=site)),{'error':'verification'})
            finally:
                browser.close()

    def test_single_role_keeps_user_words_after_waiting_for_late_replies(self):
        class Window:
            def __init__(self):
                self.role='user'
            def visit(self,url):
                pass
            def evaluate(self,payload):
                if payload['action']=='list':
                    return {'rows':[{'url':'https://www.qianwen.com/chat/x','title':'演示'}]}
                return {'turns':[{'role':self.role,'content':'一段原文'}]}
        window=Window()
        reader=WebsiteReader('qwen',window)
        sessions,_=reader.list()
        for role in ('user','assistant'):
            window.role=role
            with patch('chat_annual.site_reader.time.sleep'), patch('chat_annual.site_reader.time.monotonic',side_effect=range(25)):
                if role=='assistant':
                    with self.assertRaisesRegex(ConversationReadError,'助手回复'):
                        reader.read(sessions,lambda:None,lambda *_:None)
                else:
                    convs,summary=reader.read(sessions,lambda:None,lambda *_:None)
                    self.assertEqual([m.role for m in convs[0].messages],['user'])
                    self.assertIn('未识别到助手回复',' '.join(summary['warnings']))

    @unittest.skipUnless(importlib.util.find_spec('playwright'),'Optional browser dependency')
    def test_each_site_discovers_links_without_text_and_extracts_rendered_roles(self):
        from playwright.sync_api import sync_playwright
        fixtures={
            'chatgpt':('/c/abc','data-message-author-role="user"','data-message-author-role="assistant"'),
            'kimi':('/chat/abc','class="segment-user"','class="segment-assistant"'),
            'qwen':('/chat/abc','data-chat="m1-question"','data-chat="m2-answer"'),
            'glm':('/c/abc','class="question-wrap"','class="answer-wrap"'),
            'wenxin':('/chat/abc','class="question-content"','class="answer-content"'),
            'claude':('/chat/abc','data-testid="user-message"','class="font-claude-response"'),
            'gemini':('/app/abc','',''),
            'grok':('/c/abc','data-testid="user-message"','data-testid="assistant-message"'),
        }
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                page=browser.new_page()
                for key,(path,user,assistant) in fixtures.items():
                    with self.subTest(provider=key):
                        site=WebsiteReader(key,None).site
                        turns=f'<div {user}>MY-QUESTION</div><div {assistant}>MY-ANSWER</div>'
                        if key=='gemini':turns='<user-query>MY-QUESTION</user-query><model-response>MY-ANSWER</model-response>'
                        body='<meta charset="utf-8"><aside><a href="'+path+'">标题</a><a href="https://other.example/c/abc">外站</a></aside>'+turns
                        page.route('**/*',lambda route:route.fulfill(content_type='text/html',body=body))
                        url='https://'+site['hosts'][0]+path
                        page.goto(url)
                        result=page.evaluate(SCRIPT,{'action':'list','site':site,'marker':'temp'})
                        self.assertEqual(result['rows'],[{'url':url,'title':'标题'}])
                        result=page.evaluate(SCRIPT,{'action':'read','site':site,'expected':url})
                        self.assertEqual(result['turns'],[{'role':'user','content':'MY-QUESTION'},{'role':'assistant','content':'MY-ANSWER'}])
                        page.goto('https://'+site['hosts'][0]+'/')
                        live=page.evaluate(SCRIPT,dict(action='list',site=site,marker='bound'))
                        self.assertTrue(any(r.get('live')=='bound' for r in live['rows']))
                        page.locator('model-response' if key=='gemini' else 'div').last.evaluate("node=>node.textContent='another thread'")
                        self.assertEqual(page.evaluate(SCRIPT,dict(action='read',site=site,marker='bound')),{'error':'changed'})
                        page.unroute('**/*')
            finally:
                browser.close()

    @unittest.skipUnless(importlib.util.find_spec('playwright'),'Optional browser dependency')
    def test_google_rejection_keeps_window_until_disconnect(self):
        seen=threading.Event()
        def prepare(session,browser):
            context=browser.new_context()
            def respond(route):
                if route.request.url.startswith('https://chatgpt.com/'):
                    route.fulfill(content_type='text/html',body='<script>setTimeout(()=>location.assign("https://accounts.google.com/v3/signin/rejected"),100)</script>')
                else:route.fulfill(content_type='text/html',body='sign-in rejected')
            context.route('**/*',respond)
            return context
        with patch.object(BrowserHistorySession,'_new_context',prepare):
            session=BrowserHistorySession('chatgpt',headless=True,login_timeout=4,
                progress=lambda s:seen.set() if 'Google 拒绝' in s else None)
            try:
                self.assertTrue(seen.wait(5),session.error)
                self.assertFalse(session.stopped.is_set())
                self.assertFalse(session.ready.is_set())
            finally:
                session.close()
                session.thread.join(4)
