"""Credentials may go only to fixed read-only history endpoints; redirects are denied."""
import json
import socket
import re
import urllib.error
import urllib.request
from urllib.parse import urlencode


class SyncError(RuntimeError):
    pass


ENDPOINTS = {
    'chatgpt': ('https://chatgpt.com', {'/backend-api/conversations'}),
    'deepseek': ('https://chat.deepseek.com', {'/api/v0/chat_session/fetch_page', '/api/v0/chat/history_messages'}),
    'doubao': ('https://www.doubao.com', {'/im/chain/recent_conv', '/im/chain/single'}),
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class HistoryTransport:
    def __init__(self, provider, credential, *, query=None, timeout=45):
        if provider not in ENDPOINTS:
            raise ValueError('Unsupported website provider')
        credential = credential.strip()
        if not credential or any(not 32 <= ord(c) <= 126 for c in credential):
            raise ValueError('请提供有效的单行网页登录凭据')
        self.provider = provider
        self.query = dict(query or {})
        self.timeout = timeout
        self.headers = {'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0',
                        'Content-Type': 'application/json', 'Referer': ENDPOINTS[provider][0] + '/'}
        if provider in {'deepseek', 'chatgpt'}:
            self.headers.update({'Authorization': credential if credential.lower().startswith('bearer ') else 'Bearer ' + credential,
                                 **({'x-client-platform': 'web', 'x-client-locale': 'zh_CN',
                                 'x-client-version': '1.0.0-always', 'x-client-bundle-id': 'com.deepseek.chat'} if provider == 'deepseek' else {})})
        else:
            self.headers.update({'Cookie': credential, 'Origin': ENDPOINTS[provider][0], 'agw-js-conv': 'str'})
        self.opener = urllib.request.build_opener(NoRedirect)

    def request(self, path, *, query=None, body=None):
        base, allowed = ENDPOINTS[self.provider]
        chatgpt_history = self.provider == 'chatgpt' and re.fullmatch(r'/backend-api/conversation/[A-Za-z0-9_-]{1,128}', path)
        if path not in allowed and not chatgpt_history:
            raise ValueError('Only read-only history endpoints are allowed')
        if self.provider != 'doubao' and body is not None:
            raise ValueError('This history adapter only permits GET requests')
        params = {**self.query, **(query or {})}
        url = base + path + ('?' + urlencode(params) if params else '')
        req = urllib.request.Request(url, headers=self.headers,
            data=json.dumps(body).encode() if body is not None else None,
            method='POST' if body is not None else 'GET')
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                if response.status != 200:
                    raise SyncError('网站要求浏览器验证，请使用官方导出或 HAR 离线导入。')
                raw = response.read(32 * 1024 * 1024 + 1)
                if len(raw) > 32 * 1024 * 1024:
                    raise SyncError('历史接口单页超过 32 MiB，已停止同步。')
                payload = json.loads(raw)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise SyncError('网页登录凭据已过期、权限不足或需要浏览器验证，请重新获取凭据或使用文件导入。') from None
            if exc.code == 429:
                raise SyncError('网站限制请求频率，请稍后重试。') from None
            raise SyncError(f'历史读取失败（HTTP {exc.code}）；未保存凭据。') from None
        except (urllib.error.URLError, socket.timeout, OSError):
            raise SyncError('无法连接历史接口，请检查网络后重试。') from None
        except (ValueError, UnicodeError):
            raise SyncError('网站返回了非 JSON 数据，可能需要浏览器验证或接口已变化。') from None
        return checked_payload(self.provider, payload)


def checked_payload(provider, payload):
    if not isinstance(payload, dict):
        raise SyncError('历史接口返回结构异常')
    if provider == 'chatgpt':
        if 'detail' in payload and 'mapping' not in payload and 'items' not in payload:
            raise SyncError('ChatGPT 拒绝了历史请求，请使用官方导出或浏览器捕获。')
        return payload
    if provider == 'deepseek':
        if payload.get('code', 0) != 0:
            raise SyncError('DeepSeek 拒绝了历史请求，请检查网页登录 token 是否有效。')
        data = payload.get('data')
        if not isinstance(data, dict) or data.get('biz_code', 0) != 0 or not isinstance(data.get('biz_data'), dict):
            raise SyncError('DeepSeek 历史响应无有效 biz_data；请检查凭据或接口版本。')
        return data['biz_data']
    if payload.get('status_code', 0) not in (0, '0'):
        raise SyncError('豆包拒绝了历史请求，请检查完整 Cookie 和设备参数。')
    return payload
