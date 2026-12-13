"""Command contracts for the HITL template and knowledge bundle CLI."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ENGINEERING = Path(__file__).resolve().parents[1] / 'skills/engineering'
HITL = ENGINEERING / 'diagnosing-bugs/scripts/hitl-loop.template.sh'
KNOWLEDGE = ENGINEERING / 'knowledge-base/scripts/knowledge.py'
OFFICE_VALIDATE = ENGINEERING / 'officedocs/scripts/office/validate.py'


class CommandContracts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / 'home'
        self.home.mkdir()
        self.bundle = self.root / 'bundle'
        self.bundle.mkdir()

    def command(self, *args, stdin='', cwd=None, code=0):
        result = subprocess.run(
            args, cwd=cwd or self.root, input=stdin, capture_output=True,
            text=True, timeout=15,
            env={'HOME': str(self.home), 'PATH': os.environ['PATH'],
                 'TMPDIR': str(self.root), 'PYTHONUTF8': '1'},
        )
        self.assertEqual(result.returncode, code, f'{args}\n{result.stdout}\n{result.stderr}')
        return result.stdout

    def kb(self, *args, **kwargs):
        return self.command(sys.executable, KNOWLEDGE, *args, **kwargs)

    def show(self, name, *args):
        return json.loads(self.kb('show', self.bundle, name, '--json', *args))

    def concept(self, name, fields='', body=''):
        path = self.bundle / f'{name}.md'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f'---\ntype: Reference\ntitle: Example\ndescription: Sample\n{fields}\n---\n{body}\n',
            encoding='utf-8',
        )

    def test_office_help_and_xlsx_rejection_do_not_need_xml_dependencies(self):
        help_output = self.command(sys.executable, OFFICE_VALIDATE, '--help')
        self.assertIn('(.docx/.pptx)', help_output)
        self.assertNotIn('.xlsx', help_output)
        spreadsheet = self.root / 'book.xlsx'
        spreadsheet.write_bytes(b'not a zip')
        result = subprocess.run([sys.executable, OFFICE_VALIDATE, spreadsheet],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Validation supports only .docx and .pptx', result.stderr)

    def test_manual_verdict(self):
        for answer, message, code in [('n', 'none', 0), ('y', 'Export failed', 1)]:
            with self.subTest(answer=answer):
                output = self.command('bash', HITL, stdin=f'\n{answer}\n{message}\n', code=code)
                self.assertIn(f'ERRORED={answer}\nERROR_MSG={message}\n', output)

    def test_unknown_or_incomplete_observation_is_not_a_verdict(self):
        for stdin in ('', '\n', '\n\nnone\n', '\n?\n', '\nmaybe\nnone\n', '\ny\n'):
            with self.subTest(stdin=stdin):
                self.command('bash', HITL, stdin=stdin, code=2)

    def test_default_paths_and_project_precedence(self):
        repo = self.root / 'repo'
        nested = repo / 'src'
        nested.mkdir(parents=True)
        (repo / '.git').mkdir()
        project = repo / 'docs/knowledge'
        shared = self.home / '.agents/knowledge'

        def selected(code=0):
            return json.loads(self.kb('where', '--json', cwd=nested, code=code))['selected']

        self.assertIsNone(selected(code=1))
        self.kb('init')
        self.assertTrue((shared / 'index.md').is_file())
        self.assertEqual(selected(), {'scope': 'global', 'path': str(shared)})
        self.kb('new', '-', 'shared', '--type', 'Reference', cwd=nested)
        self.assertTrue((shared / 'shared.md').is_file())
        self.kb('init', project)
        self.assertEqual(selected(), {'scope': 'project', 'path': str(project)})
        self.kb('show', '-', 'shared', cwd=nested, code=2)

    def test_project_init_when_neither_bundle_exists(self):
        (self.root / '.git').mkdir()
        self.kb('init', '-')
        self.assertTrue((self.root / 'docs/knowledge/index.md').is_file())
        self.assertFalse((self.home / '.agents/knowledge').exists())

    def test_invalid_frontmatter_is_an_error_even_without_strict(self):
        for raw, code in [('text', 'E-NO-FRONTMATTER'), ('---\ntype: [\n---', 'E-PARSE'),
                          ('---\ntype: " "\n---', 'E-TYPE')]:
            with self.subTest(raw=raw):
                (self.bundle / 'bad.md').write_text(raw, encoding='utf-8')
                report = json.loads(self.kb('validate', self.bundle, '--json', code=1))
                self.assertFalse(report['conformant'])
                self.assertIn(code, [d['code'] for d in report['diagnostics'] if d['level'] == 'error'])

    def test_stale_includes_the_exact_instant_across_timezones(self):
        self.concept('sample', 'stale_after: 2026-01-01T08:00:00+08:00')
        self.assertFalse(self.show('sample', '--now', '2025-12-31T23:59:59Z')['stale'])
        self.assertTrue(self.show('sample', '--now', '2026-01-01T00:00:00Z')['stale'])

    def test_missing_timezone_warns_and_fails_only_in_strict_mode(self):
        self.concept('sample', 'stale_after: 2026-01-01T08:00:00')
        for flags, code in [((), 0), (('--strict',), 1)]:
            with self.subTest(flags=flags):
                report = json.loads(self.kb('validate', self.bundle, '--json', *flags, code=code))
                self.assertTrue(report['conformant'])
                self.assertIn('W-TIMESTAMP', [d['code'] for d in report['diagnostics']])

    def test_verified_mapping_and_list_determine_trust(self):
        machine = '{by: process:nightly, at: 2026-01-01T00:00:00Z}'
        human = '{by: human:reviewer, at: 2026-01-01T00:00:00Z}'
        for fields, tier in [('', 'unverified'), (f'verified: {machine}', 'machine-confirmed'),
                             (f'verified: {human}', 'human-reviewed'),
                             (f'verified: [{machine}, {human}]', 'human-reviewed')]:
            with self.subTest(fields=fields):
                self.concept('sample', fields)
                self.assertEqual(self.show('sample')['trust'], tier)

    def test_computation_requires_runtime_but_not_parameters(self):
        kind = ('--type', 'Attested Computation')
        self.kb('new', self.bundle, 'invalid', *kind, code=2)
        options = (*kind, '--runtime', 'postgres', '--description', 'Example',
                   '--executor', 'https://example.invalid/run',
                   '--attester', 'https://example.invalid/check')
        self.kb('new', self.bundle, 'fixed', *options)
        self.assertNotIn('parameters', self.show('fixed')['frontmatter'])
        self.kb('new', self.bundle, 'filtered', *options,
                '--param', 'year:integer', '--param', 'region:string:optional')
        self.assertEqual(self.show('filtered')['frontmatter']['parameters'], [
            {'name': 'year', 'type': 'integer', 'required': True},
            {'name': 'region', 'type': 'string', 'required': False},
        ])
        self.kb('index', self.bundle, '--write')
        self.kb('validate', self.bundle, '--strict')

    def test_index_drift_and_backlinks(self):
        self.concept('tables/orders')
        self.concept('metrics/count', body='[Orders](/tables/orders.md)')
        self.kb('index', self.bundle, '--check', code=1)
        self.assertFalse((self.bundle / 'index.md').exists())
        self.kb('index', self.bundle, '--write')
        self.kb('index', self.bundle, '--check')
        self.assertIn('(orders.md)', (self.bundle / 'tables/index.md').read_text(encoding='utf-8'))
        self.assertEqual(self.show('tables/orders')['backlinks'], ['metrics/count'])


if __name__ == '__main__':
    unittest.main()
