from __future__ import annotations

from pathlib import Path

from ..models import Conversation
from .base import Connector
from .chatgpt_export import ChatGPTExportConnector
from .generic_json import GenericJsonConnector
from .markdown import MarkdownConnector


CONNECTORS: list[Connector] = [
    ChatGPTExportConnector(),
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
        connector = _select_connector(file_path, connector_name)
        conversations.extend(connector.import_path(file_path))
    return conversations


def _collect_files(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    suffixes = {suffix for connector in CONNECTORS for suffix in connector.suffixes}
    return sorted(path for path in source.rglob("*") if path.is_file() and path.suffix.lower() in suffixes)


def _select_connector(path: Path, connector_name: str) -> Connector:
    if connector_name != "auto":
        return get_connector(connector_name)
    for connector in CONNECTORS:
        if connector.can_handle(path):
            return connector
    raise ValueError(f"No connector can handle {path}")
