# -*- coding: utf-8 -*-
"""Run a command, capture stdout/stderr as UTF-8 files, print rc + tails.

usage: python build/prepv202j/_run.py <out_prefix> <cmd> [args...]
Child runs with PYTHONIOENCODING=utf-8 / PYTHONUTF8=1 so captured text is UTF-8.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def main():
    prefix = Path(sys.argv[1])
    if not prefix.is_absolute():
        prefix = ROOT / prefix
    cmd = sys.argv[2:]
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, env=env)
    out = (p.stdout or b'').decode('utf-8', 'replace')
    err = (p.stderr or b'').decode('utf-8', 'replace')
    prefix.with_suffix('.out.txt').write_text(out, encoding='utf-8', newline='\n')
    prefix.with_suffix('.err.txt').write_text(err, encoding='utf-8', newline='\n')
    print('rc=%d' % p.returncode)
    print('--- stdout tail ---')
    print('\n'.join(out.splitlines()[-30:]))
    if err.strip():
        print('--- stderr tail ---')
        print('\n'.join(err.splitlines()[-40:]))


if __name__ == '__main__':
    main()
