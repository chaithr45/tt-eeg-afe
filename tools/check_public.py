"""Pre-push check for this public repository: no forbidden strings in what is pushed.

  python3 tools/check_public.py            check the working tree (tracked files) and the commits on this
                                           branch that are not on any remote branch yet
  python3 tools/check_public.py --install  install it as .git/hooks/pre-push (run once per clone)

As a pre-push hook it reads git's "<local ref> <local sha> <remote ref> <remote sha>" lines and checks,
for every ref being pushed: every file in the pushed commit (text and binary), and the message of every
commit that the remote does not have yet. It exits with status 1 and lists the matches if anything is
found, which stops the push.

The forbidden strings (case-insensitive) are kept base64-encoded below so that this file does not match
itself. A known match that is allowed for now is listed in .public-check-exempt as "<path> <sha1 of the
line>"; it is reported but does not fail the check."""
import base64, hashlib, os, subprocess, sys

PATTERNS = [base64.b64decode(p).decode() for p in ('Y2xhdWRl', 'YW50aHJvcGlj', 'YWkgYXNzaXN0YW50', 'Y28tYXV0aG9yZWQtYnk=')]
SELF = 'tools/check_public.py'
ZERO = '0' * 40

def git(*args, text=True):
    return subprocess.run(['git', *args], capture_output=True, text=text, check=True).stdout

def exemptions(root):
    p = os.path.join(root, '.public-check-exempt')
    out = set()
    if os.path.exists(p):
        for line in open(p):
            w = line.split()
            if len(w) == 2 and not line.startswith('#'):
                out.add((w[0], w[1]))
    return out

def scan_blob(path, data, exempt, hits, notes):
    low = data.lower()
    if not any(p.encode() in low for p in PATTERNS):
        return
    for n, line in enumerate(data.split(b'\n'), 1):
        l = line.lower()
        if any(p.encode() in l for p in PATTERNS):
            key = (path, hashlib.sha1(line.strip()).hexdigest())
            (notes if key in exempt else hits).append(f'{path}:{n}: {line.strip()[:100].decode(errors="replace")}')

def scan_commit_files(sha, exempt, hits, notes):
    for path in git('ls-tree', '-r', '--name-only', sha).splitlines():
        if path == SELF:
            continue
        data = git('show', f'{sha}:{path}', text=False)
        scan_blob(path, data, exempt, hits, notes)

def scan_worktree(exempt, hits, notes):
    for path in git('ls-files').splitlines():
        if path == SELF or not os.path.isfile(path):
            continue
        scan_blob(path, open(path, 'rb').read(), exempt, hits, notes)

def scan_messages(revs, hits):
    for sha in revs:
        msg = git('log', '-1', '--format=%B', sha)
        for line in msg.splitlines():
            if any(p in line.lower() for p in PATTERNS):
                hits.append(f'commit {sha[:8]} message: {line[:100]}')

def new_commits(local_sha, remote_sha):
    if remote_sha != ZERO:
        return git('rev-list', f'{remote_sha}..{local_sha}').split()
    return git('rev-list', local_sha, '--not', '--remotes').split()

def install(root):
    hook = os.path.join(root, '.git', 'hooks', 'pre-push')
    open(hook, 'w').write('#!/bin/sh\nexec python3 "$(git rev-parse --show-toplevel)/tools/check_public.py" --hook\n')
    os.chmod(hook, 0o755)
    print('installed', hook)

def main():
    root = git('rev-parse', '--show-toplevel').strip()
    os.chdir(root)
    if '--install' in sys.argv:
        install(root); return 0
    exempt = exemptions(root)
    hits, notes = [], []
    if '--hook' in sys.argv:
        for line in sys.stdin:
            w = line.split()
            if len(w) != 4 or w[1] == ZERO:      # deleting a remote ref pushes no content
                continue
            local_sha, remote_sha = w[1], w[3]
            scan_commit_files(local_sha, exempt, hits, notes)
            scan_messages(new_commits(local_sha, remote_sha), hits)
    else:
        scan_worktree(exempt, hits, notes)
        scan_messages(new_commits('HEAD', ZERO), hits)
    for n in notes:
        print('allowed (.public-check-exempt):', n)
    if hits:
        print('\npush blocked: forbidden strings found')
        for h in hits:
            print('  ' + h)
        return 1
    print('public check passed')
    return 0

if __name__ == '__main__':
    sys.exit(main())
