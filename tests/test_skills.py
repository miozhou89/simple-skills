"""Run from the repository root with python -B -m unittest discover -s tests."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1] / 'skills' / 'engineering'
CREATOR = ROOT / 'skill-creator'


class SkillTests(unittest.TestCase):
    def test_repository_metadata(self):
        for skill in sorted(ROOT.iterdir()):
            if not skill.is_dir():
                continue
            with self.subTest(skill=skill.name):
                text = (skill / 'SKILL.md').read_text(encoding='utf-8')
                match = re.match(r'^---\n(.*?)\n---(?:\n|$)', text, re.DOTALL)
                self.assertIsNotNone(match)
                metadata = yaml.safe_load(match.group(1))
                self.assertEqual(metadata['name'], skill.name)
                self.assertTrue(metadata['name'].strip())
                self.assertTrue(metadata['description'].strip())

    def test_relative_markdown_links(self):
        link_pattern = re.compile(r'(?<!!)\[[^]\n]*\]\(([^)]+)\)')
        for document in ROOT.rglob('*.md'):
            fenced = False
            for line_number, line in enumerate(document.read_text(encoding='utf-8').splitlines(), 1):
                if re.match(r'^\s*(`{3,}|~{3,})', line):
                    fenced = not fenced
                    continue
                if fenced:
                    continue
                for match in link_pattern.finditer(line):
                    target = match.group(1).strip()
                    if target.startswith('<') and target.endswith('>'):
                        target = target[1:-1]
                    target = target.split('#', 1)[0]
                    if not target or re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', target) or target.startswith(('/', '{', '<')):
                        continue
                    with self.subTest(document=document.relative_to(ROOT), line=line_number, target=target):
                        self.assertTrue((document.parent / target).exists(),
                                        f'{document}:{line_number}: missing {target}')

    def test_evaluation_scenarios(self):
        categories = {'trigger-positive', 'trigger-negative', 'behavior', 'boundary'}
        for skill in sorted(ROOT.iterdir()):
            if not skill.is_dir():
                continue
            with self.subTest(skill=skill.name):
                data = json.loads((skill / 'evals/evals.json').read_text(encoding='utf-8'))
                self.assertEqual(data['skill_name'], skill.name)
                self.assertEqual({case['category'] for case in data['evals']}, categories)
                ids = [case['id'] for case in data['evals']]
                self.assertEqual(len(ids), len(set(ids)))
                for case in data['evals']:
                    self.assertTrue(case['prompt'].strip())
                    self.assertTrue(case['expected_output'].strip())
                    self.assertIsInstance(case.get('files', []), list)

    def test_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp) / 'example'
            skill.mkdir()
            for name, description, valid in [
                ('example', 'ok', True), ('', 'ok', False), ('example', '   ', False),
                ('wrong', 'ok', False), ('example', '<path>', False),
            ]:
                with self.subTest(name=name, description=description):
                    meta = yaml.safe_dump(dict(name=name, description=description))
                    (skill / 'SKILL.md').write_text(f'---\n{meta}---\n')
                    result = subprocess.run([sys.executable, '-B', 'scripts/quick_validate.py', skill],
                                            cwd=CREATOR, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0 if valid else 1, result.stdout + result.stderr)
                    self.assertFalse(result.stderr)

    def test_packages(self):
        with tempfile.TemporaryDirectory() as temp:
            for skill in sorted(ROOT.iterdir()):
                if not skill.is_dir() or skill.name.startswith('.'):
                    continue
                with self.subTest(skill=skill.name):
                    result = subprocess.run([sys.executable, '-B', '-m', 'scripts.package_skill', skill, temp],
                                            cwd=CREATOR, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    with zipfile.ZipFile(Path(temp) / f'{skill.name}.skill') as package:
                        self.assertIsNone(package.testzip())
                        for path in skill.rglob('*'):
                            relative = path.relative_to(skill)
                            if not path.is_file() or relative.parts[0] == 'evals':
                                continue
                            if {'__pycache__', 'node_modules'} & set(relative.parts):
                                continue
                            if path.name == '.DS_Store' or path.suffix == '.pyc':
                                continue
                            self.assertEqual(package.read(path.relative_to(ROOT).as_posix()), path.read_bytes())
