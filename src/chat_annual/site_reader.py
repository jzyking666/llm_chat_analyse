"""Read user-selected, rendered conversations from an official website window."""
import json
import re
import logging
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from .models import Conversation, stable_id
from .website_history import PageHistory, thread_key

# Only known conversation routes may be reopened. A route-less SPA can expose
# the user's currently open thread, bound to its existing DOM in site_reader.js.
SITES = {
    'chatgpt': ('https://chatgpt.com/', r'^/(?:g/[^/]+/)?c/[\w-]+/?$', '[data-message-author-role=user]', '[data-message-author-role=assistant]'),
    'kimi': ('https://www.kimi.com/', r'^/(?:[a-z]{2}/)?chat/[\w-]+/?$', '.segment-user', '.segment-assistant,.segment-container:not(:has(.segment-user)) .markdown'),
    'qwen': ('https://www.qianwen.com/', r'^/(?:chat|c)/[\w-]+/?$', '.questionItem,.qwen-chat-message-user,.chat-user-message-container,[data-chat$="-question"]', '.answerItem,.qwen-chat-message-assistant,.chat-assistant-message,[data-chat$="-answer"],.chat-round .chat-answers-card-wrap .qk-markdown'),
    'glm': ('https://chatglm.cn/main/alltoolsdetail', r'^/c/[\w-]+/?$', '.user-message,.question-wrap,.question-txt.dots,.chat-user,.mp-user-container', '.assistant-message,.answer-wrap,.answer-content-wrap,.chat-assistant,.mp-assistant-container'),
    'wenxin': ('https://wenxin.baidu.com/', r'^/(?:chat|conversation)/[\w-]+/?$', '[data-show-ext*="user-message"],.question-content,[class*=roleUser__]', '.answer-content,[data-role=bot],[class*=roleAssistant__]'),
    'claude': ('https://claude.ai/', r'^/chat/[\w-]+/?$', '[data-testid=user-message]', '.font-claude-response,[data-is-streaming] .standard-markdown'),
    'gemini': ('https://gemini.google.com/app', r'^/(?:u/\d+/)?app/[a-z\d_-]+/?$', 'user-query', 'model-response'),
    'grok': ('https://grok.com/', r'^/(?:c|chat)/[\w-]+/?$', '[data-testid=user-message]', '[data-testid=assistant-message]'),
}
EXTRA_HOSTS = {'kimi':['kimi.com','kimi.moonshot.cn'], 'qwen':['qianwen.com','chat.qwen.ai','www.tongyi.com'],
               'glm':['chat.z.ai'], 'wenxin':['yiyan.baidu.com','chat.baidu.com','ernie.baidu.com']}
SCRIPT = Path(__file__).with_name('site_reader.js').read_text(encoding='utf-8')
NOTE = '覆盖官网已加载的历史列表、记录或已显示的问答。较早分页、未加载的消息和附件可能缺失。'
QUERY_ROUTES = {'glm': (r'/main/(?:alltoolsdetail|gzxsdetail)(?:/[\w-]+)?/?', ['cid','conversation_id']),
                'qwen': (r'/(?:chat/?)?', ['sessionId','session_id']),
                'wenxin': (r'/(?:aichat/(?:history/?)?|chat/?)?', ['conversationId','sessionId','topicId'])}


class WaitingForHistory(RuntimeError):
    pass


class WaitingForVerification(WaitingForHistory):
    """The official page is waiting for the user to complete its access check."""


class ConversationReadError(RuntimeError):
    """The selected thread cannot be read, but this connection can still read others."""


