# Privacy

Chat Annual is designed for sensitive personal archives.

## Defaults

- Import and analysis run locally.
- Normalized chat data is written to `.chat-annual/messages.jsonl` unless the
  user chooses another path.
- Optional LLM summarization sends aggregate analytics, not raw full logs.
- The `.gitignore` excludes local stores, reports, and `.env` files.

## User Responsibilities

- Review reports before sharing them.
- Do not publish private chat archives.
- Use API keys with least privilege where possible.
- Check provider terms before using any connector that accesses a live service.

## Future Work

- Local redaction before report generation.
- PII detection.
- Per-conversation opt-out.
- Encrypted local stores.
- Fully local model support for report writing.
