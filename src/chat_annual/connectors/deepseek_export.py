"""DeepSeek v3 session JSON adapter, based on the official chat-demo format.

https://github.com/deepseek-ai/chat-demo/blob/main/src/services/chat/history/format.ts
Imports text across all branches; reasoning, tools and attachments are excluded.
"""
import json
from pathlib import Path

from ..models import Conversation
from .base import Connector


class DeepSeekExportConnector(Connector):
    name = 'deepseek-export'
    description = 'DeepSeek v3 sessions with fragments and inserted_at.'
    suffixes = {'.json'}

    def can_handle(self, path: Path) -> bool:
        if not super().can_handle(path):
            return False
        try:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            return isinstance(data, dict) and isinstance(data.get('messages'), list) and (
                'current_message_id' in data or any('fragments' in m for m in data['messages'] if isinstance(m, dict)))
        except (OSError, ValueError):
            return False

    def import_path(self, path: Path) -> list[Conversation]:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict) or not isinstance(data.get('messages'), list):
            raise ValueError('Expected a DeepSeek session with messages')
        if not data.get('id'):
            raise ValueError('DeepSeek session is missing its id')
        conv = Conversation(id=str(data['id']), title=data.get('title') or 'DeepSeek conversation',
                            platform='deepseek', source_path=str(path),
                            metadata={'branch_policy': 'all', 'current_message_id': data.get('current_message_id')})
        for msg in data['messages']:
            if not isinstance(msg, dict):
                raise ValueError('DeepSeek message must be an object')
            text = '\n'.join(str(f.get('content', '')) for f in msg.get('fragments', [])
                             if isinstance(f, dict) and f.get('type') in {'REQUEST', 'RESPONSE'})
            conv.add_message(id=str(msg['id']), role=msg.get('role'), content=text,
                             created_at=msg.get('inserted_at'),
                             metadata={'parent_id': msg.get('parent_id'), 'status': msg.get('status'),
                                       'branch_policy': 'all'})
        return [conv]
