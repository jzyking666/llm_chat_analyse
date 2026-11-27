"""Open WebUI message trees and LibreChat sequential/recursive exports."""
import json
from pathlib import Path
from .base import Connector
from ..models import Conversation, stable_id
from ..sync.providers import timestamp


def read_export(path):
    text = path.read_text(encoding='utf-8-sig')
    if path.suffix.lower() in {'.ndjson', '.jsonl'}:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]


class WorkspaceExportConnector(Connector):
    name = 'workspace-export'
    description = 'Open WebUI chat/history.messages or LibreChat conversationId/isCreatedByUser exports.'
    suffixes = {'.json', '.ndjson', '.jsonl'}

    def can_handle(self, path):
        if not super().can_handle(path):
            return False
        try:
            data = read_export(path)
            rows = data if isinstance(data, list) else [data]
            return bool(rows) and all(isinstance(r, dict) and (
                isinstance(r.get('chat'), dict) or ('conversationId' in r and 'messages' in r)) for r in rows)
        except (OSError, ValueError):
            return False

    def import_path(self, path):
        data = read_export(path)
        rows = data if isinstance(data, list) else [data]
        result = []
        for row in rows:
            ow = isinstance(row.get('chat'), dict)
            chat = row['chat'] if ow else row
            platform = 'openwebui' if ow else 'librechat'
            cid = str(row.get('id') or row.get('conversationId') or stable_id(platform, json.dumps(chat, sort_keys=True)))
            conv = Conversation(id=cid, platform=platform, title=chat.get('title') or row.get('title') or '导出会话', source_path=str(path))
            raw = chat.get('history', {}).get('messages') if ow else None
            raw = raw if isinstance(raw, dict) else chat.get('messages', [])
            raw = list(raw.values()) if isinstance(raw, dict) else raw
            def visit(items):
                for msg in items:
                    if not isinstance(msg, dict):
                        raise ValueError('消息应为 JSON 对象')
                    role = msg.get('role') or ('user' if msg.get('isCreatedByUser') is True else 'assistant' if msg.get('isCreatedByUser') is False else None)
                    if not role:
                        raise ValueError('消息缺少明确角色')
                    conv.add_message(role, msg.get('content') or msg.get('text'),
                        id=str(msg.get('id') or msg.get('messageId') or stable_id(cid, len(conv.messages), msg.get('text'))),
                        created_at=timestamp(msg.get('timestamp') or msg.get('createdAt')),
                        model=msg.get('model'), metadata={'parent_id': msg.get('parentId') or msg.get('parentMessageId'), 'branch_policy':'all-exported'})
                    if isinstance(msg.get('children'), list):
                        visit(msg['children'])
            visit(raw)
            result.append(conv)
        return result