class SafariWindow:
    """Only the dedicated window is addressed. Login belongs to Safari and the user."""
    def __init__(self, url):
        if sys.platform != 'darwin':
            raise ValueError('Safari 连接需要 macOS。')
        self.window = self.run(
            'set existingIDs to id of every window\n'
            'make new document with properties {URL:(item 1 of argv)}\nactivate\n'
            'repeat with w in windows\n'
            'if (id of w) is not in existingIDs then return id of w\n'
            'end repeat\nreturn ""', url)
        if not self.window.isdigit():
            raise RuntimeError('无法定位新打开的 Safari 窗口，请重新连接。')

    @staticmethod
    def run(body, *args):
        script = 'on run argv\ntell application "Safari"\n' + body + '\nend tell\nend run'
        try:
            proc = subprocess.run(['/usr/bin/osascript','-e',script,'--',*args],
                                  capture_output=True,text=True,timeout=65)
        except subprocess.TimeoutExpired:
            raise RuntimeError('等待 Safari 超时，请检查系统授权提示并重试。') from None
        if proc.returncode:
            if '-1743' in proc.stderr:
                raise RuntimeError('macOS 未授权启动服务的应用控制 Safari。请在系统设置 → 隐私与安全性 → 自动化中授权后重试。')
            if 'JavaScript' in proc.stderr or 'Apple Events' in proc.stderr or 'Apple 事件' in proc.stderr:
                raise RuntimeError('请在 Safari 设置 → 高级中显示网页开发者功能，然后在开发者设置中打开“允许来自 Apple 事件的 JavaScript”，再读取列表。')
            raise RuntimeError('Safari 专用窗口不可用或尚未授权，请检查窗口和 Safari 开发者设置。')
        return proc.stdout.strip()

    def evaluate(self, payload):
        # Host check happens in JS before inspecting any page DOM. The window
        # selector is fixed; no current/front-window access after opening.
        js = 'JSON.stringify((' + SCRIPT + ')(' + json.dumps(payload,ensure_ascii=True) + '))'
        raw = self.run('set targetWindow to window id ((item 1 of argv) as integer)\n'
                       'if (count tabs of targetWindow) is not 1 then return "{\\"error\\":\\"tabs\\"}"\n'
                       'return do JavaScript (item 2 of argv) in tab 1 of targetWindow', self.window, js)
        try:
            return json.loads(raw)
        except ValueError:
            raise RuntimeError('Safari 页面仍在载入，请在官网打开历史侧栏或一段对话后重试。') from None

    def visit(self, url):
        self.run('set targetWindow to window id ((item 1 of argv) as integer)\n'
                 'if (count tabs of targetWindow) is not 1 then error "window changed"\n'
                 'set URL of tab 1 of targetWindow to item 2 of argv',self.window,url)

    def close(self):
        # The user owns this Safari window even after disconnect.
        pass


