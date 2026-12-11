"""Loopback-only UI. API keys live only in the analysis request; no telemetry/CDN."""
from __future__ import annotations

import base64
import json
import secrets
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie, CookieError
from pathlib import Path

from .connectors import import_from_path
from .deep_analysis import full_analysis_plan
from .html_report import render_html_report
from .reading_report import render_reading_report
from .llm import LlmConfig
from .pipeline import build_report, select_messages
from .report import render_markdown_report
from .store import read_messages_jsonl, save_messages
from .jobs import JobManager
from .sync import SyncOptions
from .platforms import PLATFORMS, platform_catalog
from .professional import professional_plan
from .ai_recap import ai_plan
from .capture_bundle import extension_zip
from .connectors.mapped_json import import_mapped_json
from .connections import AccountConnections
from . import __version__

MAX_BODY = 64 * 1024 * 1024


def reviewer_from_data(data):
    raw=data.get('reviewer')
    if not raw: return None
    if not isinstance(raw,dict): raise ValueError('复核模型配置应是对象')
    return LlmConfig(api_key=raw.get('api_key'),base_url=raw.get('base_url'),model=raw.get('model'),
                     api_format=raw.get('api_format','openai'),api_version=raw.get('api_version') or '2026-10-21',
                     workspace_id=raw.get('workspace_id') or None,max_output_tokens=int(raw.get('max_output_tokens',8192)))


