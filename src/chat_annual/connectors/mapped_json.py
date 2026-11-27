"""Declarative JSON paths for archives from platforms without a native adapter; no eval."""
import json
from pathlib import Path
from ..models import Conversation, stable_id


def value_at(item, path, default=None):
    if path in (None, ''):
        return item if path == '' else default
    for part in str(path).split('.'):
        if isinstance(item, dict) and part in item:
            item = item[part]
        elif isinstance(item, list) and part.isdigit() and int(part) < len(item):
            item = item[int(part)]
        else:
            return default
    return item


def import_mapped_json(path, mapping):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    return conversations_from_mapping(data, mapping, str(path))


def conversations_from_mapping(data, mapping, source='mapped-json'):
    if not isinstance(mapping, dict):
        raise ValueError('字段映射必须是 JSON 对象')
    rows = value_at(data, mapping.get('conversations', ''), [])
    if not isinstance(rows, list):
        raise ValueError('会话路径必须指向数组；单会话可用 [conversation] 包装')
    result = []
    for index, row in enumerate(rows):
        cid = value_at(row, mapping.get('conversation_id')) or stable_id('mapped', json.dumps(row, ensure_ascii=False, sort_keys=True))
        conv = Conversation(id=str(cid), title=str(value_at(row, mapping.get('title')) or f'会话 {index+1}'),
                            platform=str(mapping.get('platform') or 'custom'), source_path=source)
        messages = value_at(row, mapping.get('messages', 'messages'))
        if not isinstance(messages, list):
            raise ValueError(f'会话 {index+1} 的消息路径不是数组')
        for item in messages:
            original = str(value_at(item, mapping.get('role','role')) or '')
            role = mapping.get('role_map', {}).get(original, original).lower()
            if role not in {'user','assistant','human','ai','bot','model','system','tool'}:
                raise ValueError('未知消息角色，请显式配置 role_map，避免把助手内容当作用户内容')
            content = value_at(item, mapping.get('content','content'))
            if content is None:
                raise ValueError('消息缺少映射的正文，未静默丢弃该消息')
            conv.add_message(role, content, id=value_at(item, mapping.get('message_id')),
                             created_at=value_at(item, mapping.get('created_at')),
                             model=value_at(item, mapping.get('model')),
                             metadata={'sync_scope': 'mapped-archive'})
        result.append(conv)
    return result
