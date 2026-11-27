"""Claude export adapter; detection is based on structure, not filename."""
import json
from pathlib import Path

from ..models import Conversation, stable_id
from .base import Connector


class ClaudeExportConnector(Connector):
    name = "claude-export"
    description = "Claude conversations containing chat_messages."
    suffixes = {".json"}

    def can_handle(self, path: Path) -> bool:
        if not super().can_handle(path):
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            return isinstance(data, list) and any(isinstance(c, dict) and "chat_messages" in c for c in data)
        except (ValueError, OSError):
            return False

    def import_path(self, path: Path) -> list[Conversation]:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, list):
            raise ValueError("Claude export must be a list of conversations")
        result = []
        for index, item in enumerate(data):
            if not isinstance(item, dict) or "chat_messages" not in item:
                continue
            conv = Conversation(id=str(item.get("uuid") or stable_id("claude", index, item.get("name"))),
                                title=item.get("name") or "Claude conversation", platform="claude", source_path=str(path))
            for msg in item["chat_messages"]:
                conv.add_message(role=msg.get("sender"), content=msg.get("text") or msg.get("content"),
                                 created_at=msg.get("created_at"), model=msg.get("model"), id=msg.get("uuid"))
            result.append(conv)
        return result