class WebsiteReader:
    def __init__(self, provider, window):
        self.provider = provider
        url, path, user, assistant = SITES[provider]
        self.site = dict(hosts=[urlsplit(url).hostname,*EXTRA_HOSTS.get(provider,[])],
                         path=path,user=user,assistant=assistant,provider=provider,query_route=QUERY_ROUTES.get(provider))
        self.window = window
        self.stopped = threading.Event()
        self.targets = {}
        self.lock = threading.Lock()

    def close(self):
        self.stopped.set()
        self.window.close()

    def evaluate(self, action, **kwargs):
        if self.stopped.is_set():
            raise RuntimeError('连接已断开。')
        result = self.window.evaluate(dict(site=self.site,action=action,**kwargs))
        if result.get('error')=='tabs':
            raise RuntimeError('请在这个专用 Safari 窗口只保留要读取的聊天标签页，再点击读取列表。')
        if result.get('error')=='google':
            raise RuntimeError('Google 拒绝了此 Chromium 登录。请使用官网提供的其他登录方式，或在日常浏览器完成登录并导入导出文件。ChatGPT 和 Gemini 在 Mac 上另提供 Safari 登录。')
        return result

    def list(self, automatic=False):
        marker=secrets.token_hex(16)
        with self.lock:
            value=self.evaluate('list',marker=marker,automatic=automatic)
            if automatic and value.get('rows'):
                # History menus often hydrate after the first visible link. Use
                # the settled snapshot so early, temporary rows cannot stick.
                deadline=time.monotonic()+3
                previous=value['rows']
                stable_since=time.monotonic()
                while time.monotonic()<deadline and not self.stopped.wait(.25):
                    value=self.evaluate('list',marker=marker,automatic=True)
                    if value.get('error'):
                        break
                    if previous!=value.get('rows'):
                        previous=value.get('rows')
                        stable_since=time.monotonic()
                    elif time.monotonic()-stable_since>=.75:
                        break
            if value.get('error')=='origin':
                raise WaitingForHistory('请在打开的窗口完成官网登录，回到官网聊天页。')
            if value.get('error')=='verification':
                raise WaitingForVerification('官网正在验证访问。请在官网窗口手动完成验证。若显示「验证失败」，点击该页的刷新后重试。')
            targets={}
            for row in value.get('rows',[]):
                link=row.get('url','')
                if link:
                    parsed=urlsplit(link)
                    route=self.site['query_route']
                    query_ok=route and re.fullmatch(route[0],parsed.path) and re.fullmatch(
                        '(?:'+'|'.join(route[1])+')=[a-zA-Z0-9_-]{1,128}',parsed.query)
                    if (parsed.scheme!='https' or parsed.netloc not in self.site['hosts'] or
                        (not query_ok and parsed.path.rstrip('/').rsplit('/',1)[-1].lower() in {'new','login','signin','settings','search','history','new-chat'}) or
                        parsed.fragment or not (query_ok or (not parsed.query and re.fullmatch(self.site['path'],parsed.path,re.I)))):
                        continue
                elif row.get('live')!=marker and not (isinstance(row.get('entry'),str) and 0<len(row['entry'])<=200):
                    continue
                if link:
                    primary=self.site['hosts'][0]
                    host=primary if primary.removeprefix('www.')==parsed.netloc.removeprefix('www.') else parsed.netloc
                    cid=stable_id(self.provider,parsed._replace(netloc=host,path=parsed.path.rstrip('/')).geturl())
                else:
                    cid=stable_id(self.provider,marker,row.get('entry') or '')
                targets[cid]=dict(url=link,entry=row.get('entry'),marker=row.get('live',''),title=str(row.get('title') or '未命名会话')[:200])
            if not targets:
                raise WaitingForHistory('尚未看到历史会话。请完成登录并展开官网历史列表；也可打开一段已有对话后重新读取。')
            self.targets=targets
            return [dict(id=k,title=v['title']) for k,v in targets.items()], {'pagination_complete':False,'warnings':[NOTE]}

    def reading_order(self, sessions):
        with self.lock:
            return sorted(sessions,key=lambda s:(not self.targets.get(s['id'],{}).get('marker'), bool(self.targets.get(s['id'],{}).get('url'))))

    def read(self, sessions, check, progress):
        conversations=[]
        warnings=[NOTE]
        ordered=self.reading_order(sessions)
        with self.lock:
            if any(s['id'] not in self.targets for s in sessions):
                raise ConversationReadError('会话已变化，请重新读取列表。')
            for index, session in enumerate(ordered,1):
                check()
                target=self.targets[session['id']]
                entry=target.get('entry')
                if entry:
                    result=self.evaluate('open_entry',entry=entry)
                    if result.get('error') in ('verification','origin'):
                        raise RuntimeError('请在官网窗口完成登录或访问验证，再继续读取。')
                    if not result.get('opened'):
                        raise ConversationReadError('历史条目已变化或重名，请展开官网侧栏并重新读取列表。')
                if target['url']:
                    self.window.visit(target['url'])
                deadline=time.monotonic()+20
                previous=None
                stable_since=time.monotonic()
                while True:
                    check()
                    response=self.evaluate('read',expected=target['url'],marker=target['marker'],entry=entry)
                    turns=response.get('turns',[])
                    roles={row.get('role') for row in turns}
                    if previous!=turns:
                        stable_since=time.monotonic()
                    if turns and previous==turns and (len(roles)>1 or time.monotonic()-stable_since>=2.5):
                        break
                    if response.get('error')=='verification':
                        raise RuntimeError('官网要求访问验证。请回到官网窗口完成验证，再继续读取。')
                    if response.get('error')=='origin':
                        raise RuntimeError('打开会话时离开了该平台官网，请在官网窗口完成登录或验证后重试。')
                    if response.get('error')=='ambiguous':
                        raise ConversationReadError('网页中的消息角色标记有冲突。')
                    if target['marker'] and response.get('error')=='changed':
                        raise ConversationReadError('已打开的会话发生变化。请重新读取列表并选择。')
                    if time.monotonic()>=deadline:
                        raise ConversationReadError('无法确认所选会话及其消息角色。请打开该会话核对页面，或使用导出文件。')
                    previous=turns
                    time.sleep(.4)
                if 'user' not in roles:
                    raise ConversationReadError('只读取到助手回复，无法分析用户的提问。')
                if 'assistant' not in roles:
                    warnings.append(f'《{session["title"]}》只读取到用户提问，未识别到助手回复。')
                conv=Conversation(id=session['id'],platform=self.provider,title=session['title'])
                for i,row in enumerate(turns):
                    if row.get('role') not in ('user','assistant') or not isinstance(row.get('content'),str):
                        raise ValueError('消息缺少明确角色或正文。')
                    conv.add_message(row['role'],row['content'],created_at=row.get('created_at'),id=stable_id(conv.id,i,row['role'],row['content']),
                                     metadata={'sync_scope':'visible-website-messages','timestamp_origin':'website' if row.get('created_at') else 'unknown'})
                conversations.append(conv)
                progress(index,len(sessions))
        return conversations, {'pagination_complete':False,'warnings':warnings}


