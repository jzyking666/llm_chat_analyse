from __future__ import annotations

import argparse
from pathlib import Path

from .connectors import CONNECTORS, import_from_path
from .html_report import render_html_report
from .llm import LlmConfig
from .report import render_markdown_report
from .store import read_messages_jsonl, save_messages
from .pipeline import build_report, select_messages
from .deep_analysis import full_analysis_plan
import json
import sys
import zipfile
import os
import getpass
from .checkpoints import CompletionCache
from .sync import sync_history, SyncOptions
from .platforms import PLATFORMS, platform_catalog
from .professional import professional_plan
from .ai_recap import ai_plan
from .connectors.mapped_json import import_mapped_json
from .evaluation import evaluate_report


DEFAULT_STORE = ".chat-annual/messages.jsonl"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chat-annual",
        description="Generate local-first annual reports from AI chat histories.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    connectors = subparsers.add_parser("connectors", help="List available import connectors.")
    connectors.set_defaults(func=run_connectors)

    import_parser = subparsers.add_parser("import", help="Import chat archives into normalized JSONL.")
    import_parser.add_argument("path", nargs="+", help="File or directory to import.")
    import_parser.add_argument(
        "--connector",
        default="auto",
        choices=["auto", *[connector.name for connector in CONNECTORS]],
        help="Connector to use. Defaults to auto detection.",
    )
    import_parser.add_argument(
        "--output",
        default=DEFAULT_STORE,
        help=f"Output JSONL path. Defaults to {DEFAULT_STORE}.",
    )
    import_parser.add_argument("--append", action="store_true", help="Merge with existing store and deduplicate.")
    import_parser.add_argument("--platform", help="Platform label for generic/Markdown files.")
    import_parser.add_argument("--mapping", help="Declarative JSON field mapping for other platforms.")
    import_parser.set_defaults(func=run_import)

    report_parser = subparsers.add_parser("report", help="Generate an annual report.")
    report_parser.add_argument(
        "--input",
        default=DEFAULT_STORE,
        help=f"Input JSONL path. Defaults to {DEFAULT_STORE}.",
    )
    report_parser.add_argument(
        "--output",
        help="Output report path. Defaults to annual-report.html for HTML or annual-report.md for Markdown.",
    )
    report_parser.add_argument("--year", type=int, help="Only analyze messages from this year.")
    report_parser.add_argument(
        "--format",
        choices=["html", "markdown", "json"],
        default="html",
        help="Report format. Defaults to html.",
    )
    report_parser.add_argument("--ai", action="store_true", help="AI recap: send bounded redacted user excerpts once to your model for evidence-based analysis. Default: offline local recap.")
    report_parser.add_argument(
        "--use-llm",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    report_parser.add_argument(
        "--llm-include-content",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    report_parser.add_argument(
        "--llm-api-key",
        help="LLM API key. Defaults to CHAT_ANNUAL_API_KEY.",
    )
    report_parser.add_argument(
        "--llm-base-url",
        help="OpenAI-compatible base URL, such as https://api.deepseek.com/v1. Defaults to CHAT_ANNUAL_BASE_URL.",
    )
    report_parser.add_argument(
        "--llm-model",
        help="Model name. Defaults to CHAT_ANNUAL_MODEL.",
    )
    report_parser.add_argument(
        "--llm-timeout",
        type=int,
        default=90,
        help="LLM request timeout in seconds. Defaults to 90.",
    )
    report_parser.add_argument(
        "--llm-max-messages",
        type=int,
        default=80,
        help=argparse.SUPPRESS,
    )
    report_parser.add_argument(
        "--llm-max-chars",
        type=int,
        default=12000,
        help="Maximum sampled characters sent when --llm-include-content is enabled. Defaults to 12000.",
    )
    report_parser.add_argument("--llm-full-content", action="store_true", help=argparse.SUPPRESS)
    report_parser.add_argument("--llm-max-requests", type=int, default=80, help="Hard request limit for full analysis.")
    report_parser.add_argument("--language", choices=["zh", "en"], default="zh")
    report_parser.add_argument("--dry-run", action="store_true", help="Print full-content coverage and request estimate without network access.")
    report_parser.add_argument("--checkpoint-dir", help="Cache successful full-analysis responses here for resume.")
    report_parser.add_argument("--no-cache", action="store_true", help="Disable local analysis checkpoints.")
    report_parser.add_argument("--llm-api-format", choices=["openai","anthropic","gemini"], help="Native model API format; defaults to CHAT_ANNUAL_API_FORMAT or openai.")
    report_parser.add_argument("--llm-max-output-tokens", type=int, default=8192)
    report_parser.add_argument("--professional", action="store_true", help=argparse.SUPPRESS)
    report_parser.add_argument('--review-model', help='Optional separate model for skeptical review (professional mode).')
    report_parser.add_argument('--review-base-url')
    report_parser.add_argument('--review-api-key', help='Prefer CHAT_ANNUAL_REVIEW_API_KEY to avoid command history.')
    report_parser.add_argument('--review-api-format', choices=['openai','anthropic','gemini'], default=None)
    report_parser.set_defaults(func=run_report)
    serve = subparsers.add_parser("serve", help="Open the local Chinese web interface.")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--store", default=DEFAULT_STORE)
    serve.set_defaults(func=run_serve)
    sync = subparsers.add_parser("sync", help="Read website history using your existing login credentials (experimental).")
    sync.add_argument("--provider", choices=[p.id for p in PLATFORMS if p.credential_sync], required=True)
    sync.add_argument("--credential-env", help="Environment variable holding the website token or full Cookie.")
    sync.add_argument("--query-env", help="Environment variable holding Doubao device/query parameters as JSON.")
    sync.add_argument("--conversation-id", action="append", help="Only fetch specified conversation IDs; repeatable.")
    sync.add_argument("--max-pages", type=int, default=500)
    sync.add_argument("--max-conversations", type=int, default=5000)
    sync.add_argument("--output", default=DEFAULT_STORE)
    sync.set_defaults(func=run_sync)
    platforms = subparsers.add_parser('platforms', help='Show platform-specific capabilities and coverage limits.')
    platforms.set_defaults(func=lambda args: (print(json.dumps(platform_catalog(),ensure_ascii=False,indent=2)) or 0))
    extension = subparsers.add_parser('capture-extension', help='Build the user-triggered browser capture extension ZIP.')
    extension.add_argument('--output', default='.chat-annual/chat-annual-capture.zip')
    extension.set_defaults(func=run_extension)
    evaluate = subparsers.add_parser('evaluate', help='Check an evidence report against source messages and optional human-labelled assertions.')
    evaluate.add_argument('--report', required=True)
    evaluate.add_argument('--input', required=True)
    evaluate.add_argument('--gold')
    evaluate.set_defaults(func=run_evaluate)
    return parser


def run_connectors(_args: argparse.Namespace) -> int:
    for connector in CONNECTORS:
        suffixes = ", ".join(sorted(connector.suffixes))
        print(f"{connector.name}: {connector.description} ({suffixes})")
    return 0


def run_import(args: argparse.Namespace) -> int:
    conversations = []
    for source in args.path:
        conversations.extend(import_mapped_json(source, json.loads(Path(args.mapping).read_text(encoding='utf-8-sig'))) if args.mapping else import_from_path(source, connector_name=args.connector))
    if not conversations or not any(c.messages for c in conversations):
        raise ValueError('No supported messages found; existing store was not modified')
    messages = [m for c in conversations for m in c.messages]
    if args.platform:
        for message in messages:
            message.platform = args.platform
    message_count = save_messages(messages, args.output, append=args.append)
    print(f"Store contains {message_count} unique messages: {args.output}")
    return 0


def run_report(args: argparse.Namespace) -> int:
    messages = read_messages_jsonl(args.input)
    if args.ai:
        if args.use_llm or args.llm_include_content or args.llm_full_content or args.professional:
            raise ValueError('--ai 已包含模型分析及正文授权，请单独使用')

    if args.llm_full_content and args.llm_include_content:
        raise ValueError('Choose either sampled content or full content')
    if (args.llm_full_content or args.llm_include_content) and not args.use_llm:
        raise ValueError('Content-sharing flags require --use-llm')
    if args.professional and not (args.use_llm and args.llm_full_content):
        raise ValueError('证据研判需要 --use-llm --llm-full-content --professional')
    if args.dry_run:
        selected = select_messages(messages, args.year)
        plan = (ai_plan(selected, args.llm_max_chars, args.llm_max_output_tokens, args.language) if args.ai else
                (professional_plan if args.professional else full_analysis_plan)(selected, args.llm_max_chars))
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0
    mode = ('full' if args.llm_full_content else 'sample' if args.llm_include_content else 'aggregate') if args.use_llm else 'local'
    if args.ai: mode = 'ai'
    if args.professional: mode = 'professional'
    review_model=args.review_model or (os.getenv('CHAT_ANNUAL_REVIEW_MODEL') if mode == 'professional' else None)
    reviewer=LlmConfig(api_key=args.review_api_key or os.getenv('CHAT_ANNUAL_REVIEW_API_KEY'),
        base_url=args.review_base_url or os.getenv('CHAT_ANNUAL_REVIEW_BASE_URL'), model=review_model,
        api_format=args.review_api_format or os.getenv('CHAT_ANNUAL_REVIEW_API_FORMAT','openai'),
        api_version=os.getenv('CHAT_ANNUAL_REVIEW_API_VERSION','2026-10-21'),
        workspace_id=os.getenv('CHAT_ANNUAL_REVIEW_WORKSPACE_ID')) if review_model else None
    if reviewer and mode != 'professional': raise ValueError('复核模型仅用于 --professional 模式')
    analysis, insights = build_report(messages, year=args.year, mode=mode,
        config=LlmConfig.from_env(api_key=args.llm_api_key, base_url=args.llm_base_url,
                                  model=args.llm_model, timeout=args.llm_timeout, api_format=args.llm_api_format, max_output_tokens=args.llm_max_output_tokens),
        max_messages=args.llm_max_messages, max_chars=args.llm_max_chars,
        max_requests=args.llm_max_requests, language=args.language, review_config=reviewer,
        cache=CompletionCache(args.checkpoint_dir or Path(args.input).parent / 'checkpoints') if mode in {'ai', 'full', 'professional'} and not args.no_cache else None,
        progress=lambda current, total: print(f"LLM request {current}/{total}", file=sys.stderr))
    output = Path(args.output or _default_output(args.format))
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.format == 'html':
        content = render_html_report(analysis, llm_insights=insights)
    elif args.format == 'json':
        content = json.dumps({'analysis': analysis, 'insights': insights}, ensure_ascii=False, indent=2)
    else:
        content = render_markdown_report(analysis, llm_insights=insights)
    output.write_text(content, encoding='utf-8')
    print(f"Wrote {args.format} report to {output}")
    return 0


def run_sync(args):
    default_env = 'CHAT_ANNUAL_WEB_TOKEN' if args.provider in {'deepseek', 'chatgpt'} else 'CHAT_ANNUAL_WEB_COOKIE'
    credential = os.getenv(args.credential_env or default_env) or getpass.getpass('Website token / full Cookie (hidden): ')
    query = json.loads(os.getenv(args.query_env, '{}')) if args.query_env else None
    conversations, summary = sync_history(args.provider, credential, query=query,
        conversation_ids=args.conversation_id,
        options=SyncOptions(max_pages=args.max_pages, max_conversations=args.max_conversations),
        progress=lambda n, total: print(f'History request {n}', file=sys.stderr))
    summary['store_messages'] = save_messages((m for c in conversations for m in c.messages), args.output, append=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def run_extension(args):
    from .capture_bundle import extension_zip
    output=Path(args.output); output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(extension_zip())
    print(f'Wrote browser capture ZIP to {output}; unzip and load it in browser developer mode.')
    return 0


def run_evaluate(args):
    report=json.loads(Path(args.report).read_text(encoding='utf-8-sig'))
    messages=select_messages(read_messages_jsonl(args.input),report.get('analysis',{}).get('year'))
    gold=json.loads(Path(args.gold).read_text(encoding='utf-8-sig')) if args.gold else None
    result=evaluate_report(report,messages,gold)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['checks_passed'] else 1


def run_serve(args):
    from .webapp import serve
    serve(args.store, args.port)
    return 0


def _default_output(report_format: str) -> str:
    return {"html": "annual-report.html", "markdown": "annual-report.md", "json": "annual-report.json"}[report_format]


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print('已中断；全量分析已完成的检查点会在下次相同命令中复用。', file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
