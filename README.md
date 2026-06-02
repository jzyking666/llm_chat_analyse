# Chat Annual

Chat Annual turns your conversations with AI assistants into a private,
local-first annual report.

The project is built around a simple idea: import your own chat data, normalize
it into a common format, analyze patterns across time and topics, and generate a
report that feels like a "year in review" for your AI life.

## Status

This repository is an early V0 scaffold. It already includes:

- A Python CLI with no required third-party dependencies.
- Importers for generic JSON, Markdown transcripts, and ChatGPT export files.
- A normalized local JSONL message store.
- Local analytics for usage, topics, timing, platforms, models, and writing
  patterns.
- Markdown annual report generation.
- Optional OpenAI-compatible LLM summarization using aggregated stats only.

Planned connector support includes official exports, official APIs, browser
extension based capture, and provider-specific adapters where legally and
technically appropriate.

## Why Local First?

Chat logs can contain private thoughts, work details, names, code, medical
questions, and unfinished ideas. V0 keeps analysis local by default. If you opt
into LLM summarization, the CLI sends aggregate statistics rather than raw full
chat logs.

## Quick Start

Use Python 3.10 or newer.

```powershell
python -m pip install -e .
chat-annual import examples/sample_conversations.json --output .chat-annual/messages.jsonl
chat-annual report --input .chat-annual/messages.jsonl --output annual-report.md
```

You can also run the package without installing it:

```powershell
python -m chat_annual import examples/sample_conversations.json --output .chat-annual/messages.jsonl
python -m chat_annual report --input .chat-annual/messages.jsonl --output annual-report.md
```

## Import Sources

### Generic JSON

```json
{
  "conversations": [
    {
      "id": "conv_001",
      "title": "Planning a side project",
      "platform": "deepseek",
      "messages": [
        {
          "role": "user",
          "content": "Help me plan an open source project.",
          "created_at": "2026-01-15T10:30:00"
        },
        {
          "role": "assistant",
          "content": "Let's start with the user story...",
          "created_at": "2026-01-15T10:31:00",
          "model": "deepseek-chat"
        }
      ]
    }
  ]
}
```

### ChatGPT Export

Point the importer at a ChatGPT `conversations.json` export file:

```powershell
chat-annual import path\to\conversations.json --connector chatgpt-export
```

### Markdown Transcript

Markdown transcripts can use simple role prefixes:

```markdown
# My chat

User: What did I work on this year?

Assistant: You explored project ideas, learned Python, and shipped prototypes.
```

## Optional LLM Summary

Set an OpenAI-compatible endpoint and opt in with `--use-llm`:

```powershell
$env:CHAT_ANNUAL_API_KEY="..."
$env:CHAT_ANNUAL_BASE_URL="https://your-provider.example/v1"
$env:CHAT_ANNUAL_MODEL="your-model"
chat-annual report --input .chat-annual/messages.jsonl --output annual-report.md --use-llm
```

The generated request uses aggregate analytics. Raw full conversations are not
sent by V0.

## Commands

```powershell
chat-annual connectors
chat-annual import <path> --output .chat-annual/messages.jsonl
chat-annual report --input .chat-annual/messages.jsonl --output annual-report.md
```

## Project Direction

Chat Annual should become:

- Useful for personal reflection.
- Safe enough for sensitive chat archives.
- Modular enough to support Doubao, DeepSeek, Gemini, ChatGPT, Claude, local
  models, and custom workplace assistants.
- Honest about platform limitations and terms.

See [docs/ROADMAP.md](docs/ROADMAP.md) for the working roadmap.

## Development

```powershell
python -m unittest discover -s tests
```

## License

MIT. See [LICENSE](LICENSE).
