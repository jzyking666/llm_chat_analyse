from pathlib import Path

from ..models import Conversation
from ..store import read_messages_jsonl
from .base import Connector


class JsonlConnector(Connector):
    name = "jsonl"
    description = "Normalized Chat Annual JSONL messages."
    suffixes = {".jsonl"}

    def import_path(self, path: Path) -> list[Conversation]:
        groups = {}
        for message in read_messages_jsonl(path):
            key = (message.platform, message.conversation_id)
            if key not in groups:
                groups[key] = Conversation(id=message.conversation_id, platform=message.platform,
                                           title=message.title or path.stem, source_path=str(path))
            groups[key].messages.append(message)
        return list(groups.values())
