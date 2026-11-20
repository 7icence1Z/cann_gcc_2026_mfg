# -*- coding: utf-8 -*-
"""[v236] 对照：在锁内分别跑 v218 与 v236 的 hostsim --all，逐条比较 FAIL 行（证明 64/519 与基线同源）。"""
import os
import re
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
OUTDIR = os.path.join(ROOT, 'build', '_v236_io')
K218 = 'ops/radius/v218-wrapscan/op_kernel/radius.cpp'
K236 = 'ops/radius/v236-dgeneric/op_kernel/radius.cpp'


def acquire():
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, ('%d\n' % os.getpid()).encode())
            os.close(fd)
            return
        except FileExistsError:
            time.sleep(3)


def run(kernel, tag):
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, 'tools/radius_hostsim.py', '--all', '--kernel', kernel],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    txt = (p.stdout or '')
    path = os.path.join(OUTDIR, 'all_%s.txt' % tag)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(txt + '\n--- STDERR ---\n' + (p.stderr or ''))
    m = re.search(r'(\d+)\s*用例,\s*(\d+)\s*处不一致', txt)
    fails = [ln.strip() for ln in txt.splitlines() if ln.strip().startswith('FAIL[')]
    return p.returncode, (m.group(0) if m else '(无汇总行)'), fails, path


def main():
    acquire()
    try:
        r1 = run(K218, 'v218')
        r2 = run(K236, 'v236')
    finally:
        if os.path.exists(LOCK):
            os.unlink(LOCK)
    for tag, r in (('v218', r1), ('v236', r2)):
        print('[%s] rc=%d 汇总=%s FAIL 行=%d 存于 %s'
              % (tag, r[0], r[1], len(r[2]), os.path.basename(r[3])))
    s1, s2 = set(r1[2]), set(r2[2])
    print('FAIL 行集合：完全相同 = %s（v218 独有 %d，v236 独有 %d）'
          % (s1 == s2, len(s1 - s2), len(s2 - s1)))
    for x in sorted(s1 - s2)[:5]:
        print('  仅 v218: ' + x)
    for x in sorted(s2 - s1)[:5]:
        print('  仅 v236: ' + x)
    with open(os.path.join(OUTDIR, 'all_diff.txt'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('v218: %s / %d FAIL 行\nv236: %s / %d FAIL 行\n集合相同: %s\n'
                 % (r1[1], len(r1[2]), r2[1], len(r2[2]), s1 == s2))
        fh.write('\n'.join('仅 v218: ' + x for x in sorted(s1 - s2)) + '\n')
        fh.write('\n'.join('仅 v236: ' + x for x in sorted(s2 - s1)) + '\n')
    return 0 if s1 == s2 else 1


if __name__ == '__main__':
    sys.exit(main())
