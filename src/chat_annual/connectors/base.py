from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..models import Conversation


class Connector(ABC):
    name: str
    description: str
    suffixes: set[str]

    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() in self.suffixes

    @abstractmethod
    def import_path(self, path: Path) -> list[Conversation]:
        raise NotImplementedError
