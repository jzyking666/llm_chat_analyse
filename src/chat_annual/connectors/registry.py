from __future__ import annotations

from pathlib import Path
import tempfile
import zipfile

from ..models import Conversation
from .base import Connector
from .chatgpt_export import ChatGPTExportConnector
from .generic_json import GenericJsonConnector
from .markdown import MarkdownConnector
from .har import HarConnector
from .jsonl import JsonlConnector
from .claude_export import ClaudeExportConnector
from .deepseek_export import DeepSeekExportConnector
from .csv_import import CsvConnector
from .workspace_export import WorkspaceExportConnector
from .gemini_takeout import GeminiTakeoutConnector


CONNECTORS: list[Connector] = [
    ChatGPTExportConnector(),
    ClaudeExportConnector(),
    DeepSeekExportConnector(),
    WorkspaceExportConnector(),
    JsonlConnector(),
    HarConnector(),
    GeminiTakeoutConnector(),
    CsvConnector(),
    GenericJsonConnector(),
    MarkdownConnector(),
]


def get_connector(name: str) -> Connector:
    for connector in CONNECTORS:
        if connector.name == name:
            return connector
    names = ", ".join(connector.name for connector in CONNECTORS)
    raise ValueError(f"Unknown connector '{name}'. Available connectors: {names}")


def import_from_path(path: str | Path, connector_name: str = "auto") -> list[Conversation]:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(source)

    files = _collect_files(source)
    conversations: list[Conversation] = []
    for file_path in files:
        if file_path.suffix.lower() == '.zip':
            conversations.extend(_import_zip(file_path, connector_name))
            continue
        connector = _select_connector(file_path, connector_name)
        conversations.extend(connector.import_path(file_path))
    return conversations


def _collect_files(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    suffixes = {'.zip'} | {suffix for connector in CONNECTORS for suffix in connector.suffixes}
    return sorted(path for path in source.rglob("*") if path.is_file() and path.suffix.lower() in suffixes)


def _select_connector(path: Path, connector_name: str) -> Connector:
    if connector_name != "auto":
        return get_connector(connector_name)
    for connector in CONNECTORS:
        if connector.can_handle(path):
            return connector
    raise ValueError(f"No connector can handle {path}")


def _import_zip(source: Path, connector_name: str) -> list[Conversation]:
    # Read members without extractall: archive paths can never escape the temp directory.
    result = []
    with zipfile.ZipFile(source) as archive, tempfile.TemporaryDirectory() as temp:
        if 'manifest.json' in archive.namelist() and any(n.startswith('chat_sessions/') for n in archive.namelist()):
            import json
            if archive.getinfo('manifest.json').file_size > 4096:
                raise ValueError('Invalid DeepSeek manifest size')
            manifest = json.loads(archive.read('manifest.json'))
            if manifest.get('export_format_version') != 3:
                raise ValueError('Only DeepSeek export format v3 is supported')
        members = [m for m in archive.infolist() if not m.is_dir() and
                   Path(m.filename).suffix.lower() in {'.json', '.jsonl', '.ndjson', '.csv', '.md', '.txt', '.har'} and
                   not any(p.startswith('.') or p == '__MACOSX' for p in Path(m.filename).parts)]
        if sum(m.file_size for m in members) > 256 * 1024 * 1024:
            raise ValueError('ZIP text members exceed the 256 MiB import limit')
        # Official ChatGPT/Claude bundles include unrelated JSON (feedback/settings).
        # If their primary payload is present, import that payload alone.
        primaries = []
        for member in members:
            if Path(member.filename).name == 'conversations.json':
                import json
                data = json.loads(archive.read(member))
                if isinstance(data, list) and any(isinstance(c, dict) and
                        ('mapping' in c or 'chat_messages' in c) for c in data):
                    primaries.append(member)
        if primaries:
            members = primaries
        for index, member in enumerate(members):
            if member.filename in {'manifest.json', 'chat_session_index.json'}:
                continue
            target = Path(temp) / str(index) / Path(member.filename).name
            target.parent.mkdir()
            target.write_bytes(archive.read(member))
            try:
                imported = _select_connector(target, connector_name).import_path(target)
            except ValueError:
                # Official exports also contain settings/profile JSON, which is not chat data.
                if Path(member.filename).name.lower() in {'user.json', 'users.json', 'settings.json', 'profile.json'}:
                    continue
                raise
            for conv in imported:
                conv.source_path = f'{source}!{member.filename}'
                for message in conv.messages:
                    message.source_path = conv.source_path
            result.extend(imported)
    if not result:
        raise ValueError('ZIP contains no supported conversations')
    return result
