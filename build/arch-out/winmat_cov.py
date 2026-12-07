# -*- coding: utf-8 -*-
"""winmat 覆盖探针（覆盖率证据，不是性能证据）。

为什么需要它：`build/_suite_vec.py` 的 29 个用例 m 最大只有 4097，而 v1020-winmat 的入口门是
`!seg && !f16 && D=2 && n>=16384 && m>=8192 && k>=32 && r>0` ⇒ **29 个用例一个都进不去**。
只跑那 29 个用例会得到"全绿但零覆盖"（上一轮 WA 的死法）。

本脚本复用冻结脚本的 A/B 两列机制（A = 不定义 RADIUS_HAVE_VEC 的标量参照链，
B = 向量臂），但用**自己的用例表**（`--cases in` 进臂 / `--cases out` 关臂 / `--cases all`），
并且 `--kernel <path>` 可以指向任意副本 ⇒ 可做**变异对照**（mutation control）：
把 winmat 分支改成会写坏输出，如果仍然 PASS ⇒ 说明这条分支在本地一次都没跑过。

用法：
  python -B build/arch-out/winmat_cov.py                       # 真包，进臂用例
  python -B build/arch-out/winmat_cov.py --cases out           # 真包，关臂用例（必须 PASS）
  python -B build/arch-out/winmat_cov.py --kernel <mut.cpp>    # 变异体（进臂用例应 FAIL）
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SUITE = os.path.join(ROOT, 'build', '_suite_vec.py')

PKG = 'v1020-winmat'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_cov')
WHICH = 'in'

argv = sys.argv[1:]
i = 0
while i < len(argv):
    a = argv[i]
    if a == '--kernel':
        KERNEL = os.path.abspath(argv[i + 1]); i += 2; continue
    if a == '--cases':
        WHICH = argv[i + 1]; i += 2; continue
    if a == '--out':
        OUTD = os.path.abspath(argv[i + 1]); i += 2; continue
    i += 1

assert os.path.isfile(KERNEL), KERNEL
os.makedirs(OUTD, exist_ok=True)

# ---- 复用冻结脚本的 compose/main（不动它一个字节：源码读进来、掐掉末尾 sys.exit、覆盖全局量）----
sys.argv = ['_cov', PKG]
src = io.open(SUITE, encoding='utf-8').read()
src = src.replace('sys.exit(main())', '')
ns = {'__name__': '_cov_mod', '__file__': SUITE}
exec(compile(src, SUITE, 'exec'), ns)

# 用例表：c4 是 `n∈[16384,24576) m∈(16384,24576] k>=64 fp32 D=2 单批`。
# 这里把 m 压到 8192~9000 让标量参照列还能在本地跑完，形状仍**全部落在入口门内**。
IN = [
    # name,                  n,     m,    D, k,   r,    dt,    ign,  same, half
    ('in-c4-m8192-k32',     16384, 8192, 2, 32,  6.0,  'f32', False, False, 400),
    ('in-c4-m9000-k64',     20000, 9000, 2, 64,  6.0,  'f32', False, False, 400),
    ('in-c4-sparse-k128',   20000, 9000, 2, 128, 0.5,  'f32', False, False, 400),
    ('in-c4-dense-r2',      16384, 8192, 2, 64,  2.0,  'f32', False, False, 400),
]
OUT = [
    ('out-n16383',          16383, 9000, 2, 64,  6.0,  'f32', False, False, 400),
    ('out-m8191',           20000, 8191, 2, 64,  6.0,  'f32', False, False, 400),
    ('out-f16',             20000, 9000, 2, 64,  6.0,  'f16', False, False, 400),
    ('out-d3',              20000, 9000, 3, 64,  6.0,  'f32', False, False, 400),
    ('out-ign',             20000, 9000, 2, 64,  6.0,  'f32', True,  False, 400),
    ('out-k16',             20000, 9000, 2, 16,  6.0,  'f32', False, False, 400),
]
CASES = {'in': IN, 'out': OUT, 'all': IN + OUT}[WHICH]

# 覆盖 compose() 用的三个全局量
ns['KERNEL'] = KERNEL
ns['OUTD'] = OUTD
ns['CASES'] = CASES
print('== winmat 覆盖探针  kernel=%s' % KERNEL)
print('== 用例：%s (%d)' % (WHICH, len(CASES)))
sys.exit(ns['main']())
