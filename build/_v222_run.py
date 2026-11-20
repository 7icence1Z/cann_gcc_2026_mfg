# -*- coding: utf-8 -*-
"""跑一条命令并把 stdout+stderr 原样落到 build/_v222_<name>.log（LF-only）。

用法：python build/_v222_run.py <logname> -- <cmd> [args...]
把 PYTHONIOENCODING=utf-8 / RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal 一起给上，
与 tools/cell_diff.py env_ok() 一致（这些开关决定 hostsim 生成的 exe 走哪条语义）。
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    if len(sys.argv) < 4 or sys.argv[2] != '--':
        print('usage: python build/_v222_run.py <logname> -- <cmd> ...')
        return 2
    name = sys.argv[1]
    cmd = sys.argv[3:]
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env.setdefault('RADIUS_SEG', '1')
    env.setdefault('RADIUS_BXMODE', '1')
    env.setdefault('RADIUS_POLICY', 'suffixlocal')
    p = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    raw = p.stdout or b''
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        text = raw.decode('gbk', errors='replace')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    log = os.path.join(ROOT, 'build', '_v222_%s.log' % name)
    with io.open(log, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    sys.stdout.write(text)
    sys.stdout.flush()
    print('\n[log] %s   rc=%d   行数=%d'
          % (os.path.relpath(log, ROOT), p.returncode, text.count('\n')))
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
