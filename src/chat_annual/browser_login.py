"""Keep official login and history reads in one browser context, on its owner thread."""
from __future__ import annotations

import queue
import copy
import re
import threading
import time
from urllib.parse import urlsplit, parse_qsl, urlencode

from .sync.transport import ENDPOINTS, DOUBAO_IM_CONTENT_TYPE, checked_payload, validate_history_path, SyncError

LOGIN_URLS = {'doubao':'https://www.doubao.com/chat/',
              'deepseek':'https://chat.deepseek.com/', 'chatgpt':'https://chatgpt.com/'}
LIST_PATHS = {'doubao':'/im/chain/recent_conv', 'deepseek':'/api/v0/chat_session/fetch_page',
              'chatgpt':'/backend-api/conversations'}


def login_rejection(provider,url):
    parsed=urlsplit(url)
    if provider=='chatgpt' and parsed.hostname=='accounts.google.com' and parsed.path.startswith('/v3/signin/rejected'):
        return 'Google 拒绝了自动控制浏览器登录。Mac 可在工作台切换到 Safari 官网窗口重新连接；也可在日常浏览器登录 ChatGPT，使用设置 → 数据控制 → 导出数据，再在本项目的文件导入入口导入 ZIP；也可使用现有登录 token。更换模型 API key 无法解决网页登录问题。'
    return None


def captured_login(provider, url, status, headers, payload):
    parsed=urlsplit(url)
    expected=urlsplit(ENDPOINTS[provider][0]).hostname
    if parsed.scheme!='https' or parsed.hostname!=expected or parsed.path!=LIST_PATHS[provider] or status!=200:
        return None
    try:
        checked=checked_payload(provider,payload)
        if provider=='doubao':
            from .sync.providers import downlink
            if not isinstance(downlink(checked,'pull_recent_conv_chain_downlink_body').get('cells'),list):
                return None
        elif not isinstance(checked.get('items' if provider=='chatgpt' else 'chat_sessions'),list):
            return None
    except (ValueError,RuntimeError,TypeError):
        return None
    headers={k.lower():v for k,v in headers.items()}
    credential=headers.get('cookie' if provider=='doubao' else 'authorization','')
    if provider=='doubao':
        # Anonymous visitors also get ttwid/device cookies and empty history lists.
        # These are not evidence of a logged-in account.
        cookies=dict(part.strip().split('=',1) for part in credential.split(';') if '=' in part)
        if not any(cookies.get(name,'').strip() for name in ('sessionid','sessionid_ss','session_id')):
            return None
    elif not re.fullmatch(r'Bearer\s+\S+',credential,re.I):
        return None
    # Keep the parameters of the successful official request, including aid,
    # device_platform, version_code and future website-specific fields. They stay
    # in memory and are sent only to this provider's fixed history origin.
    query=dict(parse_qsl(parsed.query,keep_blank_values=True))
    return credential,query


def merge_request(template, requested):
    """Retain website envelope fields while advancing our read-only cursor."""
    if not isinstance(template,dict) or not isinstance(requested,dict):
        return copy.deepcopy(requested)
    merged=copy.deepcopy(template)
    for key,value in requested.items():
        merged[key]=merge_request(merged.get(key),value)
    return merged


FETCH_HISTORY = """async ({url, headers, body, timeout}) => {
 const controller = new AbortController();
 const timer = setTimeout(() => controller.abort(), timeout);
 try {
  const response = await fetch(url, {method: body === null ? 'GET' : 'POST',
   headers, body: body === null ? undefined : JSON.stringify(body),
   credentials: 'include', redirect: 'error', mode: 'same-origin', signal: controller.signal});
  if (response.status !== 200) return {status: response.status};
  const reader = response.body.getReader(); const chunks=[]; let size=0;
  while (true) { const {done,value}=await reader.read(); if(done)break;
   size+=value.byteLength; if(size>33554432){await reader.cancel();return {oversize:true}} chunks.push(value); }
  const all = new Uint8Array(size); let offset=0;
  for(const chunk of chunks){all.set(chunk,offset);offset+=chunk.length}
  try{return {status:response.status,payload:JSON.parse(new TextDecoder().decode(all))}}
  catch(e){return {invalid_json:true}}
 } catch(e) {return {network_error:true}} finally {clearTimeout(timer)}
}"""


