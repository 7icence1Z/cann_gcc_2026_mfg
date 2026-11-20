# -*- coding: utf-8 -*-
"""[v330] 统一跑外部命令：UTF-8 捕获 + 落盘（绕过 Windows 控制台 GBK）。

用法: python -B build/research/launch/_run.py <logfile> -- <cmd...>
"""
import os
import subprocess
import sys


def main():
    log = sys.argv[1]
    cmd = sys.argv[sys.argv.index('--') + 1:]
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=env)
    out = (p.stdout or '') + (p.stderr or '')
    with open(log, 'w', encoding='utf-8', newline='\n') as f:
        f.write('$ ' + ' '.join(cmd) + '\n')
        f.write(out)
        f.write('\n[exit code: %d]\n' % p.returncode)
    tail = out.strip().splitlines()[-40:]
    enc = sys.stdout.encoding or 'utf-8'
    sys.stdout.write(('\n'.join(tail) + '\n').encode(enc, 'replace').decode(enc))
    sys.stdout.write('[exit code: %d]  (full log: %s)\n' % (p.returncode, log))
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
