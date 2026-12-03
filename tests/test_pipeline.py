import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from chat_annual.cli import main
from chat_annual.connectors import import_from_path
from chat_annual.deep_analysis import content_batches, full_analysis_plan
from chat_annual.html_report import render_html_report
from chat_annual.llm import LlmConfig, redact_sensitive_text
from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.store import save_messages, read_messages_jsonl


def msg(text='学习 Python，编写代码。', year=2026, **kw):
    return Message(conversation_id='c1', role='user', content=text,
                   created_at=f'{year}-01-01T10:00:00', **kw)


def completion(value):
    return {'choices': [{'message': {'content': json.dumps(value, ensure_ascii=False)}}]}


class PipelineTests(unittest.TestCase):
    def test_local_never_calls_network_and_reports_limits(self):
        with patch('urllib.request.OpenerDirector.open', side_effect=AssertionError('network')):
            analysis, insights = build_report([msg(), msg('继续学习', 2025)])
        self.assertEqual(insights['coverage']['requests'], 0)
        self.assertEqual(analysis['topic_categories'][0][1], 2)
        self.assertIn('关键词', analysis['methodology'])

    def test_cross_platform_ids_do_not_merge(self):
        analysis, _ = build_report([msg(platform='deepseek'), msg(platform='doubao')])
        self.assertEqual(analysis['total_conversations'], 2)

    def test_sampling_year_filter_and_no_titles(self):
        config = LlmConfig('key', 'https://provider.example/v1', 'test')
        with patch('chat_annual.llm._chat_completion', return_value=completion({})) as call:
            build_report([msg('selected', title='private-title'), msg('excluded', 2025)],
                         year=2026, mode='sample', config=config)
        payload = call.call_args.args[1]['messages'][1]['content']
        self.assertIn('selected', payload)
        self.assertNotIn('excluded', payload)
        self.assertNotIn('private-title', payload)

    def test_aggregate_has_no_titles_terms_or_raw_content(self):
        config = LlmConfig('key', 'https://provider.example/v1', 'test')
        with patch('chat_annual.llm._chat_completion', return_value=completion({})) as call:
            build_report([msg('privateword', title='private-title')], mode='aggregate', config=config)
        payload = call.call_args.args[1]['messages'][1]['content']
        self.assertNotIn('privateword', payload)
        self.assertNotIn('private-title', payload)

    def test_full_batches_reconstruct_all_redacted_content(self):
        messages = [msg(('学习 Python\n' * 3000) + 'person@example.com'), msg('尾部证据')]
        batches = content_batches(messages, 4000)
        for batch in batches:
            self.assertLessEqual(len(json.dumps(batch, ensure_ascii=False)), 4000)
        for i, m in enumerate(messages):
            reconstructed = ''.join(r['content'] for b in batches for r in b if r['ref'] == f'm{i+1}')
            self.assertEqual(reconstructed, redact_sensitive_text(m.content))

    def test_request_limit_prevents_all_calls(self):
        with patch('chat_annual.deep_analysis._chat_completion') as call:
            with self.assertRaisesRegex(ValueError, 'limit'):
                build_report([msg()], mode='full', config=LlmConfig('key', 'https://provider.example', 'm'), max_requests=1)
        call.assert_not_called()

    def test_full_tree_count_matches_plan_and_validates_refs(self):
        messages = [msg('学习 Python，解释代码。' * 3000) for _ in range(3)]
        plan = full_analysis_plan(messages, 4000)
        with patch('chat_annual.deep_analysis._chat_completion', return_value=completion({
                'summary': '学习编程', 'narrative_summary': '学习编程', 'evidence_refs': ['m1', 'm999'],
                'deep_dive': [{'name': '<script>', 'summary': '学习', 'why_it_matters': '持续探索'}]})) as call:
            analysis, insights = build_report(messages, mode='full', max_chars=4000, max_requests=100,
                                              config=LlmConfig('key', 'https://provider.example', 'm'))
        self.assertEqual(call.call_count, plan['requests'])
        self.assertEqual(insights['coverage']['messages'], 3)
        self.assertEqual(insights['model_evidence_refs'], ['m1'])
        self.assertNotIn('m999',insights['evidence_refs'])
        self.assertTrue(all(ref in insights['evidence_index'] for ref in insights['evidence_refs']))
        self.assertNotIn('m999', insights['evidence_index'])
        self.assertIn('&lt;script&gt;', render_html_report(analysis, insights))

    def test_config_protects_remote_key_and_allows_local_without_key(self):
        for url in ['http://remote.example/v1', 'https://u:p@provider.example', 'https://provider.example?secret=x']:
            with self.assertRaises(ValueError):
                LlmConfig('key', url, 'm').require_ready()
        LlmConfig(None, 'http://127.0.0.1:11434/v1', 'local-model').require_ready()

    def test_empty_year_does_not_produce_imaginary_report(self):
        with self.assertRaises(ValueError):
            build_report([msg()], year=2020)

    def test_reimport_preserves_distinct_repeated_messages(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'chat.json'
            path.write_text(json.dumps({'messages': [{'role': 'user', 'content': '继续'}]*2}))
            messages = [m for c in import_from_path(path) for m in c.messages]
            store = Path(temp)/'messages.jsonl'
            self.assertEqual(save_messages(messages, store), 2)
            self.assertEqual(save_messages(messages, store, append=True), 2)
            self.assertEqual(len(import_from_path(store)[0].messages), 2)

    def test_zip_deepseek_v3_and_metadata(self):
        session = {'id': 'ds1', 'title': '学习', 'current_message_id': 2, 'messages': [
            {'id': 1, 'role': 'USER', 'inserted_at': '2026-01-01T00:00:00Z',
             'fragments': [{'type': 'REQUEST', 'content': '你好'}]},
            {'id': 2, 'role': 'ASSISTANT', 'parent_id': 1, 'fragments': [
                {'type': 'THINK', 'content': '不导入思考'}, {'type': 'RESPONSE', 'content': '你好！'}]}]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'export.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('manifest.json', json.dumps({'export_format_version': 3}))
                archive.writestr('chat_session_index.json', '[]')
                archive.writestr('user.json', '{}')
                archive.writestr('chat_sessions/ds1.json', json.dumps(session))
            first = import_from_path(path)
            second = import_from_path(path)
        self.assertEqual(first[0].platform, 'deepseek')
        self.assertEqual([m.content for m in first[0].messages], ['你好', '你好！'])
        self.assertEqual(first[0].messages[0].id, second[0].messages[0].id)
        self.assertIn('!chat_sessions/', first[0].messages[0].source_path)

    def test_official_zip_skips_unrelated_feedback(self):
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp)/'export.zip'
            with zipfile.ZipFile(archive_path, 'w') as archive:
                archive.writestr('conversations.json', json.dumps([{'id': 'c', 'mapping': {
                    'm': {'message': {'id':'m', 'author': {'role':'user'}, 'content': {'parts':['hello']}}}}}]))
                archive.writestr('message_feedback.json', '[]')
            self.assertEqual(len(import_from_path(archive_path)[0].messages), 1)

    def test_markdown_chinese_roles_and_code_fences_reimport(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'chat.md'
            path.write_text('用户：帮我看看代码\n助手：\n```text\nUser: literal in code\n```')
            first = import_from_path(path)[0]
            self.assertEqual(len(first.messages), 2)
            self.assertIn('User: literal', first.messages[1].content)
            other = Path(temp)/'other'/'chat.md'
            other.parent.mkdir()
            other.write_bytes(path.read_bytes())
            self.assertEqual(first.id, import_from_path(other)[0].id)

    def test_claude_structured_content(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'renamed.json'
            path.write_text(json.dumps([{'uuid':'c', 'name':'test', 'chat_messages':[
                {'uuid':'m', 'sender':'human','content':[{'type':'text','text':'hi'}]}]}]))
            conversations = import_from_path(path)
        self.assertEqual(conversations[0].messages[0].role, 'user')
        self.assertEqual(conversations[0].messages[0].content, 'hi')

    def test_cli_outputs_and_errors(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            store = str(Path(temp)/'messages.jsonl')
            self.assertEqual(main(['import', 'examples/sample_conversations.json', '--output', store]), 0)
            for fmt in ['html', 'markdown', 'json']:
                out = Path(temp)/f'report.{fmt}'
                self.assertEqual(main(['report', '--input',store,'--format',fmt,'--output',str(out)]),0)
                self.assertTrue(out.stat().st_size > 100)
            self.assertEqual(main(['report','--input',store,'--year','1900']),1)
            self.assertEqual(main(['report','--input',store,'--dry-run']),0)

    def test_bad_jsonl_explains_line(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'bad.jsonl'
            path.write_text('[]\n')
            with self.assertRaisesRegex(ValueError, ':1:'):
                read_messages_jsonl(path)


if __name__ == '__main__':
    unittest.main()
