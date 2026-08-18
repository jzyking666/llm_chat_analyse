from __future__ import annotations

import argparse
from pathlib import Path

from .analyzer import AnalysisOptions, analyze_messages
from .connectors import CONNECTORS, import_from_path
from .html_report import render_html_report
from .llm import LlmConfig, generate_llm_insights
from .report import render_markdown_report
from .store import read_messages_jsonl, write_messages_jsonl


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
    import_parser.add_argument("path", help="File or directory to import.")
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
        choices=["html", "markdown"],
        default="html",
        help="Report format. Defaults to html.",
    )
    report_parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Use an OpenAI-compatible LLM for structured annual-review insights.",
    )
    report_parser.add_argument(
        "--llm-include-content",
        action="store_true",
        help="Opt in to sending sampled, truncated, redacted message excerpts to the LLM for deeper content analysis.",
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
        help="Maximum sampled messages sent when --llm-include-content is enabled. Defaults to 80.",
    )
    report_parser.add_argument(
        "--llm-max-chars",
        type=int,
        default=12000,
        help="Maximum sampled characters sent when --llm-include-content is enabled. Defaults to 12000.",
    )
    report_parser.set_defaults(func=run_report)
    return parser


def run_connectors(_args: argparse.Namespace) -> int:
    for connector in CONNECTORS:
        suffixes = ", ".join(sorted(connector.suffixes))
        print(f"{connector.name}: {connector.description} ({suffixes})")
    return 0


def run_import(args: argparse.Namespace) -> int:
    conversations = import_from_path(args.path, connector_name=args.connector)
    message_count = write_messages_jsonl(conversations, args.output)
    print(f"Imported {message_count} messages from {len(conversations)} conversations into {args.output}")
    return 0


def run_report(args: argparse.Namespace) -> int:
    messages = read_messages_jsonl(args.input)
    analysis = analyze_messages(messages, AnalysisOptions(year=args.year))
    llm_insights = None
    if args.use_llm:
        llm_insights = generate_llm_insights(
            analysis,
            messages,
            include_content=args.llm_include_content,
            config=LlmConfig.from_env(
                api_key=args.llm_api_key,
                base_url=args.llm_base_url,
                model=args.llm_model,
                timeout=args.llm_timeout,
            ),
            max_messages=args.llm_max_messages,
            max_chars=args.llm_max_chars,
        )

    output = Path(args.output or _default_output(args.format))
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.format == "html":
        output.write_text(render_html_report(analysis, llm_insights=llm_insights), encoding="utf-8")
    else:
        output.write_text(render_markdown_report(analysis, llm_insights=llm_insights), encoding="utf-8")
    print(f"Wrote {args.format} report to {output}")
    return 0


def _default_output(report_format: str) -> str:
    return "annual-report.html" if report_format == "html" else "annual-report.md"


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
