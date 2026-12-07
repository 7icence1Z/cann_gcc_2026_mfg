# -*- coding: utf-8 -*-
"""build/copack/_merge/do_merge.py —— 用二进制方式跑 `git merge-file -p`（PowerShell `>` 会毁字节）。"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    mine = os.path.join(HERE, 'mine.cpp')
    base = os.path.join(HERE, 'base.cpp')
    theirs = os.path.join(HERE, 'theirs.cpp')
    p = subprocess.run(['git', 'merge-file', '-p', mine, base, theirs],
                       capture_output=True, cwd=os.path.abspath(os.path.join(HERE, '..', '..', '..')))
    out = p.stdout
    dst = os.path.join(HERE, 'merged.cpp')
    with open(dst, 'wb') as f:
        f.write(out)
    txt = out.decode('utf-8', 'replace')
    conf = sum(1 for l in txt.split('\n') if l.startswith(('<<<<<<<', '>>>>>>>')) or l == '=======')
    print('rc=%d bytes=%d lines=%d conflicts=%d crlf=%d bareCR=%d fffd=%d'
          % (p.returncode, len(out), txt.count('\n'), conf,
             out.count(b'\r\n'), out.count(b'\r') - out.count(b'\r\n'),
             txt.count('\ufffd')))
    print(p.stderr.decode('utf-8', 'replace')[:400])


if __name__ == '__main__':
    sys.exit(main())
