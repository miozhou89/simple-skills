import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = (Path(__file__).resolve().parents[1] / 'skills/engineering/skill-translator/scripts/translator.py')
DOC = '''---
name: example
description: Translate me
metadata:
  mode: strict
---
# Guide
Read [this](docs/info.md) https://example.org/ref
Use `run` $HOME ${USER} {{value}} {name} MODE=fast
allow_implicit_invocation: false
````python
print('```')
````
~~~sh
echo OK
~~~
'''


class TranslatorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.src = self.base / 'source tree'
        self.dst = self.base / 'copy tree'
        (self.src / 'empty').mkdir(parents=True)
        (self.src / 'SKILL.md').write_text(DOC, encoding='utf-8')
        (self.src / '.asset').write_bytes(b'\xff\x00')
        self.doc = self.dst / 'SKILL.md'

    def cli(self, action, *options, target=None, error=None):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), action, self.src.name, target or self.dst.name, *options],
            cwd=self.base, capture_output=True, text=True, check=False,
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_relative_paths_and_review_edits(self):
        self.cli('copy')
        self.assertTrue((self.dst / 'empty').is_dir())
        self.assertFalse((self.src / self.dst.name).exists())
        translated = DOC.replace('Translate me', '翻译').replace('Guide', '指南').replace('this', '这里')
        self.doc.write_text(translated, encoding='utf-8')
        self.cli('verify')
        self.doc.write_text(translated.replace('echo OK', 'echo NO'), encoding='utf-8')
        self.cli('verify', error='fenced code')
        self.assertEqual((self.src / 'SKILL.md').read_text(encoding='utf-8'), DOC)

    def test_protected_literals(self):
        self.cli('copy')
        for token, reason in [('example\n', 'frontmatter'), ('strict', 'frontmatter'),
                              ('print', 'fenced code'), ('run', 'inline code'), ('docs/info', 'link'),
                              ('example.org', 'URL'), ('HOME', 'variable'), ('USER', 'variable'),
                              ('value', 'variable'), ('{name}', 'variable'), ('fast', 'config'),
                              ('false', 'config'), ('# Guide', 'heading')]:
            with self.subTest(token=token):
                self.doc.write_text(DOC.replace(token, 'changed'), encoding='utf-8')
                self.cli('verify', error=reason)

    def test_whitelist_and_structure(self):
        (self.src / 'guide.txt').write_text('Guide', encoding='utf-8')
        options = ('--edit', 'guide.txt')
        self.cli('copy', *options)
        (self.dst / 'guide.txt').write_text('指南', encoding='utf-8')
        self.cli('verify', *options)
        self.cli('verify', error='byte mismatch')
        self.doc.write_text('Changed', encoding='utf-8')
        self.cli('verify', *options, error='byte mismatch')
        (self.dst / '.asset').write_bytes(b'\xfe\x00')
        self.cli('verify', *options, error='.asset')
        (self.dst / '.asset').unlink()
        self.cli('verify', *options, error='tree mismatch')

    def test_reject_overlap_existing_and_escape(self):
        for target in (self.src.name, self.src.name + '/inside', '.'):
            self.cli('copy', target=target, error='disjoint')
        self.cli('copy', '--edit', '../SKILL.md', error='unknown edit')
        self.cli('copy')
        self.doc.write_bytes(b'keep')
        self.cli('copy', error='copy tree')
        self.assertEqual(self.doc.read_bytes(), b'keep')

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX links')
    def test_links(self):
        link = self.src / 'link'
        link.symlink_to(self.base)
        self.cli('copy', error='unsafe entry')
        self.assertFalse(self.dst.exists())
        link.unlink()
        self.dst.symlink_to(self.src)
        self.cli('copy', error='symlink')
        self.dst.unlink()
        self.cli('copy')
        self.doc.unlink()
        os.link(self.src / 'SKILL.md', self.doc)
        self.cli('verify', error='unsafe entry')


if __name__ == '__main__':
    unittest.main()
