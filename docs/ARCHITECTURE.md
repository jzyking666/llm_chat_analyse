# Architecture

Chat Annual is built as a small pipeline:

```text
source archive -> connector -> normalized JSONL -> analyzer -> report renderer
                                             \-> optional LLM summary
```

## Components

- `connectors`: Provider or format-specific importers.
- `models`: Shared dataclasses for conversations and messages.
- `store`: Local JSONL persistence.
- `analyzer`: Deterministic local analytics.
- `llm`: Optional OpenAI-compatible summarization.
- `report`: Markdown rendering.
- `cli`: User-facing command-line interface.

## Normalized Message

Every imported message becomes:

```json
{
  "id": "stable-message-id",
  "conversation_id": "conversation-id",
  "platform": "chatgpt",
  "role": "user",
  "content": "message text",
  "created_at": "2026-01-01T12:00:00",
  "model": "model-name",
  "title": "conversation title",
  "source_path": "path/to/source",
  "metadata": {}
}
```

This lets future connectors plug into the same analyzer without report changes.

## Safety Boundary

The project should not become a pile of brittle cookie scrapers. Provider
connectors should be ranked by safety:

1. Official export files.
2. Official APIs with user-provided access tokens.
3. Browser extension capture with explicit user consent.
4. Web automation only when allowed, documented, and isolated.

Any connector that touches credentials must avoid logging secrets and should
store nothing by default.
