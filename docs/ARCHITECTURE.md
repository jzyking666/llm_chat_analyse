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

## V0.3 execution paths

CLI and `webapp.py` share `pipeline.build_report`: select year → analyze locally → local/aggregate/sample/full insights → HTML/Markdown/JSON. Full analysis lives in `deep_analysis.py`: bounded redacted JSON batches → four-way reduction tree → structured final synthesis. Preflight computes all requests before any paid call. Returned reference IDs are checked against supplied references; this verifies identifier validity, not the semantic truth of a claim.

`store.save_messages` merges namespaced identities and atomically replaces JSONL only after successful parsing. The local HTTP UI uses request-only model credentials, Host/Origin checks and a random session header. UI analysis is synchronous per request; long-job recovery and cancellation are not implemented yet.

## V0.4 tasks and read-only synchronization

`jobs.JobManager` snapshots analysis input and stores allowlisted task parameters. Secrets are only worker arguments. A single background job runs per service process; GET status/results and POST cancel/resume require the local session header. Restart marks unfinished jobs interrupted; users supply credentials again to resume. Full-mode `CompletionCache` hashes endpoint plus exact payload, atomically stores parsed successful responses and reports cache reuse separately from actual network calls. CLI full reports use the same checkpoints.

`sync.providers` separates website protocols from `sync.transport`. The transport permits only fixed history-list and history-read URLs, refuses redirects and emits errors without response bodies. Protocol adapters require pagination progress and positive end conditions, then atomically merge all collected messages into the store. HAR imports reuse protocol parsers and copy neither request headers nor cookies. Returned-endpoint coverage is explicitly distinguished from unprovable full-account completeness.

Local TF-IDF grouping runs over at most 8000 characters of user text per conversation with fixed representative vectors; it is lexical grouping, not semantic inference. The HTML/Markdown details expose this limit. Model evidence identifiers are validated against supplied references, while the UI resolves them against immutable task input snapshots.

## V0.5 evidence pipeline and capability catalogue

`platforms.py` owns displayable capabilities without coupling them to the model API. Dedicated adapters plus declarative JSON mapping/CSV normalize other archive structures. The packaged MV3 extension has only activeTab/scripting permissions, reads user-selected DOM role nodes on click, previews them, and exports standard JSON. It has no credentials or backend communication.

`professional.py` replaces lossy narrative-only reduction with a bounded evidence ledger: extract candidates per chunk, validate exact quote spans against that chunk and attach local role/date/platform, select evidence round-robin by month per dimension, synthesize findings, then audit them. Only uniquely supported review decisions remain in the public narrative. Actions must cite facts underlying retained findings. Extraction and selection limits are reported; input quote validity is not semantic truth. An optional distinct reviewer uses its own LlmConfig/key with no key fallback.

`model_transport.py` transforms the common text request into OpenAI-compatible, Anthropic Messages or Gemini generateContent protocol. Cache identity includes API format/version, output limit and workspace. `evaluation.py` checks exact quotes against source identities and supporting review links, and can apply simple human-authored regression assertions. It intentionally emits no professional-quality score.

## V0.6 account selection

`sync_history(list_only=True)` separates metadata enumeration from body reads, retaining the same pagination checks. `AccountConnections` keeps credentials in memory with TTL and exposes only sanitized session metadata. Selection IDs are validated against the enumerated list. `session_items` permits reading selected sessions while preserving their titles without refetching the whole directory.

`JobManager.create_account_analysis` reads selected bodies in the background, validates returned platform/conversation identity, then atomically snapshots them and calls the existing pipeline. It never reads or merges the global archive for this path. Resume reuses the snapshot; if reading failed before snapshot creation, the user reconnects the source account.

The optional Playwright official-login window listens only for successful same-provider history-list responses, retaining the successful request's query parameters and application headers in memory without serializing browser auth state. The browser stays alive and history requests run through its same-origin fetch transport on the owner thread, dispatched from workers via queues. Site validation remains user-controlled. Browser login and the separate urllib adapter still require live-account acceptance.

## V0.6.1 browser session lifecycle

A visitor device cookie plus an empty list is no longer accepted as Doubao account authentication. `BrowserHistorySession` owns Playwright on one dedicated thread and stays alive until disconnect/expiry/window closure. Other workers enqueue only allowlisted history requests; the owning page performs same-origin fetch with browser-managed cookies, redirect denial, a response size limit and timeout. Account selection and resume carry this in-memory transport separately from serialized task metadata. Browser mode never falls back to urllib after authentication.

V0.6.2 reuses the successful initial Doubao list response once and preserves the official query, application headers and additional body fields on subsequent list pagination. A failed enumeration retains the live transport and exposes an authenticated retry action. Only a failed connection with a live browser can retry. `/api/runtime` reports the loaded backend version and browser protocol, allowing new frontend assets to detect an old Python process.
