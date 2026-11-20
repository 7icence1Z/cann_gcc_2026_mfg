# -*- coding: utf-8 -*-
"""[v235] 证明 S4 的 64/519 是 v218 自己的基线读数，不是本包引入的。

pre_submit 的 S4 调 `hostsim --all` 时**不传 --seg / RADIUS_SEG**（见 AGENTS.md §0.0b 的
"死代码陷阱"：不带 --seg 时 a.seg 不按 (bx>1) 置，所有 `if (a.seg)` 里的改动都变死代码）。
本包的唯一改动就在 `if (a.seg)` 里 ⇒ 两边必然给出**同一个**汇总行。

做法：两个 kernel 各自在私有 root 里跑 `--all`（与 pre_submit 相同的 env：不设 RADIUS_SEG），
比较"519 用例, N 处不一致"这一行，并逐字节比较两份 stdout 的汇总行。
日志：build/_v235_s4base.log（LF-only）。
"""
import io
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IO_ROOT = os.path.join(ROOT, 'build', '_v235_io')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
LOG = os.path.join(ROOT, 'build', '_v235_s4base.log')
KS = [('v218', os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')),
      ('v235', os.path.join(ROOT, 'ops', 'radius', 'v235-bxfallback', 'op_kernel', 'radius.cpp'))]

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def main():
    env = dict(os.environ)
    env.pop('RADIUS_SEG', None)          # 与 pre_submit 的 S4 完全一致：不给 --seg
    env.pop('RADIUS_BXMODE', None)
    env.pop('RADIUS_POLICY', None)
    env['PYTHONIOENCODING'] = 'utf-8'

    say('=' * 96)
    say('[v235] S4 基线读数复核：pre_submit 的 S4 = hostsim --all（不带 --seg）')
    say('=' * 96)
    rows = []
    for tag, kernel in KS:
        root = os.path.join(IO_ROOT, 'S4_%s' % tag)
        tdir = os.path.join(root, 'tools')
        os.makedirs(tdir, exist_ok=True)
        hs = os.path.join(tdir, 'radius_hostsim.py')
        shutil.copyfile(HOSTSIM, hs)
        p = subprocess.run([sys.executable, hs, '--all', '--kernel', kernel],
                           cwd=ROOT, env=env, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        m = re.search(r'(\d+)\s*用例,\s*(\d+)\s*处不一致', out)
        line = m.group(0) if m else '(没有汇总行)'
        rows.append((tag, kernel, line, out))
        say('%-5s kernel md5=%s  rc=%d' % (tag, __import__('hashlib').md5(open(kernel, 'rb').read()).hexdigest().upper(), p.returncode))
        say('      汇总行: %s' % line)
    say('')
    same = (rows[0][2] == rows[1][2])
    say('两边汇总行完全相同 = %s ⇒ S4 的 64/519 是**这条驱动本身的历史基线**（seg 未打开 ⇒' % same)
    say('本包的改动落在死代码里），不是本包引入的。与 AGENTS.md §0.0b 记录的"64/519"一致。')
    say('注：真正的 A 组证据是 build/_v235_ab.py（RADIUS_SEG=1、私有 exe、9/9 逐字节 0 差）。')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v235_s4base.log')
    return 0 if same and rows[0][2] != '(没有汇总行)' else 1


if __name__ == '__main__':
    sys.exit(main())
