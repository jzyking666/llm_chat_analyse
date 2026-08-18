# Chat Annual

Chat Annual turns your conversations with AI assistants into a private,
local-first annual report.

The project is built around a simple idea: import your own chat data, normalize
it into a common format, analyze patterns across time and topics, and generate a
report that feels like a "year in review" for your AI life.

## Status

This repository is an early but runnable V0.2. It includes:

- A Python CLI with no required third-party dependencies.
- Importers for generic JSON, Markdown transcripts, and ChatGPT export files.
- A normalized local JSONL message store.
- Local analytics for usage, topics, timing, platforms, models, high scores, and
  writing patterns.
- A self-contained Wrapped-style HTML annual report with SVG charts and share
  card styling.
- Markdown report generation for lightweight output.
- Optional OpenAI-compatible LLM analysis.
- Two privacy modes: aggregate-only by default, sampled content only with an
  explicit opt-in flag.

Planned connector support includes official exports, official APIs, browser
extension based capture, and provider-specific adapters where legally and
technically appropriate.

## Why Local First?

Chat logs can contain private thoughts, work details, names, code, medical
questions, and unfinished ideas. Chat Annual keeps import and deterministic
analysis local by default. If you opt into LLM analysis, the default request uses
aggregate statistics only. If you also pass `--llm-include-content`, the CLI sends
sampled, truncated, redacted message excerpts for deeper content analysis.

## Quick Start

Use Python 3.10 or newer.

```powershell
python -m pip install -e .
chat-annual import examples/sample_conversations.json --output .chat-annual/messages.jsonl
chat-annual report --input .chat-annual/messages.jsonl --output annual-report.html
```

You can also run the package without installing it:

```powershell
$env:PYTHONPATH="src"
python -m chat_annual import examples/sample_conversations.json --output .chat-annual/messages.jsonl
python -m chat_annual report --input .chat-annual/messages.jsonl --output annual-report.html
```

Generate Markdown instead:

```powershell
chat-annual report --format markdown --output annual-report.md
```

## LLM Analysis

Chat Annual supports OpenAI-compatible `/chat/completions` APIs. Set these
environment variables:

```powershell
$env:CHAT_ANNUAL_API_KEY="..."
$env:CHAT_ANNUAL_BASE_URL="https://your-provider.example/v1"
$env:CHAT_ANNUAL_MODEL="your-model"
```

Then run aggregate-only LLM analysis:

```powershell
chat-annual report --use-llm --output annual-report.html
```

For deeper analysis, explicitly opt in to sending sampled chat excerpts:

```powershell
chat-annual report --use-llm --llm-include-content --output annual-report.html
```

You can tune the sample size:

```powershell
chat-annual report --use-llm --llm-include-content --llm-max-messages 120 --llm-max-chars 20000
```

You can also pass provider details directly:

```powershell
chat-annual report --use-llm --llm-base-url https://api.deepseek.com/v1 --llm-model deepseek-chat --llm-api-key "..."
```

### Privacy Modes

- `--use-llm`: sends aggregate analytics only.
- `--use-llm --llm-include-content`: sends sampled, truncated, redacted message
  excerpts plus aggregate analytics.
- No LLM flags: sends nothing over the network.

The redaction pass masks emails, URLs, obvious API keys, token-like long strings,
and secret assignment patterns. It is helpful, not perfect. Review your provider
choice and privacy needs before enabling content-aware analysis.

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

## Commands

```powershell
chat-annual connectors
chat-annual import <path> --output .chat-annual/messages.jsonl
chat-annual report --input .chat-annual/messages.jsonl --format html --output annual-report.html
chat-annual report --input .chat-annual/messages.jsonl --format markdown --output annual-report.md
```

## HTML Report

The HTML report is a self-contained file with inline CSS, inline JavaScript, and
SVG charts. It is designed to feel closer to a Wrapped-style story than a plain
analytics dashboard: big numbers, narrative sections, theme cards, high scores,
and a share-card style panel.

The template requests Google Fonts when opened online, but falls back to local
fonts if offline.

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
$env:PYTHONPATH="src"
python -m unittest discover -s tests
```

Or install editable first:

```powershell
python -m pip install -e .
python -m unittest discover -s tests
```

## License

MIT. See [LICENSE](LICENSE).
