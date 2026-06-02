from __future__ import annotations

import argparse
from pathlib import Path

from .analyzer import AnalysisOptions, analyze_messages
from .connectors import CONNECTORS, import_from_path
from .llm import summarize_with_llm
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

    report_parser = subparsers.add_parser("report", help="Generate a Markdown annual report.")
    report_parser.add_argument(
        "--input",
        default=DEFAULT_STORE,
        help=f"Input JSONL path. Defaults to {DEFAULT_STORE}.",
    )
    report_parser.add_argument(
        "--output",
        default="annual-report.md",
        help="Output Markdown report path.",
    )
    report_parser.add_argument("--year", type=int, help="Only analyze messages from this year.")
    report_parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Use an OpenAI-compatible LLM for a narrative summary from aggregate stats.",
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
    llm_summary = summarize_with_llm(analysis) if args.use_llm else None
    report = render_markdown_report(analysis, llm_summary=llm_summary)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(f"Wrote report to {output}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
