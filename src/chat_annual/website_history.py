"""Read the history responses produced by the official chat page in this login window."""
import re
from urllib.parse import parse_qs, urlsplit

from .models import datetime_to_iso


def thread_key(url):
    """Match harmless www redirects while retaining every part of the thread route."""
    parsed = urlsplit(url)
    return parsed.scheme, parsed.netloc.removeprefix('www.'), parsed.path.rstrip('/'), parsed.query, parsed.fragment


def endpoint(provider, path):
    if provider == 'kimi':
        match = re.fullmatch(r'/apiv2/kimi\.(?:gateway\.)?chat\.v1\.ChatService/(ListChats|ListMessages)', path)
        if match:
            return 'list' if match[1] == 'ListChats' else 'detail'
    if provider == 'qwen':
        if path in ('/api/v1/session/list', '/api/v2/session/page/list', '/api/v1/chats', '/api/v2/chats'):
            return 'list'
        if path == '/api/v1/session/msg/list':
            return 'detail'
    if provider == 'claude':
        if re.fullmatch(r'/api/organizations/[\w-]+/chat_conversations', path):
            return 'list'
        if re.fullmatch(r'/api/organizations/[\w-]+/chat_conversations/[\w-]+', path):
            return 'detail'
    if provider == 'grok':
        if path == '/rest/app-chat/conversations':
            return 'list'
        if re.fullmatch(r'/rest/app-chat/conversations/[\w-]+/load-responses', path):
            return 'detail'
    return None


def items(payload, keys):
    if isinstance(payload, dict):
        payload = payload.get('data', payload)
    if isinstance(payload, dict):
        return next((payload[k] for k in keys if isinstance(payload.get(k), list)), [])
    return payload if isinstance(payload, list) else []


def list_rows(provider, origin, payload):
    route = {'kimi':'chat', 'qwen':'c' if urlsplit(origin).hostname == 'chat.qwen.ai' else 'chat',
             'claude':'chat', 'grok':'c'}[provider]
    rows = []
    for row in items(payload, ('chats','sessions','list','session_list','sessionList','conversations','items')):
        if not isinstance(row, dict):
            continue
        sid = next((str(row[k]) for k in ('session_id','sessionId','chat_id','conversationId','uuid','id')
                    if row.get(k)), '')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', sid):
            continue
        title = row.get('title') or row.get('name') or row.get('session_title') or row.get('sessionTitle')
        rows.append({'url':f'{origin}/{route}/{sid}', 'title':str(title or '未命名会话')[:200]})
    return rows


def requested_thread(provider, url, body):
    path = urlsplit(url).path
    if provider == 'claude':
        return path.rsplit('/', 1)[-1]
    if provider == 'grok':
        return path.split('/')[-2]
    fields = ('session_id','sessionId','chat_id','chatId')
    query = parse_qs(urlsplit(url).query)
    for key in fields:
        if isinstance(body,dict) and body.get(key):
            return str(body[key])
        if query.get(key):
            return query[key][0]
    return None


def turns(provider, payload):
    result = []
    def append(role, pieces, date):
        content = '\n'.join(s.strip() for s in pieces if isinstance(s,str) and s.strip())
        if role and content:
            result.append({'role':role, 'content':content, 'created_at':date})

    if provider == 'qwen':
        pairs = items(payload, ('list','record_list','recordList'))
        for pair in sorted((p for p in pairs if isinstance(p,dict)),key=lambda p: datetime_to_iso(p.get('pos') or p.get('request_timestamp')) or ''):
            date = pair.get('request_timestamp') or pair.get('create_time')
            position = str(pair.get('pos',''))
            if not date and position.isdigit() and len(position) in (10,13):
                date = position
            for role,keys in (('user',('request_messages','requestMessages')),('assistant',('response_messages','responseMessages'))):
                blocks = pair.get(keys[0]) or pair.get(keys[1]) or []
                append(role, (b.get('content') for b in blocks if isinstance(b,dict)
                             and (b.get('mime_type') or b.get('mimeType')) in ('text/plain','text/markdown','multi_load/iframe')),
                       date)
    else:
        rows = items(payload, ('messages','chat_messages','responses'))
        if provider == 'kimi':
            # ListMessages is normally newest first; timestamps take precedence.
            rows = list(reversed(rows))
            if rows and all(isinstance(r, dict) and datetime_to_iso(r.get('createTime')) for r in rows):
                rows.sort(key=lambda r: datetime_to_iso(r['createTime']))
        for row in rows:
            if not isinstance(row,dict):
                continue
            role = str(row.get('role') or row.get('sender') or '').lower().removeprefix('role_')
            role = {'user':'user','human':'user','assistant':'assistant','grok':'assistant'}.get(role)
            if provider == 'kimi':
                blocks = row.get('blocks') or []
                pieces = [b['text'].get('content') for b in blocks if isinstance(b,dict) and isinstance(b.get('text'),dict)]
            elif provider == 'claude':
                pieces = [b.get('text') for b in row.get('content') or [] if isinstance(b,dict) and b.get('type')=='text'] or [row.get('text')]
            else:
                pieces = [row.get('message')]
            append(role,pieces,row.get('created_at') or row.get('createTime') or row.get('createdAt'))
    return result


class PageHistory:
    """Retain list metadata; accept a detail response only for the selected page and ID."""
    def __init__(self, provider, hosts):
        self.provider = provider
        self.hosts = set(hosts)
        self.catalog = {}
        self.selected_page = None
        self.selected_url = None
        self.selected_turns = []

    def select(self, page, url):
        self.selected_page = page
        self.selected_url = url
        self.selected_turns = []

    def observe(self, response):
        dest = urlsplit(response.url)
        kind = endpoint(self.provider, dest.path.rstrip('/'))
        if not kind or response.status != 200 or dest.scheme != 'https':
            return
        frame = response.request.frame
        owner = urlsplit(frame.url)
        api_hosts = self.hosts | ({'chat2-api.qianwen.com','chat2.qianwen.com'} if self.provider=='qwen' else set())
        if frame != frame.page.main_frame or owner.scheme != 'https' or owner.netloc not in self.hosts or dest.netloc not in api_hosts:
            return
        if kind == 'detail':
            if frame.page != self.selected_page or not self.selected_url or thread_key(frame.url)[:2] != thread_key(self.selected_url)[:2]:
                return
            body = response.request.post_data_json if response.request.post_data else None
            selected = urlsplit(self.selected_url)
            query = parse_qs(selected.query)
            thread_id = next((query[k][0] for k in ('sessionId','session_id') if k in query), selected.path.rstrip('/').rsplit('/',1)[-1])
            if requested_thread(self.provider, response.url, body) != thread_id:
                return
        size = response.headers.get('content-length')
        if size and int(size) > 16*1024*1024:
            return
        data = response.json()
        if kind == 'list':
            params = {k:v[0] for k,v in parse_qs(dest.query).items() if v}
            if response.request.post_data:
                body = response.request.post_data_json
                if isinstance(body, dict):
                    params.update(body)
            more = any(params.get(k) for k in ('cursor','page_token','pageToken','last_id')) or (
                str(params.get('page','')).isdigit() and int(params['page']) > 1)
            if not more:
                self.catalog[frame.page] = {}
            rows = list_rows(self.provider, f'https://{owner.netloc}', data)
            self.catalog.setdefault(frame.page,{}).update((row['url'],row) for row in rows)
        else:
            parsed = turns(self.provider, data)
            if parsed:
                self.selected_turns = parsed
