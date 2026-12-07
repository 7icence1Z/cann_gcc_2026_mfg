# -*- coding: utf-8 -*-
"""v2374-c3half 插桩证人：把每个用例的 `[H16]` 行（half 臂真的执行了多少 lane-op）打出来。

为什么另建脚本：常设门禁 `build/v2202_suite/run_suite.py` 只在**失败**时回显 stderr（AGENTS §9 ⑳
「七门全绿不等于机制跑过」），而 half 臂的计数器走 stderr、进程退出时打一行。本脚本直接复用它的
`build_exe()` 与 `ab2dt.run()`，把每次运行返回的 `err` 文本里的 `[H16]` 行截出来。
只读冻结区、只往 build/c3half_h16probe/ 写输出文件。
"""
import os
import re
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS      # noqa: E402
import ab2dt as ab          # noqa: E402

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2374-c3half'
H16 = re.compile(r'\[H16\] add=(\d+) mul=(\d+) cmp=(\d+) lane=(\d+)')

OUTD = os.path.join(ROOT, 'build', 'c3half_h16probe')
if not os.path.isdir(OUTD):
    os.makedirs(OUTD)

exe, sec = RS.build_exe(PKG)
print('exe=%s (%.2f s)' % (os.path.basename(exe), sec))

for spec in RS.CASES:
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
    case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=(name == 'nohit-d2k8-f32'), same=same,
                      bx=bx, by=by, half=hf)
    c = case[1]
    for bn in (1, 40):
        out = os.path.join(OUTD, '%s_%s_b%d.txt' % (PKG, name, bn))
        raw, err = ab.run(exe, c, out, bn)
        g = H16.search(err or '')
        if g:
            add, mul, cmp_, lane = (int(x) for x in g.groups())
            print('%-26s d%d k%-2d %-3s b%-2d  add=%-7d mul=%-7d cmp=%-5d lane=%-6d  chain=%s'
                  % (name, d, k, dt, bn, add, mul, cmp_, lane,
                     'HALF' if cmp_ > 0 else 'fp32'))
        else:
            print('%-26s d%d k%-2d %-3s b%-2d  [H16] none  (raw=%s)'
                  % (name, d, k, dt, bn, 'None' if raw is None else 'ok'))
