import subprocess
import tempfile
import unittest
from pathlib import Path


class ReviewScopeTests(unittest.TestCase):
    def git(self, repo, *args):
        result = subprocess.run(['git', *args], cwd=repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_uncommitted_scope_covers_staged_unstaged_and_untracked(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            self.git(repo, 'init', '-q')
            (repo / 'staged.txt').write_text('base\n', encoding='utf-8')
            (repo / 'unstaged.txt').write_text('base\n', encoding='utf-8')
            self.git(repo, 'add', '.')
            self.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                     'commit', '-qm', 'base')
            (repo / 'staged.txt').write_text('staged\n', encoding='utf-8')
            (repo / 'unstaged.txt').write_text('unstaged\n', encoding='utf-8')
            (repo / 'untracked.txt').write_text('new\n', encoding='utf-8')
            self.git(repo, 'add', 'staged.txt')

            self.assertEqual(self.git(repo, 'diff', '--cached', '--name-only').splitlines(), ['staged.txt'])
            self.assertEqual(self.git(repo, 'diff', '--name-only').splitlines(), ['unstaged.txt'])
            self.assertEqual(set(self.git(repo, 'diff', 'HEAD', '--name-only').splitlines()),
                             {'staged.txt', 'unstaged.txt'})
            self.assertEqual(self.git(repo, 'ls-files', '--others', '--exclude-standard').splitlines(),
                             ['untracked.txt'])
            self.assertEqual(self.git(repo, 'diff', 'HEAD...HEAD', '--name-only'), '')


if __name__ == '__main__':
    unittest.main()
