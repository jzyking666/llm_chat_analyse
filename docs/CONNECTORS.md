# Connectors

Connectors convert a provider-specific archive or transcript into the normalized
message format.

## Included in V0

- `chatgpt-export`: Reads ChatGPT `conversations.json` exports.
- `generic-json`: Reads a simple JSON conversation format.
- `markdown`: Reads basic Markdown or text transcripts with role prefixes.

## Planned Connectors

- Doubao official export or API adapter.
- DeepSeek official API/workspace export adapter.
- Gemini export or Google Takeout style adapter if available.
- Claude export adapter.
- OpenAI API conversation logs where users have their own stored logs.
- Browser extension capture for platforms without usable exports.

## Connector Contract

A connector must:

- Read from local files or explicit user-authorized sources.
- Return `Conversation` objects.
- Normalize roles into `user`, `assistant`, `system`, or `tool`.
- Preserve platform/model metadata when available.
- Avoid storing credentials.
- Include tests.

## About Website Crawling

Some AI websites do not provide stable export APIs. Crawling logged-in pages can
break often and may violate provider terms. This project should prefer official
exports and user-consented capture. If web automation is added later, it should
be opt-in, documented, and implemented with care.
