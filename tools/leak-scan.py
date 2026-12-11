#!/usr/bin/env python3
"""Lab-name, secret and text scan for this repo.

Fails when a tracked file, a staged file, a file path or a commit message holds
a term from a git-ignored deny list (real lab names, and words and people's
names that must not be written into the repo), something that looks like a
token, key or password, or an internal script.google.com, Google Drive or
Google Docs link. Tracked text files and commit messages also fail on an em
dash. Every tracked file is scanned: this repo is public, and lab values come from the cluster.

Modes (one or more):
  --staged          files staged for the next commit, as staged (pre-commit hook)
  --tree            every tracked file in the working tree (CI)
  --message FILE    one commit message file (commit-msg hook)
  --commits RANGE   the messages of the commits in RANGE, for example A..B (CI)

The deny list comes from, in order:
  1. the LEAK_SCAN_TERMS environment variable (CI reads it from a secret);
  2. the file named by LEAK_SCAN_TERMS_FILE;
  3. .leak-scan-terms at the repo root (git-ignored).
One term per line. Blank lines and lines starting with # are ignored. Matching
ignores case, and a term only matches where it is not part of a longer run of
letters and digits.

Findings name the file, the line and the term's number in the list, never the
term itself, so the output can go in a CI log. Secret findings name the rule,
never the value. A line that holds "leak-scan: allow-secret" is skipped by the
secret rules only; deny-list terms, links and em dashes are never allowed.

Exit codes: 0 clean, 1 findings, 2 usage or setup error.
"""
import argparse
import os
import re
import subprocess
import sys

TERMS_FILE = '.leak-scan-terms'
ALLOW_SECRET = 'leak-scan: allow-secret'
BINARY_SNIFF = 8000
EM_DASH = '\u2014'
SCISSORS = '------------------------ >8 ------------------------'
EM_DASH_EXTENSIONS = ('.md', '.yaml', '.yml', '.java', '.js', '.mjs', '.html', '.css', '.properties', '.py')
# A link, not a bare mention of the domain: the host must be followed by a path.
GOOGLE_LINK = re.compile(r'(?<![A-Za-z0-9.\-])(?:script|drive|docs)\.google\.com/', re.I)

SECRET_RULES = [
    ('private key block', re.compile(r'-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----')),
    ('GitHub token', re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})')),
    ('GitLab token', re.compile(r'\bgl(?:pat|dt|rt|ptt|ft|soat|cbt|imt)-[A-Za-z0-9_\-]{20,}')),
    ('OpenShift token', re.compile(r'\bsha256~[A-Za-z0-9_\-]{40,}')),
    ('SonarQube token', re.compile(r'\bsq[pau]_[0-9a-f]{40}\b')),
    ('AWS access key', re.compile(r'\b(?:AKIA|ASIA)[0-9A-Z]{16}\b')),
    ('Google API key', re.compile(r'\bAIza[0-9A-Za-z_\-]{35}')),
    ('Slack token', re.compile(r'\bxox[abposr]-[0-9A-Za-z\-]{10,}')),
    ('AI API key', re.compile(r'\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{32,}')),
    ('JSON web token', re.compile(r'\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}')),
]
# user:password@ in a URL. The password must not be a placeholder.
URL_CREDENTIALS = re.compile(r'[A-Za-z][A-Za-z0-9+.\-]*://[^/\s:@\'"]+:([^/\s:@\'"]{3,})@')
# key: value or key=value where the key names a secret.
ASSIGNMENT = re.compile(
    r'(?i)\b[\w.\-]*(?:password|passwd|pwd|secret|token|api[_\-]?key|access[_\-]?key|private[_\-]?key|credential)s?\b'
    r'["\']?\s*[:=]\s*["\']?([^\s"\'`,;]{8,})')
PLACEHOLDER = re.compile(r'[${}<>%*]|^\.\.\.|^(?:x+|changeme|example|dummy|redacted|placeholder|none|null|true|false)$', re.I)


def git(*args, check=True):
    return subprocess.run(['git', *args], capture_output=True, check=check).stdout


def repo_root():
    try:
        return git('rev-parse', '--show-toplevel').decode().strip()
    except subprocess.CalledProcessError:
        sys.exit('leak-scan: not inside a git repository')


def load_terms(root):
    text = os.environ.get('LEAK_SCAN_TERMS')
    source = 'LEAK_SCAN_TERMS'
    if not text:
        path = os.environ.get('LEAK_SCAN_TERMS_FILE') or os.path.join(root, TERMS_FILE)
        source = path
        try:
            with open(path, encoding='utf-8') as f:
                text = f.read()
        except FileNotFoundError:
            return [], None
    terms = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            terms.append(line)
    return terms, source


def term_patterns(terms):
    return [re.compile(r'(?<![A-Za-z0-9])' + re.escape(t) + r'(?![A-Za-z0-9])', re.I) for t in terms]


def looks_secret(value):
    if PLACEHOLDER.search(value):
        return False
    if re.fullmatch(r'[A-Z][A-Z0-9_]*', value):   # an environment variable name
        return False
    if re.fullmatch(r'[a-z0-9]+(?:[.\-][a-z0-9]+)*', value) and not re.search(r'\d', value):
        return False                              # a resource or key name, such as gitlab-token
    if re.fullmatch(r'[\w.\-]+\([^)]*\)?', value):  # a function call
        return False
    has_letter = re.search(r'[A-Za-z]', value)
    has_digit = re.search(r'\d', value)
    return bool(has_letter and (has_digit or len(value) >= 16))


