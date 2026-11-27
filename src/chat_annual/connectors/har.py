"""Import captured history responses offline. Request headers/cookies are never copied."""
import base64
import json
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from .base import Connector
from ..sync.providers import deepseek_conversation, doubao_conversation, downlink
from ..sync.transport import checked_payload
from .chatgpt_export import _conversation_from_export_item


class HarConnector(Connector):
    name = 'browser-har'
    description = 'Offline ChatGPT/Claude/DeepSeek/Doubao history responses captured in browser HAR.'
    suffixes = {'.har'}

    def import_path(self, path: Path):
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        entries = data.get('log', {}).get('entries') if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise ValueError('HAR 缺少 log.entries')
        groups = {}
        for entry in entries:
            request, response = entry.get('request', {}), entry.get('response', {})
            url = urlsplit(request.get('url', ''))
            chatgpt = url.hostname in {'chatgpt.com', 'chat.openai.com'} and url.path.startswith('/backend-api/conversation/')
            claude = url.hostname == 'claude.ai' and '/chat_conversations/' in url.path and '/api/organizations/' in url.path
            if not (chatgpt or claude) and (url.hostname, url.path) not in {
                ('chat.deepseek.com', '/api/v0/chat/history_messages'),
                ('www.doubao.com', '/im/chain/single'), ('doubao.com', '/im/chain/single')}:
                continue
            if response.get('status') != 200:
                continue
            content = response.get('content', {})
            text = content.get('text')
            if not isinstance(text, str):
                raise ValueError('HAR 历史响应缺少正文，请导出包含响应内容的 HAR')
            if content.get('encoding') == 'base64':
                text = base64.b64decode(text, validate=True).decode('utf-8')
            payload = json.loads(text)
            if chatgpt:
                if not isinstance(payload, dict) or not isinstance(payload.get('mapping'), dict):
                    continue
                cid = url.path.rstrip('/').split('/')[-1]
                conv = _conversation_from_export_item(path, {**payload, 'id':cid}, 0)
            elif claude:
                if not isinstance(payload, dict) or not isinstance(payload.get('chat_messages'), list):
                    continue
                cid = payload.get('uuid') or url.path.rstrip('/').split('/')[-1]
                from ..models import Conversation
                conv = Conversation(id=str(cid), platform='claude', title=payload.get('name') or 'Claude 会话', source_path=path.name)
                for item in payload['chat_messages']:
                    conv.add_message(item.get('sender'), item.get('text') or item.get('content'), id=item.get('uuid'), created_at=item.get('created_at'))
            elif url.hostname == 'chat.deepseek.com':
                body = checked_payload('deepseek', payload)
                cid = body.get('chat_session', {}).get('id') or parse_qs(url.query).get('chat_session_id', [''])[0]
                if not cid:
                    raise ValueError('HAR 历史响应缺少会话标识')
                conv = deepseek_conversation({'id': cid}, body)
            else:
                body = checked_payload('doubao', payload)
                posted = json.loads(request.get('postData', {}).get('text', '{}'))
                params = posted.get('uplink_body', {}).get('pull_singe_chain_uplink_body', {})
                cid = params.get('conversation_id')
                if not cid:
                    raise ValueError('HAR 豆包请求缺少 conversation_id')
                page = downlink(body, 'pull_singe_chain_downlink_body', 'pull_single_chain_downlink_body')
                conv = doubao_conversation({'id': cid}, page.get('messages', []))
            key = (conv.platform, conv.id)
            if key not in groups:
                groups[key] = conv
            else:
                groups[key].messages.extend(conv.messages)
            for msg in conv.messages:
                msg.source_path = path.name
                msg.metadata['sync_scope'] = 'har-captured-pages-only'
        if not groups:
            raise ValueError('HAR 中没有可识别的 ChatGPT / Claude / DeepSeek / 豆包历史正文。只导入实际捕获的页，不会自动读取整个账号。')
        for conv in groups.values():
            unique = {m.id: m for m in conv.messages}
            conv.messages = list(unique.values())
        return list(groups.values())
