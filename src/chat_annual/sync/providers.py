"""Website protocols are experimental. Never treat incomplete pagination as a full backup."""
from __future__ import annotations

from dataclasses import dataclass, asdict
import json
import uuid
import time
from datetime import datetime

from ..models import Conversation, normalize_content, parse_datetime, stable_id
from .transport import HistoryTransport, SyncError


@dataclass
class SyncOptions:
    max_pages: int = 500
    max_conversations: int = 5000
    page_size: int = 50
    max_requests: int = 20000
    request_interval: float = 0.2

    def validate(self):
        if not 1 <= self.max_pages <= 10000 or not 1 <= self.max_conversations <= 100000 or not 1 <= self.page_size <= 100:
            raise ValueError('同步页数、会话上限或每页数量不合法')
        if not 1 <= self.max_requests <= 1000000 or not 0 <= self.request_interval <= 10:
            raise ValueError('同步请求上限或间隔不合法')


def downlink(payload, *keys):
    for root in (payload, payload.get('data', {})):
        if not isinstance(root, dict):
            continue
        body = root.get('downlink_body', root)
        if isinstance(body, dict):
            for key in keys:
                if isinstance(body.get(key), dict):
                    return body[key]
    raise SyncError('豆包历史响应结构已变化，未将空结果当作成功。')


def im_body(cmd, key, value):
    return {'cmd': cmd, 'uplink_body': {key: value}, 'sequence_id': str(uuid.uuid4()), 'channel': 2, 'version': '1'}


def has_more(body):
    value = body.get('has_more')
    if value is False or value == 0 or value == '0':
        return False
    if value is True or value == 1 or value == '1':
        return True
    raise SyncError('历史接口没有可识别的分页结束标记，无法确认完整性。')


def timestamp(value):
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return value
    if isinstance(value, (float, int)):
        if value > 100_000_000_000:
            value /= 1000
        return value if value > 0 else None
    return value


def deepseek_conversation(session, payload):
    cid = str(session['id'])
    actual = payload.get('chat_session', {})
    conv = Conversation(id=cid, title=actual.get('title') or session.get('title') or 'DeepSeek 会话',
                        platform='deepseek', source_path=f'deepseek:{cid}')
    raw = payload.get('chat_messages', payload.get('messages'))
    if not isinstance(raw, list):
        raise SyncError('DeepSeek 历史消息结构异常')
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise SyncError('DeepSeek 消息结构异常')
        if str(item.get('role') or '').lower() not in {'user', 'assistant', 'system', 'tool'}:
            raise SyncError('DeepSeek 消息角色不可识别，已停止同步。')
        if isinstance(item.get('fragments'), list):
            content = '\n'.join(str(f.get('content') or '') for f in item['fragments'] if
                                isinstance(f, dict) and f.get('type') in {'REQUEST', 'RESPONSE'})
        else:
            content = normalize_content(item.get('content'))
        conv.add_message(id=str(item.get('message_id', item.get('id', stable_id(cid, index, content)))),
                         role=item.get('role'), content=content,
                         created_at=timestamp(item.get('inserted_at') or item.get('created_at') or item.get('create_time')),
                         model=item.get('model'), metadata={'parent_id': item.get('parent_id'), 'branch_policy': 'returned-by-provider'})
    return conv


def doubao_text(item):
    blocks = item.get('content_block')
    if isinstance(blocks, list):
        texts = []
        for block in blocks:
            if not isinstance(block, dict):
                continue
            content = block.get('content', {})
            if isinstance(content, dict):
                text_block = content.get('text_block', {})
                if isinstance(text_block, dict) and isinstance(text_block.get('text'), str):
                    texts.append(text_block['text'])
        if texts:
            return '\n\n'.join(texts)
    content = item.get('content')
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
        except ValueError:
            return content
        if isinstance(parsed, dict):
            return normalize_content(parsed.get('text') or parsed.get('content'))
        return ''
    return normalize_content(content or item.get('text'))


def doubao_conversation(session, raw):
    cid = str(session['id'])
    conv = Conversation(id=cid, title=session.get('title') or '豆包会话', platform='doubao', source_path=f'doubao:{cid}')
    for index, item in enumerate(sorted(raw, key=lambda m: int(m.get('index_in_conv') or 0))):
        kind = item.get('user_type', item.get('sender_type'))
        role = item.get('role') or ({'1': 'user', '2': 'assistant'}.get(str(kind)))
        if not role:
            raise SyncError('豆包消息缺少可识别的角色，停止以防将助手内容误认作用户内容。')
        content = doubao_text(item)
        conv.add_message(id=str(item.get('message_id') or item.get('id') or stable_id(cid, index, content)),
                         role=role, content=content,
                         created_at=timestamp(item.get('create_time') or item.get('created_at')),
                         metadata={'index_in_conv': item.get('index_in_conv')})
    return conv