def excluded(path):
    return path == TERMS_FILE


class Scan:
    def __init__(self, patterns):
        self.patterns = patterns
        self.findings = []
        self.files = 0
        self.skipped_binary = []

    def text(self, where, text, em_dash=False):
        for n, line in enumerate(text.splitlines(), 1):
            for i, p in enumerate(self.patterns, 1):
                if p.search(line):
                    self.findings.append(f'{where}:{n}: deny-list term (term {i} in the list)')
            if GOOGLE_LINK.search(line):
                self.findings.append(f'{where}:{n}: script.google.com, Drive or Docs link (link hidden)')
            if em_dash and EM_DASH in line:
                self.findings.append(f'{where}:{n}: em dash')
            if ALLOW_SECRET in line:
                continue
            for name, rule in SECRET_RULES:
                if rule.search(line):
                    self.findings.append(f'{where}:{n}: {name} (value hidden)')
            for m in URL_CREDENTIALS.finditer(line):
                if not PLACEHOLDER.search(m.group(1)):
                    self.findings.append(f'{where}:{n}: password in a URL (value hidden)')
            for m in ASSIGNMENT.finditer(line):
                if looks_secret(m.group(1)):
                    self.findings.append(f'{where}:{n}: password or token assignment (value hidden)')

    def file(self, path, data):
        self.files += 1
        for i, p in enumerate(self.patterns, 1):
            if p.search(path):
                self.findings.append(f'{path}: deny-list term in the file path (term {i} in the list)')
        if b'\0' in data[:BINARY_SNIFF]:
            self.skipped_binary.append(path)
            return
        self.text(path, data.decode('utf-8', errors='replace'), em_dash=path.lower().endswith(EM_DASH_EXTENSIONS))


def staged_files():
    out = git('diff', '--cached', '--name-only', '--diff-filter=ACMR', '-z')
    return [p for p in out.decode().split('\0') if p]


def tracked_files():
    out = git('ls-files', '-z')
    return [p for p in out.decode().split('\0') if p]


def commit_messages(rng):
    start, sep, end = rng.partition('..')
    if not sep:
        start, end = '', rng
    end = end or 'HEAD'
    known = bool(start) and set(start) != {'0'} and subprocess.run(
        ['git', 'cat-file', '-e', f'{start}^{{commit}}'], capture_output=True).returncode == 0
    args = [f'{start}..{end}'] if known else ['-1', end]
    if start and not known and set(start) != {'0'}:
        print(f'leak-scan: warning: {start[:12]} is not in this clone; scanning only {end[:12]}', file=sys.stderr)
    out = git('log', '--format=%H%x00%B%x01', *args)
    for entry in out.decode(errors='replace').split('\x01'):
        entry = entry.strip('\n')
        if entry:
            sha, _, body = entry.partition('\0')
            yield sha[:12], body


def read_message(path):
    """The message as git will store it: no comment lines, nothing below the scissors line."""
    lines = []
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('#'):
                if SCISSORS in line:   # git commit -v puts the staged diff below this line
                    break
                continue
            lines.append(line)
    return ''.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Lab-name, secret and text scan of every tracked file.')
    ap.add_argument('--staged', action='store_true', help='scan files staged for commit, as staged')
    ap.add_argument('--tree', action='store_true', help='scan every tracked file in the working tree')
    ap.add_argument('--message', metavar='FILE', help='scan one commit message file')
    ap.add_argument('--commits', metavar='RANGE', help='scan the messages of the commits in RANGE')
    ap.add_argument('--require-terms', action='store_true', help='fail if no deny list is configured')
    a = ap.parse_args()
    if not (a.staged or a.tree or a.message or a.commits):
        ap.error('give at least one of --staged, --tree, --message, --commits')

    root = repo_root()
    os.chdir(root)
    terms, source = load_terms(root)
    if not terms:
        msg = ('no deny list configured: set LEAK_SCAN_TERMS, or write the terms to '
               f'{TERMS_FILE} at the repo root (git-ignored), one per line')
        if a.require_terms:
            print(f'leak-scan: {msg}', file=sys.stderr)
            return 2
        print(f'leak-scan: warning: {msg}. The secret, link and em dash rules still ran.', file=sys.stderr)
    if subprocess.run(['git', 'ls-files', '--error-unmatch', TERMS_FILE], capture_output=True).returncode == 0:
        print(f'leak-scan: {TERMS_FILE} is tracked by git; remove it from the index', file=sys.stderr)
        return 2

    scan = Scan(term_patterns(terms))
    if a.staged:
        for path in staged_files():
            if not excluded(path):
                scan.file(path, git('show', f':{path}'))
    if a.tree:
        for path in tracked_files():
            if excluded(path) or not os.path.isfile(path):
                continue
            with open(path, 'rb') as f:
                scan.file(path, f.read())
    if a.message:
        scan.text('commit message', read_message(a.message), em_dash=True)
    if a.commits:
        for sha, body in commit_messages(a.commits):
            scan.text(f'commit {sha} message', body, em_dash=True)

    for line in scan.findings:
        print(line)
    note = f', {len(scan.skipped_binary)} binary not read' if scan.skipped_binary else ''
    summary = f'leak-scan: {scan.files} files{note}, {len(terms)} deny-list terms, {len(scan.findings)} findings'
    if scan.findings:
        print(summary + '. Remove them; lab values come from the cluster at run time.', file=sys.stderr)
        return 1
    print(summary, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
