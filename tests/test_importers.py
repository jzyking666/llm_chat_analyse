from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from chat_annual.analyzer import analyze_messages
from chat_annual.connectors.chatgpt_export import ChatGPTExportConnector
from chat_annual.connectors.generic_json import GenericJsonConnector
from chat_annual.connectors.markdown import MarkdownConnector
from chat_annual.html_report import render_html_report
from chat_annual.llm import normalize_llm_insights, sample_messages_for_llm
from chat_annual.models import Message


class ImporterTests(unittest.TestCase):
    def test_generic_json_imports_conversations(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.json"
            path.write_text(
                json.dumps(
                    {
                        "conversations": [
                            {
                                "id": "c1",
                                "title": "Test",
                                "platform": "deepseek",
                                "messages": [
                                    {"role": "user", "content": "How do I test this?", "created_at": "2026-01-01T10:00:00"},
                                    {"role": "assistant", "content": "Use unittest.", "created_at": "2026-01-01T10:01:00"},
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            conversations = GenericJsonConnector().import_path(path)

        self.assertEqual(len(conversations), 1)
        self.assertEqual(len(conversations[0].messages), 2)
        self.assertEqual(conversations[0].messages[0].role, "user")

    def test_markdown_imports_role_prefixed_messages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chat.md"
            path.write_text("# Demo\n\nUser: Hello\n\nAssistant: Hi there", encoding="utf-8")
            conversations = MarkdownConnector().import_path(path)

        self.assertEqual(conversations[0].title, "Demo")
        self.assertEqual(len(conversations[0].messages), 2)
        self.assertEqual(conversations[0].messages[1].role, "assistant")

    def test_chatgpt_export_imports_mapping_messages(self) -> None:
        export = [
            {
                "id": "abc",
                "title": "Exported chat",
                "mapping": {
                    "m1": {
                        "message": {
                            "author": {"role": "user"},
                            "create_time": 1760000000,
                            "content": {"content_type": "text", "parts": ["Hello"]},
                            "metadata": {},
                        }
                    },
                    "m2": {
                        "message": {
                            "author": {"role": "assistant"},
                            "create_time": 1760000001,
                            "content": {"content_type": "text", "parts": ["Hi"]},
                            "metadata": {"model_slug": "gpt-test"},
                        }
                    },
                },
            }
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "conversations.json"
            path.write_text(json.dumps(export), encoding="utf-8")
            conversations = ChatGPTExportConnector().import_path(path)

        self.assertEqual(len(conversations), 1)
        self.assertEqual(len(conversations[0].messages), 2)
        self.assertEqual(conversations[0].messages[1].model, "gpt-test")

    def test_analysis_counts_messages_and_high_scores(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.json"
            path.write_text(
                json.dumps(
                    {
                        "messages": [
                            {"role": "user", "content": "Can you help with Python?", "created_at": "2026-03-01T09:00:00"},
                            {"role": "assistant", "content": "Yes, use pathlib.", "created_at": "2026-03-01T09:01:00"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            conversations = GenericJsonConnector().import_path(path)
        messages = conversations[0].messages
        analysis = analyze_messages(messages)

        self.assertEqual(analysis["total_messages"], 2)
        self.assertEqual(analysis["user_questions"], 1)
        self.assertEqual(analysis["busiest_day"]["date"], "2026-03-01")
        self.assertEqual(analysis["longest_conversation"]["messages"], 2)

    def test_llm_sampling_redacts_sensitive_text(self) -> None:
        messages = [
            Message(
                conversation_id="c1",
                platform="test",
                role="user",
                content="email me at person@example.com with token: abcdefghijklmnopqrstuvwxyz123456 and https://example.com",
                created_at="2026-01-01T00:00:00",
            )
        ]
        samples = sample_messages_for_llm(messages, max_messages=1, max_chars=1000)

        self.assertIn("[email]", samples[0]["content"])
        self.assertIn("[url]", samples[0]["content"])
        self.assertIn("[secret]", samples[0]["content"])
        self.assertNotIn("person@example.com", samples[0]["content"])

    def test_html_report_contains_wrapped_sections(self) -> None:
        analysis = analyze_messages(
            [
                Message(conversation_id="c1", platform="chatgpt", role="user", content="What should I build?", created_at="2026-01-01T10:00:00", title="Build"),
                Message(conversation_id="c1", platform="chatgpt", role="assistant", content="Build a local-first report.", created_at="2026-01-01T10:01:00", title="Build"),
            ]
        )
        html = render_html_report(analysis, normalize_llm_insights({}, analysis))

        self.assertIn("<!doctype html>", html)
        self.assertIn("Your AI Persona", html)
        self.assertIn("share-card", html)


if __name__ == "__main__":
    unittest.main()
