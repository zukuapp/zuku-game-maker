"""Regression tests for the read-only Review details tab in the plugin directory."""
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package import artifacts, bundle, verify_submission


class ReviewPackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        archives = artifacts()
        cls.portal = next(data for name, data in archives.items() if name.startswith('ZUKU-ChatGPT-'))
        cls.skill = archives['zuku-cli-skill.zip']
        with ZipFile(BytesIO(cls.portal)) as z:
            cls.files = {name: z.read(name) for name in z.namelist()}

    def edit(self, fn):
        plugin = json.loads(self.files['plugin.json'])
        remote = json.loads(self.files['mcp.json'])
        op = plugin['extensions']['com.openai']
        fn(op, op['review']['test_cases'], remote['mcpServers']['zuku-cli']['extensions']['com.openai'])
        return bundle({**self.files, 'plugin.json': json.dumps(plugin).encode(),
                       'mcp.json': json.dumps(remote).encode()})

    def test_review_import_from_real_zip(self):
        op = verify_submission(self.portal)['extensions']['com.openai']
        cases = op['review']['test_cases']
        self.assertEqual(len(cases['positive']), 5)
        self.assertEqual(len(cases['negative']), 3)
        self.assertEqual(op['interface']['displayName'], 'ZUKU')

    def test_previous_overlay_dropped_review(self):
        with self.assertRaisesRegex(ValueError, 'missing OpenAI review'):
            verify_submission(self.edit(lambda op, *_: op.pop('review')))

    def test_prompts_only_are_insufficient(self):
        with self.assertRaisesRegex(ValueError, 'review.test_cases'):
            verify_submission(self.edit(lambda op, *_: op['review'].pop('test_cases')))

    def test_incomplete_or_extra_cases(self):
        for kind in ('positive', 'negative'):
            for delta in (-1, 1):
                with self.subTest(kind=kind, delta=delta), self.assertRaisesRegex(ValueError, 'expected'):
                    verify_submission(self.edit(lambda op, cases, server: cases[kind].pop() if delta < 0
                                      else cases[kind].append(dict(cases[kind][0]))))

    def test_malformed_or_blank_fields(self):
        for key, value in [('description', ' '), ('prompt', None), ('tools_triggered', ['zuku_check_files']),
                           ('expected_behavior', '')]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                verify_submission(self.edit(lambda op, cases, server: cases['positive'][0].update({key: value})))

    def test_duplicates_and_invalid_tools(self):
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            verify_submission(self.edit(lambda op, cases, server: cases['positive'][0].update(
                prompt=' ' + cases['positive'][1]['prompt'].upper())))
        with self.assertRaisesRegex(ValueError, 'MCP tool'):
            verify_submission(self.edit(lambda op, cases, server: cases['positive'][0].update(
                tools_triggered='zuku_publish_game')))

    def test_no_duplicate_test_locations_or_implicit_auth(self):
        for change in (lambda op, cases, server: server.update(review={'testCases': cases['positive']}),
                       lambda op, cases, server: server.pop('auth')):
            with self.assertRaisesRegex(ValueError, 'public MCP server'):
                verify_submission(self.edit(change))

    def test_standalone_skill_is_not_a_submission(self):
        with self.assertRaisesRegex(ValueError, 'ChatGPT ZIP'):
            verify_submission(self.skill)


if __name__ == '__main__':
    unittest.main()