def sync_history(provider, credential, *, options=None, query=None, conversation_ids=None,
                 progress=None, check_cancel=None, transport=None, list_only=False, session_items=None):
    options = options or SyncOptions()
    options.validate()
    transport = transport or HistoryTransport(provider, credential, query=doubao_query(query) if provider == "doubao" else query)
    warnings, sessions, seen = [], [], set()
    listing_complete = True
    requests = 0
    def request(path, **kwargs):
        nonlocal requests
        if check_cancel:
            check_cancel()
        if requests >= options.max_requests:
            raise SyncError('同步达到请求次数上限，未写入不完整档案。')
        if requests and options.request_interval:
            time.sleep(options.request_interval)
        if check_cancel:
            check_cancel()
        requests += 1
        if progress:
            progress(requests, 0)
        return transport.request(path, **kwargs)
    def add(session):
        cid = str(session.get('id') or '')
        if not cid:
            raise SyncError('会话缺少标识，历史接口可能已变化')
        if cid in seen:
            return False
        if len(sessions) >= options.max_conversations:
            raise SyncError('达到会话数量上限；请提高上限，未写入不完整档案。')
        seen.add(cid)
        sessions.append({**session, 'id': cid})
        return True
    if session_items is not None:
        for session in session_items:
            add(session)
        warnings.append('只读取了用户选中的会话。')
    elif conversation_ids:
        for cid in conversation_ids:
            add({'id': str(cid)})
        warnings.append('仅同步了手动指定的会话，不能代表整个账号。')
    elif provider == 'chatgpt':
        offset = 0
        for page in range(options.max_pages):
            payload = request('/backend-api/conversations', query={'offset': offset, 'limit': options.page_size, 'order': 'updated'})
            rows, total = payload.get('items'), payload.get('total')
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows) or not isinstance(total, int) or total < 0:
                raise SyncError('ChatGPT 会话列表缺少可验证的 items / total，未假定历史完整。')
            added = sum(add(row) for row in rows)
            offset += len(rows)
            if offset >= total:
                break
            if not rows or not added:
                raise SyncError('ChatGPT 分页未推进，未写入部分历史。')
        else:
            raise SyncError('ChatGPT 会话列表达到页数上限')
    elif provider == 'deepseek':
        for pinned in (True, False):
            cursor = None
            for page in range(options.max_pages):
                params = {'count': options.page_size, 'lte_cursor.pinned': str(pinned).lower()}
                if cursor is not None:
                    params['lte_cursor.updated_at'] = cursor
                payload = request('/api/v0/chat_session/fetch_page', query=params)
                rows = payload.get('chat_sessions')
                if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                    raise SyncError('DeepSeek 会话列表结构异常')
                added = sum(add(row) for row in rows)
                if not has_more(payload):
                    break
                if not rows or not added:
                    if list_only and sessions:
                        listing_complete=False
                        warnings.append('DeepSeek 列表分页未推进；当前仅展示已读取的会话，可能遗漏较早记录。可选择这些会话分析，完整历史请使用官方导出。')
                        break
                    raise SyncError('DeepSeek 返回重复或空分页，无法确认完整历史；请改用官方导出。')
                next_cursor = rows[-1].get('updated_at')
                if next_cursor is None or next_cursor == cursor:
                    if list_only and sessions:
                        listing_complete=False
                        warnings.append('DeepSeek 未返回可用的下一页游标；当前列表不完整，可选择已读取会话分析。')
                        break
                    raise SyncError('DeepSeek 分页缺少有效游标；未写入不完整档案。')
                cursor = next_cursor
            else:
                if list_only and sessions:
                    listing_complete=False
                    warnings.append('DeepSeek 列表达到读取页数上限，当前列表不完整。')
                    break
                raise SyncError('DeepSeek 会话列表达到页数上限，未写入不完整档案。')
            if not listing_complete:break
    elif provider == 'doubao':
        version = 0
        for page in range(options.max_pages):
            params = {'limit': options.page_size, 'message_count_per_conv': 0, 'api_version': 1,
                      'conv_version': version, 'direction': 3 if version == 0 else 1,
                      'option': {'not_need_message': True, 'need_complete_conversation': True,
                                 'need_coco_conversation': version == 0, 'need_coco_bot': version == 0,
                                 'need_pc_pin_chain': True, 'pc_pin_query_type': 0}}
            payload = request('/im/chain/recent_conv', body=im_body(3200, 'pull_recent_conv_chain_uplink_body', params))
            body = downlink(payload, 'pull_recent_conv_chain_downlink_body')
            rows = body.get('cells')
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise SyncError('豆包会话列表结构异常')
            added = 0
            for row in rows:
                conv = row.get('conversation', {})
                added += add({'id': conv.get('conversation_id'), 'title': conv.get('name'),
                              'updated_at': timestamp(conv.get('update_time')), 'created_at': timestamp(conv.get('create_time'))})
            if not has_more(body):
                break
            if not rows or not added or not body.get('next_conv_version'):
                raise SyncError('豆包会话分页未确认结束，未写入不完整档案。')
            next_version = int(body['next_conv_version'])
            if next_version == version:
                raise SyncError('豆包会话分页游标未推进')
            version = next_version
        else:
            raise SyncError('豆包会话列表达到页数上限，未写入不完整档案。')
    else:
        raise ValueError('Unsupported website provider')
    if list_only:
        return sessions, {'provider': provider, 'requests': requests, 'pagination_complete': listing_complete,
                          'account_complete': False, 'warnings':warnings}
    conversations = []
    for session in sessions:
        if provider == 'chatgpt':
            import re
            from pathlib import Path
            from ..connectors.chatgpt_export import _conversation_from_export_item
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', session['id']):
                raise SyncError('ChatGPT 会话标识格式异常')
            payload = request('/backend-api/conversation/' + session['id'])
            if not isinstance(payload.get('mapping'), dict):
                raise SyncError('ChatGPT 会话缺少消息树')
            conversations.append(_conversation_from_export_item(Path('chatgpt:' + session['id']), {**payload, 'id':session['id']}, 0))
        elif provider == 'deepseek':
            payload = request('/api/v0/chat/history_messages', query={'chat_session_id': session['id']})
            if payload.get('has_more'):
                raise SyncError('DeepSeek 历史消息仍有后续页，当前协议不支持无损续取，请使用官方导出。')
            conversations.append(deepseek_conversation(session, payload))
        else:
            raw, ids, anchor = [], set(), 9007199254740991
            for page in range(options.max_pages):
                params = {'conversation_id': session['id'], 'anchor_index': anchor, 'conversation_type': 3,
                          'direction': 1, 'limit': options.page_size, 'ext': {}, 'filter': {'index_list': []}}
                payload = request('/im/chain/single', body=im_body(3100, 'pull_singe_chain_uplink_body', params))
                body = downlink(payload, 'pull_singe_chain_downlink_body', 'pull_single_chain_downlink_body')
                rows = body.get('messages')
                if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                    raise SyncError('豆包历史消息结构异常')
                added = 0
                for row in rows:
                    identity = str(row.get('message_id') or row.get('id') or '')
                    if not identity:
                        raise SyncError('豆包消息缺少标识')
                    if identity not in ids:
                        ids.add(identity)
                        raw.append(row)
                        added += 1
                if not has_more(body):
                    break
                indexes = [int(m['index_in_conv']) for m in rows if m.get('index_in_conv') is not None]
                next_anchor = min(indexes) - 1 if indexes else anchor
                if not added or not 0 <= next_anchor < anchor:
                    raise SyncError('豆包历史分页未推进，未将部分消息当作完整会话。')
                anchor = next_anchor
            else:
                raise SyncError('豆包历史达到页数上限，未写入不完整档案。')
            conversations.append(doubao_conversation(session, raw))
    for conv in conversations:
        conv.messages.sort(key=lambda m: parse_datetime(m.created_at) or datetime.min)
        for message in conv.messages:
            message.metadata['sync_scope'] = 'specified-conversations' if conversation_ids or session_items is not None else 'provider-history-endpoints'
    return conversations, {'provider': provider, 'conversations': len(conversations),
        'messages': sum(len(c.messages) for c in conversations), 'requests': requests,
        'pagination_complete': True, 'account_complete': False,
        'warnings': warnings + ['已读完接口返回的分页；归档/项目/已删除/不可访问会话是否包含在内由平台决定，不能据此保证账号全量。'],
        'limits': asdict(options)}


def doubao_query(extra=None):
    params = {'version_code': '20800', 'language': 'zh', 'device_platform': 'web', 'aid': '497858',
              'real_aid': '497858', 'pkg_type': 'release_version', 'region': 'CN', 'sys_region': 'CN',
              'samantha_web': '1', 'web_platform': 'browser', 'use-olympus-account': '1',
              'web_tab_id': str(uuid.uuid4())}
    if extra:
        if not isinstance(extra, dict) or any(not isinstance(k, str) or not isinstance(v, (str, int)) for k, v in extra.items()):
            raise ValueError('豆包设备参数必须是 JSON 键值对象')
        params.update(extra)
    return params