class ChromiumWindow:
    """Serialize the sync Playwright API on its owning thread."""
    def __init__(self, url, provider):
        self.history = PageHistory(provider,[urlsplit(url).hostname,*EXTRA_HOSTS.get(provider,[])])
        from concurrent.futures import ThreadPoolExecutor
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='website-reader')
        try:
            self.executor.submit(self._open, url).result()
        except Exception:
            self.executor.shutdown(wait=False)
            raise

    def _open(self, url):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError('请安装 browser 可选组件和 Chromium 后重试。') from None
        self.engine = sync_playwright().start()
        try:
            self.browser = self.engine.chromium.launch(headless=False)
            self.context = self.browser.new_context()
            self.context.on('response',self._observe)
            self.page = self.context.new_page()
            self.page.goto(url,wait_until='commit',timeout=35000)
        except Exception:
            self.engine.stop()
            raise RuntimeError('无法打开官网，请检查 Chromium 安装和网络。') from None

    def _observe(self, response):
        try:
            self.history.observe(response)
        except Exception:
            # Missing frames, navigation, and non-JSON variants fall back to the page.
            logging.getLogger(__name__).debug('History response could not be decoded')

    def _evaluate(self, payload):
        if payload['action']=='list':
            if not self.context.pages:
                raise RuntimeError('官网窗口已关闭，请重新连接。')
            if any(urlsplit(p.url).hostname=='accounts.google.com' and urlsplit(p.url).path.startswith('/v3/signin/rejected')
                   for p in self.context.pages):
                return {'error':'google'}
            # The provider can complete sign-in in a popup or replacement tab.
            pages=[p for p in self.context.pages if urlsplit(p.url).hostname in payload['site']['hosts']]
            if not pages:
                return {'error':'origin'}
            self.page=pages[-1]
        try:
            result=self.page.evaluate(SCRIPT,payload)
        except Exception:
            if self.page.is_closed():
                raise RuntimeError('官网标签页已关闭，请重新连接。') from None
            return {'error':'loading'}
        if payload['action']=='list' and 'rows' in result:
            rows=dict(self.history.catalog.get(self.page,{}))
            for row in result['rows']:
                rows[row.get('url') or row.get('live') or row.get('entry')]=row
            result['rows']=list(rows.values())
        if (payload['action']=='read' and payload.get('expected') and not result.get('error') and
            self.history.selected_url==payload['expected'] and
            thread_key(self.page.url)==thread_key(payload['expected']) and self.history.selected_turns):
            native=self.history.selected_turns
            rendered=result.get('turns',[])
            def coverage(rows):
                return (len({r['role'] for r in rows}),len(rows))
            if coverage(native)>=coverage(rendered):
                return {'turns':native}
        return result

    def evaluate(self, payload):
        try:
            return self.executor.submit(self._evaluate,payload).result()
        except RuntimeError:
            raise
        except Exception:
            raise RuntimeError('网页登录窗口已关闭或正在跳转，请回到官网后重试。') from None

    def visit(self, url):
        try:
            def navigate():
                self.history.select(self.page,url)
                self.page.goto(url,wait_until='commit',timeout=30000)
            self.executor.submit(navigate).result()
        except Exception:
            raise RuntimeError('未能打开所选会话，请检查官网登录和网络。') from None

    def _close(self):
        self.history.select(None,None)
        self.history.catalog.clear()
        self.engine.stop()

    def close(self):
        self.executor.submit(self._close)
        self.executor.shutdown(wait=False)


def open_website(provider, method):
    url=SITES[provider][0]
    window=SafariWindow(url) if method=='safari' else ChromiumWindow(url,provider)
    return WebsiteReader(provider,window)
