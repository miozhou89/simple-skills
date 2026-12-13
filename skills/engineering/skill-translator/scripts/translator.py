"""Copy an isolated document tree or check its mechanical invariants (stdlib only)."""
import argparse
from pathlib import Path
import re
import shutil
import stat


TOKENS = {
    'inline code': r'(?<!`)(`+)(?!`)(.+?)\1(?!`)',
    'URL': r'https?://[^\s<>"`，。；！？、）]+(?<![.,;!?])',
    'link': r'\]\((?:[^()\n]|\([^()\n]*\))*\)|^\s*\[[^\]]+\]:[ \t]*\S+',
    'variable': r'(?a:\$\{[^}\n]+\}|\$[\w@#?]+|\{\{[^}\n]+\}\}|\{[\w.-]+\}|%\w+%)',
    'config': r'''(?:["']?[A-Za-z_][\w.-]*["']?\s*=\s*|["'][\w.-]+["']\s*:\s*)(?:"[^"\n]*"|'[^'\n]*'|[^\s,;，。；}]+)|^[ \t]*[\w.-]+:[ \t]+(?:true|false|null|\d+)[ \t]*$''',
    'config key': r'^[ \t]*(?:- )?[A-Za-z][A-Za-z0-9]*[_-][A-Za-z0-9_-]+:[ \t]*[^\r\n]*',
    'policy': r'disable-model-invocation|allow_implicit_invocation|user-invoked|model-invoked',
    'comment': r'<!--[\s\S]*?-->',
    'heading': r'^[ \t]{0,3}#{1,6}[ \t]+',
}


def protected(path):
    text = path.read_bytes().decode('utf-8-sig')
    front = []
    description = []
    lines = text.splitlines(keepends=True)
    if lines and lines[0].strip() == '---':
        block = False
        for i, line in enumerate(lines[1:], 1):
            if line.rstrip() == '---':
                lines = lines[i + 1:]
                break
            if line.startswith('description:'):
                value = line.partition(':')[2].strip()
                block = bool(re.fullmatch(r'[>|][-+]?', value))
                front.append(line if block or not value else 'description:')
                description.append(line)
            elif block and line.startswith(' '):
                description.append(line)
            else:
                block = False
                front.append(line)
        else:
            raise ValueError(f'{path}: unclosed frontmatter')

    body, fences = [], []
    closing = None
    for line in lines:
        if closing:
            fences.append(line)
            if closing.fullmatch(line):
                closing = None
        else:
            match = re.match(r'^[ \t]*(`{3,}|~{3,})', line)
            if match:
                mark = match[1]
                closing = re.compile(r'[ \t]*' + mark[0] + '{%d,}' % len(mark) + r'\s*')
                fences.append(line)
            else:
                body.append(line)
    if closing:
        raise ValueError(f'{path}: unclosed fence')
    # Include protected literals even inside a translatable description.
    result = {'frontmatter': front, 'fenced code': fences}
    content = ''.join(description + body)
    for name, pattern in TOKENS.items():
        result[name] = [m[0] for m in re.finditer(pattern, content, re.MULTILINE)]
    return result


def root(path):
    path = path.absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f'symlink in path: {path}')
    return path.parent.resolve(strict=True) / path.name if not path.exists() else path.resolve(strict=True)


def tree(base, output=False):
    if not base.is_dir():
        raise ValueError(f'not a directory: {base}')
    entries = {}

    def visit(directory):
        for p in directory.iterdir():
            info = p.lstat()
            if stat.S_ISDIR(info.st_mode):
                entries[p.relative_to(base)] = 'dir'
                visit(p)
            elif stat.S_ISREG(info.st_mode) and (not output or info.st_nlink == 1):
                entries[p.relative_to(base)] = 'file'
            else:
                raise ValueError(f'unsafe entry: {p}')
    visit(base)
    return entries


def run(action, source, target, edit=None):
    src, dst = root(source), root(target)
    if src == dst or src in dst.parents or dst in src.parents:
        raise ValueError('source and target must be disjoint')
    original = tree(src)
    files = {p for p, kind in original.items() if kind == 'file'}
    editable = set(edit) if edit else {p for p in files if p.suffix == '.md'}
    if not editable <= files:
        raise ValueError(f'unknown edit paths: {editable - files}')
    if action == 'copy':
        # Exclusive creation; never merge, replace, or clean an existing tree.
        dst.mkdir()
        for p in original:
            if p in files:
                shutil.copy2(src / p, dst / p)
            else:
                (dst / p).mkdir()
    actual = tree(dst, output=True)
    for p in sorted(original.keys() | actual.keys()):
        if original.get(p) != actual.get(p):
            raise ValueError(f'tree mismatch: {p}')
        if p not in files:
            continue
        if action == 'copy' or p not in editable:
            if (src / p).read_bytes() != (dst / p).read_bytes():
                raise ValueError(f'byte mismatch: {p}')
        else:
            before, after = protected(src / p), protected(dst / p)
            for key in before:
                if before[key] != after[key]:
                    raise ValueError(f'{p}: {key} mismatch')
    print(f'{action} OK: {len(files)} files, {len(editable)} editable; semantic review separate')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['copy', 'verify'])
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('--edit', type=Path, action='append', help='editable relative file (repeat; default all *.md)')
    args = parser.parse_args()
    try:
        run(**vars(args))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
