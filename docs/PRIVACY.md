# Privacy

Chat Annual is designed for sensitive personal archives.

## Defaults

- Import and deterministic analysis run locally.
- Normalized chat data is written to `.chat-annual/messages.jsonl` unless the
  user chooses another path.
- The default HTML and Markdown reports require no network calls.
- Optional LLM analysis sends aggregate analytics unless the user explicitly
  enables sampled content with `--llm-include-content`.
- The `.gitignore` excludes local stores, reports, and `.env` files.

## LLM Privacy Modes

- No LLM flags: no API request is made.
- `--use-llm`: sends aggregate counts, top terms, timing stats, platform/model
  stats, and high scores.
- `--use-llm --llm-include-content`: sends aggregate stats plus sampled,
  truncated, redacted message excerpts.

The redaction pass masks emails, URLs, obvious API keys, secret assignment
patterns, and long token-like strings. Redaction is best-effort and cannot
promise perfect removal of sensitive information.

## User Responsibilities

- Review reports before sharing them.
- Do not publish private chat archives.
- Use API keys with least privilege where possible.
- Check provider terms before using any connector that accesses a live service.
- Treat `--llm-include-content` as a conscious privacy decision.

## Future Work

- Local redaction before report generation.
- PII detection.
- Per-conversation opt-out.
- Encrypted local stores.
- Fully local model support for report writing.
