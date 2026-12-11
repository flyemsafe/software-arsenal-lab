#!/usr/bin/env python3
"""Tests for tools/leak-scan.py and the hooks in tools/hooks, with dummy values only.

Each test runs in a throwaway git repo with a copy of the scanner and hooks.
The secret-shaped samples are built at run time, so this file passes the scan.
Run: python3 -I tools/test-leak-scan.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCANNER = os.path.join(HERE, 'leak-scan.py')
HOOKS = os.path.join(HERE, 'hooks')

def j(*parts):
    return ''.join(parts)


# Dummy deny-list terms. None of them is a real lab value, word or name.
HOST = 'gitlab-dummy.apps.cluster-zq9x7.example.invalid'
CLUSTER = 'cluster-zq9x7'
USER = 'labuser-dummy42'
WORD = 'zzdummyword'
PERSON = 'Quinn Dummyname'
TERMS = f'# dummy terms for the tests\n\n{HOST}\n{CLUSTER}\n{USER}\n{WORD}\n{PERSON}\n'
EM_DASH = '\u2014'
LINKS = [j('https://', 'script.', 'google.com', '/macros/s/AKfyDummy/exec'),
         j('https://', 'drive.', 'google.com', '/drive/folders/1DummyFolder'),
         j('docs.', 'google.com', '/document/d/1DummyDoc/edit')]


# Secret-shaped dummies, assembled so no literal sample sits in this file.
SECRETS = {
    'GitHub token': j('gh', 'p_', 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8'),
    'GitLab token': j('gl', 'pat-', 'Zz9Yy8Xx7Ww6Vv5Uu4Tt3'),
    'OpenShift token': j('sha', '256~', 'Q' * 20, 'w' * 23),
    'AWS access key': j('AK', 'IA', 'ABCDEFGHIJ234567'),
    'private key block': j('-----BEGIN ', 'RSA PRIVATE', ' KEY-----'),
    'SonarQube token': j('sq', 'p_', '0123456789abcdef' * 2, '01234567'),
    'password in a URL': j('https://deploy', ':', 'Hunter2Hunter2', '@git.example.invalid/x.git'),
    'password or token assignment': j('db_pass', 'word: ', 'Xk9fj2LmQp7'),
}
NOT_SECRETS = [
    'password: ${DB_PASSWORD}',
    "SONAR_PASSWORD='<your local admin password>' tools/sonar-lab-gate.sh",
    'tokenSecret: gitlab-token',
    'secretKeyRef:',
    'password: changeme',
    'key: password',
    'token: ${{ secrets.LEAK_SCAN_TERMS }}',
    'passwordEnv: SONAR_PASSWORD',
]

failures = []


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f': {detail}' if detail and not cond else ''))
    if not cond:
        failures.append(name)


def run(cmd, cwd, env=None, inp=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith('LEAK_SCAN_')}
    e.update({'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@example.invalid',
              'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 'test@example.invalid'})
    e.update(env or {})
    return subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True, input=inp)


class Repo:
    def __init__(self, terms=TERMS):
        self.dir = tempfile.mkdtemp(prefix='leak-scan-test-')
        run(['git', 'init', '-q', '-b', 'main'], self.dir)
        os.makedirs(os.path.join(self.dir, 'tools'))
        shutil.copy(SCANNER, os.path.join(self.dir, 'tools', 'leak-scan.py'))
        shutil.copytree(HOOKS, os.path.join(self.dir, 'tools', 'hooks'))
        self.write('.gitignore', '.leak-scan-terms\n')
        if terms is not None:
            self.write('.leak-scan-terms', terms)
        self.write('README.md', 'A clean file.\n')
        run(['git', 'add', '-A'], self.dir)
        run(['git', 'commit', '-q', '--no-verify', '-m', 'start'], self.dir)

    def write(self, path, text, mode='w'):
        full = os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, mode) as f:
            f.write(text)

    def add(self, path, text):
        self.write(path, text)
        run(['git', 'add', '--', path], self.dir)

    def scan(self, *args, env=None):
        return run([sys.executable, '-I', 'tools/leak-scan.py', *args], self.dir, env)

    def git(self, *args):
        return run(['git', *args], self.dir)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def no_term_in(out):
    low = out.lower()
    return all(t.lower() not in low for t in (HOST, CLUSTER, USER, WORD, PERSON))


def test_staged():
    r = Repo()
    try:
        r.add('docs/clean.md', 'Nothing to see.\n')
        p = r.scan('--staged')
        check('staged: clean file passes', p.returncode == 0, p.stdout + p.stderr)

        r.add('docs/notes.md', f'line one\nopen https://{HOST}/dev\n')
        p = r.scan('--staged')
        check('staged: lab host fails', p.returncode == 1, p.stdout + p.stderr)
        check('staged: finding names file and line', 'docs/notes.md:2: deny-list term (term 1' in p.stdout, p.stdout)
        check('staged: output never shows the term', no_term_in(p.stdout + p.stderr), p.stdout)

        # What is staged counts, not the working tree.
        r.write('docs/notes.md', 'cleaned in the working tree only\n')
        p = r.scan('--staged')
        check('staged: reads the index, not the working tree', p.returncode == 1, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/notes.md')

        r.add('docs/mixed-case.md', f'cluster {CLUSTER.upper()} is up\n')
        p = r.scan('--staged')
        check('staged: matching ignores case', p.returncode == 1, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/mixed-case.md')

        r.add('docs/longer.md', f'{CLUSTER}9 and x{CLUSTER} are other names\n')
        p = r.scan('--staged')
        check('staged: no match inside a longer name', p.returncode == 0, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/longer.md')

        r.add(f'docs/{USER}-notes.md', 'clean body\n')
        p = r.scan('--staged')
        check('staged: lab name in a file path fails', p.returncode == 1 and 'in the file path' in p.stdout, p.stdout)
        r.git('rm', '-q', '-f', '--cached', f'docs/{USER}-notes.md')

        r.add('lab/lab-values.yaml', f'gitlab_host: {HOST}\n')
        p = r.scan('--staged')
        check('staged: lab/ is scanned too', p.returncode == 1, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'lab/lab-values.yaml')

        r.write('docs/image.bin', '\0\0' + HOST, mode='w')
        r.git('add', 'docs/image.bin')
        p = r.scan('--staged')
        check('staged: binary content is not read', p.returncode == 0 and '1 binary not read' in p.stderr, p.stderr)
    finally:
        r.close()


def test_secrets():
    r = Repo()
    try:
        for name, sample in SECRETS.items():
            path = 'docs/' + name.replace(' ', '-') + '.txt'
            r.add(path, f'config\n{sample}\n')
            p = r.scan('--staged')
            check(f'secret: {name} is found', p.returncode == 1 and f'{path}:2: {name}' in p.stdout, p.stdout)
            value = sample.split(': ')[-1]
            check(f'secret: {name} value is not printed', value not in p.stdout + p.stderr)
            r.git('rm', '-q', '-f', '--cached', path)
        r.add('docs/placeholders.yaml', '\n'.join(NOT_SECRETS) + '\n')
        p = r.scan('--staged')
        check('secret: placeholders and references pass', p.returncode == 0, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/placeholders.yaml')

        sample = SECRETS['GitLab token']
        r.add('docs/allowed.md', f'example: {sample}  # leak-scan: allow-secret\n')
        p = r.scan('--staged')
        check('secret: allow-secret marker skips the secret rules', p.returncode == 0, p.stdout)
        r.add('docs/allowed.md', f'{HOST}  # leak-scan: allow-secret\n')
        p = r.scan('--staged')
        check('secret: allow-secret marker never allows a lab name', p.returncode == 1, p.stdout)
    finally:
        r.close()


def test_tree_messages_and_terms():
    r = Repo()
    try:
        p = r.scan('--tree')
        check('tree: clean repo passes', p.returncode == 0, p.stdout + p.stderr)
        r.write('docs/old.md', f'see {CLUSTER}\n')
        r.git('add', 'docs/old.md')
        r.git('commit', '-q', '--no-verify', '-m', 'add notes')
        p = r.scan('--tree')
        check('tree: committed lab name fails', p.returncode == 1 and 'docs/old.md:1' in p.stdout, p.stdout)
        r.git('rm', '-q', 'docs/old.md')
        r.git('commit', '-q', '--no-verify', '-m', f'remove the {USER} notes')

        r.write('msg.txt', f'Deploy to {HOST}\n# {HOST} in a comment line is ignored\n')
        p = r.scan('--message', 'msg.txt')
        check('message: lab name in a commit message fails', p.returncode == 1 and 'commit message:1' in p.stdout, p.stdout)
        r.write('msg.txt', f'Clean message\n# {HOST} only in a comment line\n')
        p = r.scan('--message', 'msg.txt')
        check('message: git comment lines are skipped', p.returncode == 0, p.stdout)

        p = r.scan('--commits', 'HEAD~2..HEAD')
        check('commits: lab name in a pushed message fails', p.returncode == 1 and 'message' in p.stdout, p.stdout)
        p = r.scan('--commits', 'HEAD~2..HEAD~1')
        check('commits: clean range passes', p.returncode == 0, p.stdout)
        p = r.scan('--commits', '0' * 40 + '..HEAD')
        check('commits: a new branch scans its last commit', p.returncode == 1, p.stdout)
        p = r.scan('--commits', 'f' * 40 + '..HEAD~1')
        check('commits: an unknown start falls back to the last commit',
              p.returncode == 0 and 'is not in this clone' in p.stderr, p.stdout + p.stderr)

        os.remove(os.path.join(r.dir, '.leak-scan-terms'))
        p = r.scan('--tree', '--require-terms')
        check('terms: --require-terms with no terms exits 2', p.returncode == 2, p.stderr)
        p = r.scan('--tree')
        check('terms: no terms only warns, secret rules still run', p.returncode == 0 and 'warning' in p.stderr, p.stderr)
        r.add('docs/env.md', f'host {HOST}\n')
        p = r.scan('--staged', env={'LEAK_SCAN_TERMS': f'{HOST}\n'})
        check('terms: LEAK_SCAN_TERMS from the environment', p.returncode == 1, p.stdout)
        r.write('elsewhere.txt', f'{HOST}\n')
        p = r.scan('--staged', env={'LEAK_SCAN_TERMS_FILE': os.path.join(r.dir, 'elsewhere.txt')})
        check('terms: LEAK_SCAN_TERMS_FILE', p.returncode == 1, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/env.md')

        r.write('.leak-scan-terms', TERMS)
        r.git('add', '-f', '.leak-scan-terms')
        p = r.scan('--staged')
        check('terms: a tracked terms file is refused', p.returncode == 2, p.stderr)
    finally:
        r.close()


def test_text_rules():
    r = Repo()
    try:
        r.add('docs/people.md', f'Reviewed by {PERSON.lower()} and noted as {WORD}.\n')
        p = r.scan('--staged')
        check('text: a word and a name from the deny list fail',
              p.returncode == 1 and 'term 4' in p.stdout and 'term 5' in p.stdout, p.stdout)
        check('text: output never shows the word or the name', no_term_in(p.stdout + p.stderr), p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/people.md')

        for ext in ('md', 'yaml', 'java', 'js', 'html', 'css', 'properties'):
            path = f'docs/dash.{ext}'
            r.add(path, f'one\ntwo {EM_DASH} three\n')
            p = r.scan('--staged')
            check(f'text: em dash in .{ext} fails', p.returncode == 1 and f'{path}:2: em dash' in p.stdout, p.stdout)
            r.git('rm', '-q', '-f', '--cached', path)
        r.add('docs/dash.txt', f'two {EM_DASH} three\n')
        p = r.scan('--staged')
        check('text: em dash outside the listed file types passes', p.returncode == 0, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/dash.txt')
        r.add('docs/escape.py', "DASH = '\\u2014'  # an escape, not the character\n")
        p = r.scan('--staged')
        check('text: an escaped em dash passes', p.returncode == 0, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/escape.py')

        for i, link in enumerate(LINKS):
            path = f'docs/link{i}.md'
            r.add(path, f'See {link} for the notes.\n')
            p = r.scan('--staged')
            check(f'text: link {i + 1} of {len(LINKS)} fails', p.returncode == 1 and f'{path}:1: script.google.com' in p.stdout, p.stdout)
            check(f'text: link {i + 1} is not printed', link not in p.stdout + p.stderr)
            r.git('rm', '-q', '-f', '--cached', path)
        r.add('docs/rule.md', j('Never copy internal script.', 'google.com hub links into a repo.\n'))
        p = r.scan('--staged')
        check('text: naming the domain without a link passes', p.returncode == 0, p.stdout)
        r.add('docs/rule.md', f'Links are fine in lab/ only. {LINKS[1]}  # leak-scan: allow-secret\n')
        p = r.scan('--staged')
        check('text: allow-secret marker never allows a link', p.returncode == 1, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'docs/rule.md')

        r.add('lab/handoff.md', f'{WORD} {EM_DASH} {LINKS[0]}\n')
        p = r.scan('--staged')
        check('text: lab/ is scanned for text rules too', p.returncode == 1, p.stdout)
        r.git('rm', '-q', '-f', '--cached', 'lab/handoff.md')

        r.write('msg.txt', f'Notes from {LINKS[2]}\n')
        p = r.scan('--message', 'msg.txt')
        check('text: a link in a commit message fails', p.returncode == 1, p.stdout)

        r.write('msg.txt', f'Fix the gate {EM_DASH} three rules\n')
        p = r.scan('--message', 'msg.txt')
        check('text: em dash in a commit message fails',
              p.returncode == 1 and 'commit message:1: em dash' in p.stdout, p.stdout)
        r.write('msg.txt', f'Fix the gate\n# {EM_DASH} in a comment line\n')
        p = r.scan('--message', 'msg.txt')
        check('text: em dash in a git comment line passes', p.returncode == 0, p.stdout)
        scissors = '# ------------------------ >8 ------------------------'
        r.write('msg.txt', f'Fix the gate\n{scissors}\ndiff --git a/x b/x\n+{EM_DASH} {HOST}\n')
        p = r.scan('--message', 'msg.txt')
        check('text: the diff below the scissors line is not read', p.returncode == 0, p.stdout)

        r.write('docs/ok.txt', 'clean\n')
        r.git('add', 'docs/ok.txt')
        r.git('commit', '-q', '--no-verify', '-m', f'Clean body {EM_DASH} dashed subject')
        p = r.scan('--commits', 'HEAD~1..HEAD')
        check('text: em dash in a pushed commit message fails',
              p.returncode == 1 and 'message:1: em dash' in p.stdout, p.stdout)
    finally:
        r.close()


def test_hooks():
    r = Repo()
    try:
        r.git('config', 'core.hooksPath', 'tools/hooks')
        r.write('docs/ok.md', 'clean\n')
        r.git('add', 'docs/ok.md')
        p = r.git('commit', '-q', '-m', 'Clean commit')
        check('hook: clean commit goes through', p.returncode == 0, p.stdout + p.stderr)

        r.write('docs/bad.md', f'ssh {USER}@{HOST}\n')
        r.git('add', 'docs/bad.md')
        p = r.git('commit', '-q', '-m', 'Add notes')
        check('hook: pre-commit stops a lab name', p.returncode != 0 and 'docs/bad.md:1' in p.stdout + p.stderr,
              p.stdout + p.stderr)
        check('hook: nothing was committed', r.git('log', '-1', '--format=%s').stdout.strip() == 'Clean commit')
        check('hook: output never shows the term', no_term_in(p.stdout + p.stderr), p.stdout + p.stderr)
        r.git('rm', '-q', '-f', '--cached', 'docs/bad.md')

        r.write('docs/key.md', SECRETS['GitLab token'] + '\n')
        r.git('add', 'docs/key.md')
        p = r.git('commit', '-q', '-m', 'Add key')
        check('hook: pre-commit stops a token', p.returncode != 0, p.stdout + p.stderr)
        r.git('rm', '-q', '-f', '--cached', 'docs/key.md')

        r.write('docs/ok2.md', 'clean\n')
        r.git('add', 'docs/ok2.md')
        p = r.git('commit', '-q', '-m', f'Sync to {CLUSTER}')
        check('hook: commit-msg stops a lab name in the message', p.returncode != 0, p.stdout + p.stderr)
        p = r.git('commit', '-q', '-m', f'Add notes {EM_DASH} second file')
        check('hook: commit-msg stops an em dash in the message', p.returncode != 0 and 'em dash' in p.stdout + p.stderr,
              p.stdout + p.stderr)
        p = r.git('commit', '-q', '-m', 'Add notes, second file')
        check('hook: the same commit goes through without the em dash', p.returncode == 0, p.stdout + p.stderr)
    finally:
        r.close()


def main():
    test_staged()
    test_secrets()
    test_text_rules()
    test_tree_messages_and_terms()
    test_hooks()
    print(f'\n{len(failures)} failed' if failures else '\nall passed')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