def make_server(store_path, port=8765):
    store = Path(store_path)
    token = secrets.token_urlsafe(32)
    reader_token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    jobs = JobManager(store.parent / 'jobs', store, lock)
    accounts = AccountConnections()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Requests may contain archive names; never log bodies or credentials.

        def send(self, status, body, content_type='application/json; charset=utf-8'):
            data = body if isinstance(body, bytes) else body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Frame-Options', 'DENY')
            if self.path == '/' and status == 200:
                self.send_header('Set-Cookie', f'AnnualReader{self.server.server_port}={reader_token}; Path=/reports/; HttpOnly; SameSite=Strict')
            self.end_headers()
            self.wfile.write(data)

        def trusted(self):
            host = self.headers.get('Host', '')
            allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            origin = self.headers.get('Origin')
            return host in allowed and (not origin or origin == 'http://' + host)

        def do_GET(self):
            if not self.trusted():
                self.send(403, '{"error":"Invalid host/origin"}')
                return
            if self.path.startswith('/reports/'):
                cookies = SimpleCookie()
                try:
                    cookies.load(self.headers.get('Cookie', ''))
                except CookieError:
                    pass
                reader = cookies.get(f'AnnualReader{self.server.server_port}')
                if not reader or not secrets.compare_digest(reader.value.encode(), reader_token.encode()):
                    self.send(403, '<meta charset="utf-8"><a href="/">请先打开本机工作台，再点击查看报告。</a>', 'text/html; charset=utf-8')
                    return
                job_id = self.path.removeprefix('/reports/').removesuffix('.html')
                try:
                    saved = jobs.result(job_id)['report']
                    page = render_reading_report(saved['analysis'], saved['insights'], workspace=True)
                except (ValueError, OSError, KeyError):
                    self.send(404, '<meta charset="utf-8"><a href="/">报告尚未生成或已移除，返回工作台</a>', 'text/html; charset=utf-8')
                    return
                self.send(200, page, 'text/html; charset=utf-8')
                return
            if self.path.startswith('/api/connections/'):
                if not secrets.compare_digest(self.headers.get('X-Session-Token',''),token):
                    self.send(403,'{"error":"Invalid session"}')
                    return
                try:
                    parts=self.path.strip('/').split('/')
                    if len(parts)!=3: raise ValueError('Unknown connection route')
                    self.send(200,json.dumps(accounts.status(parts[2]),ensure_ascii=False))
                except (ValueError,RuntimeError) as exc:
                    self.send(400,json.dumps({'error':str(exc)},ensure_ascii=False))
                return
            if self.path.startswith('/api/jobs'):

                if not secrets.compare_digest(self.headers.get('X-Session-Token', ''), token):
                    self.send(403, '{"error":"Invalid session"}')
                    return
                try:
                    parts = self.path.strip('/').split('/')
                    if len(parts) == 2:
                        result = {'jobs': jobs.list()}
                    elif len(parts) == 3:
                        result = jobs.get(parts[2])
                    elif len(parts) == 4 and parts[3] == 'result':
                        result = jobs.result(parts[2])
                        if 'report' in result:
                            saved = result['report']
                            result['html'] = render_html_report(saved['analysis'], saved['insights'])
                    elif len(parts) == 5 and parts[3] == 'evidence':
                        result = jobs.result(parts[2])
                        ref = parts[4]
                        if ref not in result.get('report', {}).get('insights', {}).get('evidence_index', {}):
                            raise ValueError('报告中没有该证据索引')
                        job = jobs.get(parts[2])
                        selected = select_messages(read_messages_jsonl(jobs.path(parts[2])/'input.jsonl'), job['parameters'].get('year'))
                        result = {'ref': ref, 'message': selected[int(ref[1:]) - 1].to_dict()}
                    else:
                        raise ValueError('Unknown job route')
                    self.send(200, json.dumps(result, ensure_ascii=False))
                except (ValueError, OSError, KeyError, IndexError) as exc:
                    self.send(400, json.dumps({'error': str(exc)}, ensure_ascii=False))
                return
            if self.path == '/':
                page = Path(__file__).with_name('web.html').read_text(encoding='utf-8')
                self.send(200, page.replace('__SESSION_TOKEN__', token), 'text/html; charset=utf-8')
            elif self.path == '/app.js':
                self.send(200, Path(__file__).with_name('web.js').read_text(encoding='utf-8'), 'text/javascript; charset=utf-8')
            elif self.path == '/api/platforms':
                self.send(200, json.dumps({'platforms': platform_catalog()}, ensure_ascii=False))
            elif self.path == '/browser-extension.zip':
                self.send(200, extension_zip(), 'application/zip')
            elif self.path == '/api/runtime':
                self.send(200,json.dumps({'version':__version__,'browser_history_protocol':5,'report_reader':1,'website_reader':3,'bounded_ai':1}))
            elif self.path == '/api/status':
                with lock:
                    messages = read_messages_jsonl(store) if store.exists() else []
                self.send(200, json.dumps({'messages': len(messages),
                    'years': sorted({int(m.created_at[:4]) for m in messages if m.created_at})}))
            else:
                self.send(404, '{"error":"Not found"}')

        def do_POST(self):
            if not self.trusted() or not secrets.compare_digest(self.headers.get('X-Session-Token', ''), token):
                self.send(403, '{"error":"Invalid session/origin"}')
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= MAX_BODY:
                    self.send(413, '{"error":"请求不得超过 64 MiB"}')
                    return
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError('Expected a JSON object')
                if self.path == '/api/connections':
                    result=accounts.connect(data.get('provider'),data.get('credential',''),data.get('query'),data.get('method','credential'))
                elif self.path.startswith('/api/connections/'):
                    parts=self.path.strip('/').split('/')
                    if len(parts)!=4 or parts[3] not in {'disconnect','retry'}: raise ValueError('Unknown connection action')
                    result=accounts.retry(parts[2]) if parts[3]=='retry' else accounts.disconnect(parts[2])
                elif self.path == '/api/import':
                    imported = []
                    with tempfile.TemporaryDirectory() as temp:
                        for index, file in enumerate(data.get('files', [])):
                            path = Path(temp) / str(index) / Path(file['name']).name
                            path.parent.mkdir()
                            path.write_bytes(base64.b64decode(file['data'], validate=True))
                            conversations = import_mapped_json(path, data['mapping']) if data.get('mapping') else import_from_path(path)
                            for conv in conversations:
                                for message in conv.messages:
                                    if message.source_path:
                                        message.source_path = message.source_path.replace(str(path), path.name, 1)
                                    imported.append(message)
                    if not imported:
                        raise ValueError('未找到可导入的消息')
                    if data.get('platform'):
                        for message in imported:
                            message.platform = str(data['platform'])[:80]
                    with lock:
                        count = save_messages(imported, store, append=True)
                    result = {'messages': count}
                elif self.path == '/api/sync':
                    provider = data.get('provider')
                    if provider not in {p.id for p in PLATFORMS if p.credential_sync}:
                        raise ValueError('请选择支持的网页平台')
                    result = jobs.create_sync(provider, data.get('credential', ''),
                        query=data.get('query'), conversation_ids=data.get('conversation_ids'),
                        options=SyncOptions(max_pages=int(data.get('max_pages', 500)),
                            max_conversations=int(data.get('max_conversations', 5000))))
                elif self.path.startswith('/api/jobs/'):
                    parts = self.path.strip('/').split('/')
                    if len(parts) != 4:
                        raise ValueError('Unknown job route')
                    if parts[3] == 'cancel':
                        result = jobs.cancel(parts[2])
                    elif parts[3] == 'rebuild-local':
                        result = jobs.rebuild_local(parts[2])
                    elif parts[3] == 'resume':
                        job = jobs.get(parts[2])
                        if job['kind'] == 'analysis' and job['parameters'].get('mode') in {'ai', 'sample', 'full', 'professional'} and data.get('consent') is not True:
                            raise ValueError('续跑仍需明确同意发送正文')
                        credential,query=data.get('credential'),data.get('query')
                        transport=None
                        source=job['parameters'].get('account_source')
                        if source and not (jobs.path(parts[2])/'input.jsonl').exists():
                            pending = jobs.pending_sessions(parts[2], source)
                            if pending:
                                selection=accounts.selected(data.get('connection_id'),[s['id'] for s in pending])
                                if selection['provider']!=source['provider']: raise ValueError('请连接原平台账号')
                                credential,query=selection['credential'],selection['query']
                                transport=selection.get('transport')
                        result = jobs.resume(parts[2], credential=credential, query=query, transport=transport, review_config=reviewer_from_data(data),
                            config=LlmConfig(api_key=data.get('api_key'), base_url=data.get('base_url'), model=data.get('model'),
                                api_format=data.get('api_format','openai'), max_output_tokens=int(data.get('max_output_tokens',8192)),
                                api_version=data.get('api_version') or '2026-10-21', workspace_id=data.get('workspace_id') or None))
                    else:
                        raise ValueError('Unknown job action')
                elif self.path in {'/api/plan', '/api/analyze', '/api/analysis-jobs'}:
                    with lock:
                        messages = read_messages_jsonl(store) if store.exists() and not data.get('connection_id') else []
                    year = int(data['year']) if data.get('year') else None
                    max_chars = int(data.get('max_chars', 12000))
                    if self.path == '/api/plan':
                        if data.get('mode') == 'ai':
                            result = ai_plan(select_messages(messages, year), max_chars, int(data.get('max_output_tokens',2400)))
                        else:
                            result = (professional_plan if data.get('mode') == 'professional' else full_analysis_plan)(select_messages(messages, year), max_chars)
                    else:
                        mode = data.get('mode', 'local')
                        if mode in {'ai', 'sample', 'full', 'professional'} and data.get('consent') is not True:
                            raise ValueError('发送聊天正文需要明确勾选同意')
                        # No environment fallback in the UI: the destination shown is the destination used.
                        config = LlmConfig(api_key=data.get('api_key'), base_url=data.get('base_url'), model=data.get('model'),
                            api_format=data.get('api_format','openai'), max_output_tokens=int(data.get('max_output_tokens',8192)),
                            api_version=data.get('api_version') or '2026-10-21', workspace_id=data.get('workspace_id') or None)
                        if self.path == '/api/analysis-jobs':
                            params={'year': year, 'mode': mode,'max_chars':max_chars,'max_requests':int(data.get('max_requests',80))}
                            if data.get('connection_id'):
                                selection=accounts.selected(data['connection_id'],data.get('selected_ids'))
                                result=jobs.create_account_analysis(selection,params,config,review_config=reviewer_from_data(data))
                            else:
                                result = jobs.create_analysis(messages,params,config,review_config=reviewer_from_data(data))
                            self.send(202, json.dumps(result, ensure_ascii=False))
                            return
                        analysis, insights = build_report(messages, year=year, mode=mode, config=config,
                            max_chars=max_chars, max_requests=int(data.get('max_requests', 80)), review_config=reviewer_from_data(data))
                        result = {'html': render_html_report(analysis, insights),
                                  'markdown': render_markdown_report(analysis, llm_insights=insights),
                                  'report': {'analysis': analysis, 'insights': insights}}
                else:
                    self.send(404, '{"error":"Not found"}')
                    return
                self.send(200, json.dumps(result, ensure_ascii=False))
            except (ValueError, OSError, RuntimeError, KeyError, TypeError, zipfile.BadZipFile) as exc:
                # Provider response bodies are deliberately not included in errors.
                self.send(400, json.dumps({'error': str(exc)}, ensure_ascii=False))

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    server.jobs = jobs
    server.accounts = accounts
    return server


def serve(store_path, port=8765):
    server = make_server(store_path, port)
    print(f'Chat Annual: http://127.0.0.1:{server.server_port}  (Ctrl+C to stop)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.accounts.close()
        server.server_close()
