# Architecture

Chat Annual is built as a small pipeline:

```text
source archive -> connector -> normalized JSONL -> analyzer -> report renderer
                                             \-> optional LLM insight generator
```

## Components

- `connectors`: Provider or format-specific importers.
- `models`: Shared dataclasses for conversations and messages.
- `store`: Local JSONL persistence.
- `analyzer`: Deterministic local analytics.
- `llm`: Optional OpenAI-compatible structured insight generation.
- `report`: Markdown rendering.
- `html_report`: Self-contained Wrapped-style HTML rendering with inline SVG.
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

## LLM Insight Modes

The CLI supports two LLM modes:

1. Aggregate-only: `--use-llm` sends deterministic analytics only.
2. Sampled-content: `--use-llm --llm-include-content` sends aggregate analytics
   plus sampled, truncated, redacted message excerpts.

The LLM is asked to return structured JSON with:

- Annual title and tagline.
- Narrative summary.
- Persona label.
- Themes.
- Achievements.
- Surprising patterns.
- Recommendations.
- Share-card copy.

## Safety Boundary

The project should not become a pile of brittle cookie scrapers. Provider
connectors should be ranked by safety:

1. Official export files.
2. Official APIs with user-provided access tokens.
3. Browser extension capture with explicit user consent.
4. Web automation only when allowed, documented, and isolated.

Any connector that touches credentials must avoid logging secrets and should
store nothing by default.
