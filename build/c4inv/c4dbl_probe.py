# -*- coding: utf-8 -*-
"""c4dbl 机制活性探针（v2523-c4dbl）：只改内存里的 TU 文本，`ops/radius/**` 一个字节不动。

为什么必须有它（AGENTS.md ⑳ 与 §4(d)）：
  `build/v2202_suite/run_suite.py` 的 34 用例只能证明「语义没坏」——本包的新路径
  （第 c 格的迭代里预取第 c+1 格的池面）**即使一次都不跑**，34/34 也照样全绿。
  所以必须报**插桩执行计数**：每核「进闸格数 / 预取发射次数 / 预取消费次数」。
  判据：`hit == fire`（尾格不预取，故 fire <= cell），且 `hit > 0`；
  `cell - hit` 的部分必须全部能用「尾格 / pal > halfP / qn<=0」解释。

复用 `build/real_shape_bn40.py` 的编译器 / shim / golden / 40 核伪并发，
只在它的插桩表后面**追加**三个与双缓冲相关的锚点（不动它原有的批宽计数）。

用法：python -B build/c4inv/c4dbl_probe.py v2523-c4dbl
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2523-c4dbl'
sys.argv = [sys.argv[0], PKG]
import real_shape_bn40 as RB  # noqa: E402  （导入时它按 sys.argv[1] 取包名）

RS = RB.RS
RB.DECL2 = RB.DECL2 + (
    'static long long g_dbl_cell = 0;   // 进池面闸（real>0 && al64<=pcap）的格数\n'
    'static long long g_dbl_fire = 0;   // 预取发射次数（pfC = nc 命中）\n'
    'static long long g_dbl_hit  = 0;   // 预取被消费次数（4 条半幅搬运命中）\n'
)
RB.DUMP2 = RB.DUMP2 + (
    '\nnamespace { struct C4DblDump { ~C4DblDump() {\n'
    '    fprintf(stderr, "DBL cell=%lld fire=%lld hit=%lld\\n",\n'
    '        g_dbl_cell, g_dbl_fire, g_dbl_hit);\n'
    '} } g_c4dbl_dump; }\n'
)
RB.INJ2 = RB.INJ2 + [
    ('const int32_t al64 = (used + 63) & ~63;',
     '__atomic_fetch_add(&g_dbl_cell, 1, __ATOMIC_RELAXED);\n'
     '        const int32_t al64 = (used + 63) & ~63;'),
    ('pfC = nc;',
     '__atomic_fetch_add(&g_dbl_fire, 1, __ATOMIC_RELAXED); pfC = nc;'),
    ('Adds(u.ppx, u.ppx[halfP], 0.0f, al);',
     '__atomic_fetch_add(&g_dbl_hit, 1, __ATOMIC_RELAXED);\n'
     '                Adds(u.ppx, u.ppx[halfP], 0.0f, al);'),
]

_orig_run = RB.ab.run


def _run(exe, c, out, bn):
    raw, err = _orig_run(exe, c, out, bn)
    for ln in (err or '').split('\n'):
        if ln.startswith('DBL ') or ln.startswith('QB '):
            print('     [probe] ' + ln)
    return raw, err


RB.ab.run = _run

if __name__ == '__main__':
    print('[c4dbl_probe] pkg=%s  追加锚点: g_dbl_cell/fire/hit' % PKG)
    RB.main()
