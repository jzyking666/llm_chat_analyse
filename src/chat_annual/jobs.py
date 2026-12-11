"""Durable local job records. Secrets are passed only to the worker, never serialized."""
from __future__ import annotations

import json
import hashlib
import re
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path

from .checkpoints import AnalysisCancelled, CompletionCache, atomic_json
from .html_report import render_html_report
from .llm import LlmConfig
from .models import Message
from .pipeline import build_report
from .report import render_markdown_report
from .store import read_messages_jsonl, save_messages
from .sync import sync_history, SyncOptions


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def report_result(analysis, insights):
    return {'html': render_html_report(analysis, insights),
            'markdown': render_markdown_report(analysis, llm_insights=insights),
            'report': {'analysis': analysis, 'insights': insights}}


def config_metadata(config):
    return {key:getattr(config,key) for key in ('base_url','model','api_format','api_version','workspace_id','max_output_tokens')} if config else None


class JobManager:
    def __init__(self, directory, store, store_lock=None):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.store = Path(store)
        self.store_lock = store_lock or threading.RLock()
        self.lock = threading.RLock()
        self.active = {}
        for file in self.directory.glob('*/job.json'):
            try:
                job = json.loads(file.read_text())
                if job.get('state') in {'queued', 'running', 'cancelling'}:
                    job.update(state='interrupted', message='服务已重启；重新填写凭据后可继续。', updated_at=now())
                    atomic_json(file, job)
            except (OSError, ValueError):
                continue

    def path(self, job_id):
        if not re.fullmatch(r'[a-f0-9]{32}', job_id):
            raise ValueError('Invalid job id')
        path = self.directory / job_id
        if not (path/'job.json').is_file():
            raise ValueError('任务不存在')
        return path

    def get(self, job_id):
        with self.lock:
            return json.loads((self.path(job_id)/'job.json').read_text(encoding='utf-8'))

    def list(self):
        jobs = []
        with self.lock:
            for file in self.directory.glob('*/job.json'):
                try:
                    jobs.append(json.loads(file.read_text(encoding='utf-8')))
                except (ValueError, OSError):
                    continue
        return sorted(jobs, key=lambda j: j.get('created_at', ''), reverse=True)[:100]

    def update(self, job_id, **values):
        with self.lock:
            job = self.get(job_id)
            job.update(**values, updated_at=now())
            atomic_json(self.path(job_id)/'job.json', job)
            return job

    def result(self, job_id):
        if self.get(job_id)['state'] != 'completed':
            raise ValueError('任务尚未完成')
        return json.loads((self.path(job_id)/'result.json').read_text(encoding='utf-8'))

    def _ensure_idle(self):
        if self.active:
            raise ValueError('已有任务运行，请先等待完成或取消。')

    def _analysis_parameters(self, params, config, review_config=None):
        safe = {key: params[key] for key in ('year', 'mode', 'max_chars', 'max_requests', 'max_messages', 'language') if key in params}
        if safe.get('mode', 'local') != 'local':
            config.require_ready()
        if review_config:
            if safe.get('mode') != 'professional': raise ValueError('单独复核模型仅用于证据研判模式')
            review_config.require_ready()
        safe['reviewer'] = config_metadata(review_config)
        safe['model'] = config.model if safe.get('mode', 'local') != 'local' else None
        safe['base_url'] = config.base_url if safe.get('mode', 'local') != 'local' else None
        safe.update(api_format=config.api_format if safe.get('mode','local')!='local' else 'openai',
                    max_output_tokens=config.max_output_tokens, api_version=config.api_version if safe.get('mode','local')!='local' else '2026-10-21',
                    workspace_id=config.workspace_id if safe.get('mode','local')!='local' else None)
        return safe

    def create_account_analysis(self, selection, params, config, review_config=None):
        safe=self._analysis_parameters(params, config, review_config)
        sessions=selection['sessions']
        if not sessions: raise ValueError('请至少选择一段会话')
        safe['account_source']={'provider':selection['provider'], 'sessions':sessions,
                                'listing_complete':selection.get('listing_complete',False),'visible_only':selection.get('visible_only',False)}
        with self.lock:
            self._ensure_idle()
            job=self._create('analysis',safe)
            self._launch(job['id'],config=config,review_config=review_config,
                         credential=selection['credential'],query=selection.get('query'),transport=selection.get('transport'))
            return self.get(job['id'])

    def create_analysis(self, messages, params, config, review_config=None):
        safe = self._analysis_parameters(params, config, review_config)
        with self.lock:
            self._ensure_idle()
            job = self._create('analysis', safe)
            save_messages(messages, self.path(job['id'])/'input.jsonl')
            self._launch(job['id'], config=config, review_config=review_config)
            return self.get(job['id'])

    def rebuild_local(self, job_id):
        """Run the current local analysis against the exact input of a saved report."""
        with self.lock:
            self._ensure_idle()
            original = self.get(job_id)
            snapshot = self.path(job_id) / 'input.jsonl'
            if original['state'] != 'completed' or original['kind'] != 'analysis' or not snapshot.is_file():
                raise ValueError('这份报告没有可重用的本地正文快照。')
            params = original['parameters']
            local = self._analysis_parameters({'mode':'local', 'year':params.get('year')}, LlmConfig())
            if 'account_source' in params:
                local['account_source'] = params['account_source']
            messages = read_messages_jsonl(snapshot)
            job = self._create('analysis', local)
            save_messages(messages, self.path(job['id'])/'input.jsonl')
            if 'account_read' in original:
                self.update(job['id'], account_read=original['account_read'])
            self._launch(job['id'])
            return self.get(job['id'])

    def create_sync(self, provider, credential, *, options=None, query=None, conversation_ids=None):
        with self.lock:
            self._ensure_idle()
            opts = options or SyncOptions()
            opts.validate()
            job = self._create('sync', {'provider': provider, 'options': vars(opts), 'conversation_ids': conversation_ids})
            self._launch(job['id'], credential=credential, query=query)
            return self.get(job['id'])

    def _create(self, kind, params):
        job_id = secrets.token_hex(16)
        job = {'id': job_id, 'kind': kind, 'state': 'queued', 'parameters': params,
               'completed': 0, 'total': 0, 'created_at': now(), 'updated_at': now(), 'message': '等待执行'}
        atomic_json(self.directory/job_id/'job.json', job)
        return job

    def resume(self, job_id, *, config=None, credential=None, query=None, review_config=None, transport=None):
        with self.lock:
            self._ensure_idle()
            job = self.get(job_id)
            if job['state'] not in {'failed', 'cancelled', 'interrupted'}:
                raise ValueError('只能继续失败、取消或中断的任务')
            params = job['parameters']
            if job['kind'] == 'analysis' and params.get('mode', 'local') != 'local':
                if config is None:
                    raise ValueError('请重新填写模型配置及 API key')
                config.require_ready()
                if (config.base_url, config.model, config.api_format, config.max_output_tokens, config.api_version, config.workspace_id) != (params.get('base_url'), params.get('model'), params.get('api_format','openai'), params.get('max_output_tokens',8192), params.get('api_version','2026-10-21'), params.get('workspace_id')):
                    raise ValueError('续跑必须使用原模型地址和模型名称；更换模型请创建新任务。')
            if job['kind'] == 'analysis' and params.get('reviewer') != config_metadata(review_config):
                raise ValueError('续跑需要原复核模型配置与新填写的复核 key；修改复核模型请创建新任务。')
            if review_config: review_config.require_ready()
            source = params.get('account_source')
            if source and not (self.path(job_id)/'input.jsonl').exists() and not credential and transport is None and self.pending_sessions(job_id, source):
                raise ValueError('读取会话尚未完成，请重新连接原账号后继续')
            if job['kind'] == 'sync' and not credential:
                raise ValueError('请重新填写网页登录凭据')
            self.update(job_id, state='queued', message='准备继续；全量分析会复用已有检查点。')
            self._launch(job_id, config=config, credential=credential, query=query, review_config=review_config, transport=transport)
            return self.get(job_id)

    def cancel(self, job_id):
        with self.lock:
            if job_id not in self.active:
                raise ValueError('任务未运行')
            self.active[job_id].set()
            return self.update(job_id, state='cancelling', message='已请求取消；等待当前请求结束，不再发起下一次请求。')

    def _thread_file(self, job_id, session_id):
        name = hashlib.sha256(session_id.encode('utf-8')).hexdigest()
        return self.path(job_id) / 'threads' / (name + '.json')

    def pending_sessions(self, job_id, source):
        if not source.get('visible_only'):
            return source['sessions']
        return [s for s in source['sessions'] if not self._thread_file(job_id, s['id']).exists()]

    def _read_website_selection(self, job_id, source, transport, check):
        from .site_reader import ConversationReadError, NOTE

        selected = source['sessions']
        pending = self.pending_sessions(job_id, source)
        if pending and not callable(getattr(transport, 'read', None)):
            raise ValueError('请重新连接原平台账号，再继续读取剩余会话。')
        order = getattr(transport, 'reading_order', None)
        if callable(order):
            pending = order(pending)
        total = len(selected)
        completed = total - len(pending)
        unread = []
        for session in pending:
            check()
            try:
                conversations, summary = transport.read([session], check, lambda *_: None)
                rows = [m for conversation in conversations for m in conversation.messages]
                if any(m.conversation_id != session['id'] or m.platform != source['provider'] for m in rows):
                    raise ValueError('读取结果与勾选的会话不符，已停止分析')
                if not rows:
                    raise ConversationReadError('这段会话没有可识别的文本消息。')
                notes = [note for note in summary.get('warnings', []) if note and note != NOTE]
                atomic_json(self._thread_file(job_id, session['id']),
                            {'messages': [m.to_dict() for m in rows], 'warnings': notes})
            except ConversationReadError as exc:
                unread.append({'id': session['id'], 'title': session.get('title', ''), 'reason': str(exc)})
            completed += 1
            self.update(job_id, completed=completed, total=total,
                        message=f'已检查 {completed}/{total} 段会话，已读取 {completed - len(unread)} 段。')
        check()
        messages = []
        warnings = []
        # Restore the original selection order irrespective of navigation or retries.
        for session in selected:
            file = self._thread_file(job_id, session['id'])
            if file.exists():
                data = json.loads(file.read_text(encoding='utf-8'))
                messages.extend(Message.from_dict(m) for m in data['messages'])
                warnings.extend({'id': session['id'], 'title': session.get('title', ''), 'reason': note}
                                for note in data['warnings'])
        coverage = {'selected': total, 'read': total - len(unread), 'unread': unread, 'warnings': warnings}
        self.update(job_id, account_read=coverage)
        if not messages:
            reason = unread[0]['reason'] if unread else '会话没有可识别的正文。'
            raise ValueError(f'勾选的 {total} 段会话均未读到正文。{reason}')
        return messages

    def _launch(self, job_id, *, config=None, credential=None, query=None, review_config=None, transport=None):
        cancel = threading.Event()
        self.active[job_id] = cancel
        def check():
            if cancel.is_set():
                raise AnalysisCancelled('任务已取消；已完成的全量分析检查点可供续跑。')
        def progress(completed, total):
            self.update(job_id, completed=completed, total=total, message=f'已完成 {completed}' + (f' / {total}' if total else ' 个步骤'))
        def work():
            try:
                self.update(job_id, state='running', message='正在执行')
                job = self.get(job_id)
                params = job['parameters']
                check()
                if job['kind'] == 'analysis':
                    snapshot=self.path(job_id)/'input.jsonl'
                    source=params.get('account_source')
                    if source and not snapshot.exists():
                        self.update(job_id,message='正在读取所选会话…',phase='reading')
                        if source.get('visible_only'):
                            messages=self._read_website_selection(job_id, source, transport, check)
                        else:
                            conversations,summary=sync_history(source['provider'],credential,query=query,
                                session_items=source['sessions'],check_cancel=check,progress=progress,transport=transport)
                            messages=[m for c in conversations for m in c.messages]
                        check()
                        expected={(source['provider'],s['id']) for s in source['sessions']}
                        if any((m.platform,m.conversation_id) not in expected for m in messages):
                            raise ValueError('历史接口返回了未选择的会话，已停止分析')
                        if not messages: raise ValueError('所选会话没有可分析的文本消息')
                        save_messages(messages,snapshot)
                        if source.get('visible_only'):
                            for session in source['sessions']:
                                self._thread_file(job_id, session['id']).unlink(missing_ok=True)
                        self.update(job_id,phase='analyzing',completed=0,total=0,message='所选会话已读取，正在生成回顾…')
                    messages = read_messages_jsonl(self.path(job_id)/'input.jsonl')
                    kwargs = {k: params[k] for k in ('year','mode','max_chars','max_requests','max_messages','language') if k in params}
                    analysis, insights = build_report(messages, config=config, **kwargs, progress=progress,
                        cache=CompletionCache(self.directory/'ai-cache' if params.get('mode') == 'ai' else self.path(job_id)/'checkpoints'), check_cancel=check, review_config=review_config)
                    if source:
                        insights.setdefault('coverage',{}).update(
                            listing_complete=source.get('listing_complete',False),
                            note='仅分析用户勾选的会话；账号会话列表'+('已完成接口分页，仍不保证账号全部历史。' if source.get('listing_complete') else '未确认完整，可能遗漏较早会话。'))
                        if source.get('visible_only'):
                            from .site_reader import NOTE
                            insights['coverage']['note']=NOTE
                            coverage = self.get(job_id).get('account_read')
                            if coverage:
                                insights['coverage']['account_read'] = coverage
                    check()
                    result = report_result(analysis, insights)
                else:
                    conversations, summary = sync_history(params['provider'], credential,
                        options=SyncOptions(**params['options']), query=query,
                        conversation_ids=params.get('conversation_ids'), progress=progress, check_cancel=check)
                    check()
                    with self.store_lock:
                        check()
                        summary['store_messages'] = save_messages((m for c in conversations for m in c.messages), self.store, append=True)
                    result = {'sync': summary}
                atomic_json(self.path(job_id)/'result.json', result)
                finished=self.get(job_id)
                message = '已完成'
                coverage = finished.get('account_read')
                if coverage:
                    message = f"报告已生成，读到 {coverage['read']}/{coverage['selected']} 段会话。"
                    if coverage['unread'] or coverage['warnings']:
                        message += '请查看读取明细。'
                self.update(job_id, state='completed', message=message, total=finished['completed'])
            except AnalysisCancelled as exc:
                self.update(job_id, state='cancelled', message=str(exc))
            except Exception as exc:
                # No traceback, request body or credential values are recorded.
                message = str(exc) if isinstance(exc, (ValueError, RuntimeError, OSError)) else '任务失败，请检查输入格式。'
                for secret in (credential, config.api_key if config else None, review_config.api_key if review_config else None):
                    if secret:
                        message = message.replace(secret, '[credential]')
                self.update(job_id, state='failed', message=message[:1000])
            finally:
                with self.lock:
                    self.active.pop(job_id, None)
        thread = threading.Thread(target=work, name='chat-annual-' + job_id, daemon=True)
        thread.start()
