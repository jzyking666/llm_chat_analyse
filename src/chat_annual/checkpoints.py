"""Atomic local model-response checkpoints. Payload digests exclude API credentials."""
import hashlib
import json
import os
import tempfile
from pathlib import Path


class AnalysisCancelled(RuntimeError):
    pass


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    filename = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as handle:
            filename = handle.name
            json.dump(value, handle, ensure_ascii=False)
        os.replace(filename, path)
    finally:
        if filename and Path(filename).exists():
            Path(filename).unlink()


class CompletionCache:
    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)

    def key(self, config, payload):
        value = {'schema': 1, 'base_url': config.base_url, 'api_format': config.api_format, 'api_version': config.api_version,
                 'max_output_tokens': config.max_output_tokens, 'workspace_id': config.workspace_id, 'payload': payload}
        return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

    def get(self, key):
        path = self.path / (key + '.json')
        if not path.exists():
            return None
        try:
            value = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(value, dict):
                raise ValueError()
            return value
        except (ValueError, OSError):
            raise RuntimeError('分析检查点已损坏，请选择新的检查点目录后重试。') from None

    def put(self, key, value):
        atomic_json(self.path / (key + '.json'), value)
