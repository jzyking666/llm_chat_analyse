import csv
from pathlib import Path

from .base import Connector
from ..models import Conversation, stable_id


class CsvConnector(Connector):
    name = 'csv'
    description = 'UTF-8 CSV with role/content and optional conversation_id/platform/time/model columns.'
    suffixes = {'.csv'}

    def import_path(self, path: Path):
        groups = {}
        with path.open(encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            if not {'role', 'content'}.issubset(reader.fieldnames or []):
                raise ValueError('CSV 必须包含 role 和 content 列')
            for index, row in enumerate(reader):
                role = (row.get('role') or '').lower()
                if role not in {'user','assistant','human','ai','bot','model','system','tool'}:
                    raise ValueError(f'CSV 第 {index+2} 行角色无法识别')
                platform = row.get('platform') or 'unknown'
                cid = row.get('conversation_id') or stable_id(path.name)
                key = (platform, cid)
                groups.setdefault(key, Conversation(id=cid, platform=platform, title=row.get('title') or path.stem, source_path=str(path)))
                groups[key].add_message(role, row['content'], id=row.get('id') or None,
                    created_at=row.get('created_at') or row.get('timestamp'), model=row.get('model'))
        return list(groups.values())
