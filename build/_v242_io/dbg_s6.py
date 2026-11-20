# -*- coding: utf-8 -*-
"""S6 分歧定位：把 v242 的 48 个错元素逐用例摊开，并测一个"去掉第三处修复"的 scratch kernel。

用法：python build/_v242_io/dbg_s6.py
产物：build/_v242_io/S6_DEBUG.md
不写 ops/、不写 tools/、不改 v242 包本身（scratch kernel 落在本目录）。
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', '_v242_io')
sys.path.insert(0, os.path.join(ROOT, 'build'))
from _v230_lock import gate_lock  # noqa: E402

K242 = os.path.join(ROOT, 'ops', 'radius', 'v242-robust', 'op_kernel', 'radius.cpp')


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main():
    t = rd(K242)
    # ---- 1) 造 scratch：把两处 [v235] 兜底换回 v218 的 xe = 0
    old = t
    n1 = t.count('xe = a.n;')
    t2 = t.replace('''                // [v235] b >= bx（只可能来自 by > bx 的违约输入）：不再整批清空，
                //   退回全量环绕（起点 0）。此处**不读 a.px[b]**（b 已越界）。
                xb = 0;
                xe = a.n;''', '''                xb = 0;
                xe = 0;''')
    n2 = old.count('''                // [v235] b >= bx（只可能来自 by > bx 的违约输入）：不再整批清空，
                //   退回全量环绕（起点 0）。此处**不读 a.px[b]**（b 已越界）。
                xb = 0;
                xe = a.n;''')
    assert n2 == 2, '兜底块命中 %d 次（应为 2）' % n2
    scratch = os.path.join(HERE, 'scratch_nofix3_radius.cpp')
    wr(scratch, t2)

    lines = []

    def out(s=''):
        print(s)
        lines.append(s)

    out('# S6 分歧定位（build/_v242_io/dbg_s6.py）')
    out('')
    out('- v242 kernel：`ops/radius/v242-robust/op_kernel/radius.cpp`')
    out('- scratch：`build/_v242_io/scratch_nofix3_radius.cpp`（只把两处 [v235] 兜底换回 v218 的 `xe = 0`，其余逐字节不动）')
    out('')
    out('v242 里 `xe = a.n;` 命中 %d 处（两处 v235 兜底 + 其它原有代码），scratch 替换命中 2 处。' % n1)
    out('')

    with gate_lock():
        outs = {}
        for tag, k in (('v242', K242), ('scratch_nofix3', scratch)):
            p = subprocess.run([sys.executable, 'tools/cell_diff.py', '--kernel', k, '--verbose'],
                               cwd=ROOT, capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
            outs[tag] = p.stdout
            o = p.stdout.splitlines()
            out('## %s（cell_diff rc=%d）' % (tag, p.returncode))
            out('')
            out('```')
            out('\n'.join([l for l in o if l.startswith('  case')]))
            out('')
            idx = [i for i, l in enumerate(o) if l.startswith('语义格比对')][0]
            out('\n'.join(o[idx:idx + 5]))
            out('')
            out('\n'.join([l for l in o if '实现语义' in l or '没有任何一格' in l or '判定:' in l]))
            out('```')
            out('')

    # ---- 2) 用 hostsim 的两个 kernel 在 cell_diff 的 case04 上逐步对拍
    out('## 结论要点')
    out('')
    a = outs['v242'].splitlines()
    b = outs['scratch_nofix3'].splitlines()
    c242 = [l for l in a if l.startswith('  case04')]
    cscr = [l for l in b if l.startswith('  case04')]
    out('- v242 在 case04（bx=2 by=3，全矩阵唯一的 `by > bx` 用例）：`%s`' % (c242[0].strip() if c242 else '?'))
    out('- scratch（去掉第三处修复）在 case04：`%s`' % (cscr[0].strip() if cscr else '?'))
    out('')

    wr(os.path.join(HERE, 'S6_DEBUG.md'), '\n'.join(lines) + '\n')
    print('report = %s' % os.path.join(HERE, 'S6_DEBUG.md'))


if __name__ == '__main__':
    main()
