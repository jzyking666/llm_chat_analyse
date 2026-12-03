# Roadmap

## V0: Local Report MVP

- Import generic JSON.
- Import ChatGPT export files.
- Import Markdown transcripts.
- Generate deterministic local analytics.
- Render a Markdown annual report.
- Support optional OpenAI-compatible summary from aggregate stats.

## V0.2: Wrapped-Style Report

- Generate a self-contained HTML report.
- Add SVG charts and share-card styling.
- Add high scores such as busiest day and longest conversation.
- Generate structured LLM insights.
- Add explicit sampled-content opt-in for deeper LLM analysis.

## V1: Better Reports

- More expressive report sections.
- Topic clustering.
- Timeline and seasonality views.
- Export to static asset bundles.
- Shareable privacy-preserving cards.

## V2: Provider Connectors

- Provider-specific official export guides.
- Doubao connector.
- DeepSeek connector.
- Gemini connector.
- Claude connector.
- Browser extension capture where appropriate.

## V3: Privacy Toolkit

- Redaction rules.
- Local embeddings.
- Encrypted archive storage.
- Sensitive topic opt-out.
- Report preview before any network call.

## V4: Community Platform

- Connector marketplace.
- Report templates.
- Localization.
- Web UI.

## V0.3: Implemented local workflow

- Chinese loopback web UI with multi-file import and report downloads.
- ZIP, normalized JSONL, Claude and DeepSeek v3 session adapters.
- Atomic merge/deduplication and cross-platform conversation isolation.
- Local rule topics, monthly topic timeline, prompt patterns and activity streak.
- All-content bounded map/reduce, coverage and request preflight limit.
- Year filtering shared across statistics and content analysis.
- Keyless loopback model support and external font removal.

Still pending: live website token synchronization, real export compatibility and paid model quality evaluation, resumable jobs, semantic clustering, complete report localization. Earlier roadmap entries are aspirations, not claims of available provider APIs.

## V0.4: Implemented workflow extensions

- Experimental DeepSeek website-token and Doubao Cookie history adapters, with read-only endpoint allowlists and pagination failure checks.
- Offline HAR response extraction without copying request credentials.
- Durable background jobs, progress, cancellation, restart detection and manual resume.
- Full-analysis response checkpoints; endpoint/payload matching, no API keys on disk.
- Evidence references per deep-dive section, local source-message inspection.
- TF-IDF lexical conversation groups and platform usage breakdown.
- Chinese report headings and revised privacy/methodology notes.

Pending acceptance: live account compatibility, corpus-level summary quality evaluation and semantic embeddings. Website adapter tests use constructed responses; passing them is not proof of complete account-history export.

## V0.5: Platform breadth and evidence review

- Capability catalogue for 34 platform/client entries, explicitly separating native imports, credential sync and generic capture paths.
- ChatGPT experimental read-only token sync; ChatGPT/Claude HAR parsing.
- Gemini Takeout, Open WebUI JSON/NDJSON, LibreChat recursive/sequential, CSV and declarative JSON mapping.
- User-triggered activeTab DOM capture extension with preview and local JSON export; website selectors require real-version validation.
- Native Claude/Gemini model APIs, separate optional review model/key.
- Evidence-first professional mode: exact quote validation, seven analysis dimensions, skeptical review filtering and explicit evidence gaps.
- Source-identity audit, evaluate CLI and human-labelled evaluation corpus/rubric.

No claim of complete website coverage or professional superiority: most catalogue entries use generic import/capture mechanisms, and no real analyst blind comparison has been conducted.

## V0.6: Connect, select, analyze

- Ephemeral credential connections with metadata-only conversation listing.
- Search, checkbox selection and one background action to read selected bodies and analyze.
- Account-selected task input is isolated from the global archive.
- Optional official browser login window with automatic auth/device-parameter extraction; user completes verification on the platform.
- Existing advanced import/sync remains in a collapsed fallback section.

Browser login is optional, requires Playwright/Chromium, and has not been accepted against real accounts. Unit/integration tests validate protocol boundaries and selected-scope isolation with constructed responses.

## V0.6.1: Browser login reliability

- Reject anonymous Doubao cookies and business-error list responses as login proof.
- Keep official Chromium context alive for list pagination and selected-message reads.
- Queue browser work onto its owner thread; avoid transferring browser cookies to urllib.
- Test the guest-to-login-to-history lifecycle using an actual headless Chromium with intercepted responses.