class BrowserHistorySession:
    """Sync request facade; all Playwright objects stay on one dedicated thread."""
    def __init__(self,provider,*,progress=None,login_timeout=300,request_timeout=45,headless=False):
        if provider not in LOGIN_URLS: raise ValueError('该平台尚未提供账号连接适配器')
        self.provider=provider
        self.progress=progress
        self.login_timeout=login_timeout
        self.request_timeout=request_timeout
        self.headless=headless
        self.ready=threading.Event()
        self.stopped=threading.Event()
        self.requests=queue.Queue()
        self.error=None
        self.thread=threading.Thread(target=self._run,daemon=True,name='browser-history-'+provider)
        self.thread.start()

    def wait_ready(self,check_cancel=None):
        while not self.ready.wait(.1):
            if check_cancel:
                try:check_cancel()
                except Exception:
                    self.close();raise
        if self.error: raise RuntimeError(self.error)
        if check_cancel:
            try:check_cancel()
            except Exception:
                self.close();raise
        return self

    def close(self):
        self.stopped.set()

    def request(self,path,*,query=None,body=None):
        validate_history_path(self.provider,path,body)
        if self.stopped.is_set(): raise SyncError(self.error or '登录窗口已关闭，请重新连接账号。')
        result=queue.Queue(maxsize=1)
        self.requests.put((path,query or {},body,result))
        deadline=time.monotonic()+self.request_timeout+15
        while time.monotonic()<deadline:
            try:
                value=result.get(timeout=.1)
                if isinstance(value,Exception): raise value
                return value
            except queue.Empty:
                if self.stopped.is_set(): raise SyncError(self.error or '登录窗口已关闭，请重新连接账号。')
        self.close()
        raise SyncError('浏览器历史请求超时，请重新连接账号。')

    def _fetch(self,page,path,query,body,request_headers,base_query,template=None):
        validate_history_path(self.provider,path,body)
        base=ENDPOINTS[self.provider][0]
        if urlsplit(page.url).scheme!='https' or urlsplit(page.url).netloc!=urlsplit(base).netloc:
            raise SyncError('登录窗口已离开对应平台官网，请回到聊天页面后重新连接。')
        params={**base_query,**query}
        url=base+path+('?' + urlencode(params) if params else '')
        headers={'Content-Type':'application/json','Accept':'application/json'}
        if self.provider=='doubao':
            headers.update({'agw-js-conv':'str','Content-Type':DOUBAO_IM_CONTENT_TYPE})
        # Browser-owned headers (especially Cookie) must come from the live
        # context. Retain application headers from the successful request.
        excluded={'cookie','host','origin','referer','content-length','connection','accept-encoding',
                  'user-agent','content-type','accept'}
        for name,value in request_headers.items():
            if name not in excluded and not name.startswith(('sec-','proxy-',':')):
                headers[name]=value
        if self.provider=='doubao':body=merge_request(template,body)
        value=page.evaluate(FETCH_HISTORY,{'url':url,'headers':headers,'body':body,'timeout':int(self.request_timeout*1000)})
        if value.get('status') in {401,403}: raise SyncError('当前浏览器登录已失效或需要验证，请在登录窗口完成验证后重新连接。')
        if value.get('status')==429: raise SyncError('网站限制请求频率，请稍后重试。')
        if value.get('oversize'): raise SyncError('历史接口单页超过 32 MiB，已停止读取。')
        if value.get('status')!=200 or 'payload' not in value:
            raise SyncError('浏览器未能读取历史，请检查登录窗口的网络或验证提示。')
        try:return checked_payload(self.provider,value['payload'])
        except SyncError as exc:
            stage='会话列表' if path==LIST_PATHS[self.provider] else '会话正文'
            raise SyncError(f'{stage}读取失败：{exc}') from None

    def _new_context(self,browser):
        return browser.new_context()

    def _run(self):
        try:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError:
                raise RuntimeError('网页登录组件未安装，请安装 browser 可选组件和 Chromium。') from None
            with sync_playwright() as playwright:
                browser=playwright.chromium.launch(headless=self.headless)
                try:
                    context=self._new_context(browser)
                    page=context.new_page()
                    found=[]
                    def response_received(response):
                        if found:return
                        parsed=urlsplit(response.url)
                        if parsed.hostname!=urlsplit(ENDPOINTS[self.provider][0]).hostname or parsed.path!=LIST_PATHS[self.provider]:return
                        try:
                            headers={k.lower():v for k,v in response.request.all_headers().items()}
                            payload=response.json()
                            result=captured_login(self.provider,response.url,response.status,headers,payload)
                            if result:
                                try:template=response.request.post_data_json
                                except Exception:template=None
                                found.append((headers,result[1],template,payload,response.request.frame.page))
                        except Exception:return
                    context.on('response',response_received)
                    if self.progress:self.progress('请在打开的官方网页完成登录；访客页面不会被视为登录成功。连接期间请保持窗口打开。')
                    try:page.goto(LOGIN_URLS[self.provider],wait_until='domcontentloaded',timeout=60000)
                    except Exception:
                        if not context.pages:raise RuntimeError('登录窗口已关闭，请重新连接。') from None
                        # A slow navigation must not immediately destroy a usable login window.
                        if self.progress:self.progress('登录页加载较慢，请在 Chromium 中检查网页并完成登录，项目会继续等待。')
                    deadline=time.monotonic()+self.login_timeout
                    last_rejection=None
                    while not found:
                        if self.stopped.is_set():return
                        if not context.pages:raise RuntimeError('登录窗口已关闭，请重新连接。')
                        if page.is_closed():page=context.pages[-1]
                        rejected=next((login_rejection(self.provider,p.url) for p in context.pages if login_rejection(self.provider,p.url)),None)
                        if rejected:
                            if self.progress and rejected!=last_rejection:self.progress(rejected)
                            deadline=time.monotonic()+self.login_timeout
                        last_rejection=rejected
                        if time.monotonic()>deadline:raise RuntimeError('等待网页登录超时，请重新连接。')
                        try:page.wait_for_timeout(100)
                        except Exception:
                            if not page.is_closed():raise
                    headers,base_query,template,initial_payload,page=found[0]
                    context.remove_listener('response',response_received)
                    # The website already fetched a valid first page. Reuse it
                    # once instead of making an unnecessary synthetic request.
                    initial_cursor=(template or {}).get('uplink_body',{}).get('pull_recent_conv_chain_uplink_body',{}).get('conv_version',0) if isinstance(template,dict) else None
                    first_page=initial_payload if self.provider=='doubao' and initial_cursor in (0,'0') else None
                    found.clear();initial_payload=None
                    self.ready.set()
                    # Browser remains alive for list pagination AND selected message reads.
                    while not self.stopped.is_set():
                        if page.is_closed():raise RuntimeError('登录窗口已关闭，请重新连接账号。')
                        try:path,query,body,result=self.requests.get_nowait()
                        except queue.Empty:
                            page.wait_for_timeout(100);continue
                        try:
                            cursor=(body or {}).get('uplink_body',{}).get('pull_recent_conv_chain_uplink_body',{}).get('conv_version')
                            if first_page is not None and path==LIST_PATHS[self.provider] and cursor in (0,'0'):
                                value=checked_payload(self.provider,first_page);first_page=None
                            else:
                                value=self._fetch(page,path,query,body,headers,base_query,
                                    template if path==LIST_PATHS[self.provider] else None)
                        except (RuntimeError,ValueError) as exc:value=exc
                        except Exception:value=SyncError('浏览器历史读取中断，请检查登录窗口后重新连接。')
                        result.put(value)
                finally:
                    browser.close()
        except Exception as exc:
            self.error=str(exc) if isinstance(exc,(RuntimeError,ValueError)) else '无法保持登录窗口，请确认 Chromium 已安装且允许打开浏览器。'
        finally:
            self.stopped.set()
            self.ready.set()


def open_browser_session(provider,*,check_cancel=None,progress=None):
    return BrowserHistorySession(provider,progress=progress).wait_ready(check_cancel)
