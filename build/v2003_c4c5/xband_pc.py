# -*- coding: utf-8 -*-
"""`v2003-c4c5-xband` 的判题拓扑（blockDim=40）实测探针 —— 只在本机跑，**不是**常设门禁。

## 为什么必须另建（AGENTS.md §9 ⑳）

`build/_suite_vec.py` 一律 `bn=1` ⇒ `GetBlockNum()==1` ⇒ `nOwn = nc/blockDim = nc`（80 或 40），
而判题机是 `blockDim = min(AIV核数, m) = 40` ⇒ `nOwn = nc/40` = **c4 2、c5 1**。
本包的分桶／压实开销是按"每格"付的，格内查询数 `nq` 又直接决定摊销 ⇒ **`bn=1` 的 29 用例对本包几乎零覆盖**。
⇒ 本脚本把 `bn` 显式设成判题机值，并额外报三样 `_suite_vec.py` 看不到的东西：

1. **`A == B`（逐字节）**：A 列 = 标量链（无向量臂）＝语义真值，B 列 = 本包向量臂。
2. **`Bp == Bc`（逐字节）**：父包 `v1996-all8-d2gmask` 的向量列 vs 本包向量列。本包只允许"更快"，
   除 x 带这一条机制外**一个字节的输出都不许变** ⇒ 这条必须全绿。
3. **结构性工作量**（`shim2dt.h` 的计数器，`STAT ...` 行）：
   `vec` = 向量指令条数、`get`/`set` = UB 标量读写次数、`dc` = GM→UB 元素数。
   `[v1971]` 已证 `RadiusCellExactFast` 的价 ∝ 每查询的向量 op 轮数 ⇒ `vec` 是本包唯一可量化的代理。

   另外本包内核里有 `#ifdef V2003_XBAND_STAT` 的**探针专用**计数器（正式提交时宏未定义 ⇒ 整体消失，
   包内没有 printf）：`xb_cells`（走 x 带收尾的格数）、`xb_buckets`（真正压实成功的桶数）、
   `xb_fallback`（压实装不下／为空而回退全表的桶数）、`xb_q`（被带处理的查询数）、
   `xb_lanes`/`xb_base` ⇒ `ratio = xb_lanes/xb_base` = **每条查询平均要扫的候选长度比**。

## 用例

判题 c4/c5 是**稀疏**档（`h≈37` / `h≈30`，`k=64`）⇒ 命中数 ≪ K。`cloud(half=400)` 是 0.5 格点云：
c4-like `n=20480` 在 `[-200,200]^2` ⇒ 密度 0.128/单位² ⇒ `r=9.6` 时 `h ≈ pi*r^2*0.128 ≈ 37`；
c5-like `n=61440`、`r=5.0` ⇒ `h ≈ pi*25*0.384 ≈ 30`。
（⚠️ `build/v1032_pc.py` 的 `cells-c4like-dense64` 是 `h >> k` 的超稠密档，**不是**判题密度，见 AGENTS §4(d-2)。）

用法: python -X utf8 -B build/v2003_c4c5/xband_pc.py [bn]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2003-c4c5-xband'
PARENT = 'v1996-all8-d2gmask'
OUTD = os.path.join(HERE, '_run')
ARGS = sys.argv[1:]
BN = int([a for a in ARGS if not a.startswith('-')][0]) if [a for a in ARGS if not a.startswith('-')] else 40
ONLY = [a.split('=', 1)[1] for a in ARGS if a.startswith('--only=')]
NOPACK = False  # 诊断支已在交付版删除

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                     n      m      d  k    r     dtype  ign   same  half
CASES = [
    ('xb-c4like-k64',     20480, 20480,  2, 64,  9.6, 'f32', False, False, 400),
    ('xb-c5like-f16-k64', 61440,  5120,  3, 64,  5.0, 'f16', False, False, 400),
    ('xb-c4like-dense64', 20000,  6000,  2, 64,  6.0, 'f32', False, False, 4),
    ('xb-c4like-d2-k32',  20000,  6000,  2, 32,  6.0, 'f32', False, False, 400),
    ('xb-ign-d2-k16',     20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]
if ONLY:
    CASES = [c for c in CASES if c[0] in ONLY]


def dump_diff(tag, ra, rb, k):
    """逐行列出前 6 个不一致的 int64 槽（行号, 元素号, 两边的值）。"""
    n = min(len(ra), len(rb)) // 8
    va = [int.from_bytes(ra[t*8:t*8+8], 'little', signed=True) for t in range(n)]
    vb = [int.from_bytes(rb[t*8:t*8+8], 'little', signed=True) for t in range(n)]
    shown = 0
    for t in range(n):
        if va[t] != vb[t]:
            print('      %s 槽#%d 行=%d 列=%d  父=%d 本=%d' % (tag, t, t // k, t % k, va[t], vb[t]))
            shown += 1
            if shown >= 6:
                break
    print('      %s 共 %d 个 int64 槽不同（总 %d）' % (tag, sum(1 for t in range(n) if va[t] != vb[t]), n))

DUMP = r'''
// [v2003 探针] 只有 -DV2003_XBAND_STAT 的这一列才有这几个定义与退出打印。
unsigned long long g_xbCells=0, g_xbBuckets=0, g_xbFallback=0, g_xbQ=0, g_xbLanes=0, g_xbBase=0;
static void __attribute__((destructor)) v2003_xband_dump(void) {
    fprintf(stderr, "STAT xb_cells=%llu xb_buckets=%llu xb_fallback=%llu xb_q=%llu xb_lanes=%llu xb_base=%llu\n",
            g_xbCells, g_xbBuckets, g_xbFallback, g_xbQ, g_xbLanes, g_xbBase);
}
'''


def compose(pkg, vec, stat, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v2003_c4c5/xband_pc.py） %s %s bn=%d' % (pkg, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        '#define V2003_XBAND_STAT 1' if stat else '',
        core, drv,
        DUMP if stat else '',
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s_%s.exe' % (pkg, tag))
    return exe


def main():
    print('== v2003 x 带 · 判题拓扑 bn=%d · %s（父包 %s）· %d 用例 ==' % (BN, PKG, PARENT, len(CASES)))
    aC = compose(PKG, False, False, 'A_c')
    bC = compose(PKG, True, True, 'B_c')
    bP = compose(PARENT, True, False, 'B_p')
    print('')
    print('  %-20s %-6s %-6s %8s %8s %8s   %s' %
          ('case', 'A==B', 'Bp==Bc', 'vec_p', 'vec_c', 'vec%', 'xband(cells/buckets/fallback/q)  scan_ratio'))
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        oA = os.path.join(OUTD, '%s.%d.A.txt' % (name, BN))
        oC = os.path.join(OUTD, '%s.%d.C.txt' % (name, BN))
        oP = os.path.join(OUTD, '%s.%d.P.txt' % (name, BN))
        rA, eA = ab.run(aC, c, oA, BN)
        rC, eC = ab.run(bC, c, oC, BN)
        rP, eP = ab.run(bP, c, oP, BN)
        if rA is None or rC is None or rP is None:
            print('  %-20s 运行失败 A=%s C=%s P=%s' % (name, eA[:60], eC[:60], eP[:60]))
            bad += 1
            continue
        sC, sP = ab.parse_stat(eC), ab.parse_stat(eP)
        okAB = (rA == rC)
        okPC = (rP == rC)
        if not okAB or not okPC:
            bad += 1
        vp, vc = sP.get('vec', 0), sC.get('vec', 0)
        vd = ('%.1f%%' % (100.0 * (vc - vp) / vp)) if vp else 'n/a'
        base, lane = sC.get('xb_base', 0), sC.get('xb_lanes', 0)
        ratio = ('%.3f' % (float(lane) / base)) if base else 'n/a'
        xb = '%d/%d/%d/%d' % (sC.get('xb_cells', 0), sC.get('xb_buckets', 0),
                              sC.get('xb_fallback', 0), sC.get('xb_q', 0))
        print('  %-20s %-6s %-6s %8d %8d %8s   %-28s %s' %
              (name, okAB, okPC, vp, vc, vd, xb, ratio))
        if not okAB:
            off = next((t for t in range(min(len(rA), len(rC))) if rA[t] != rC[t]), min(len(rA), len(rC)))
            print('      !! A!=B 首个差异 @ %d' % off)
        if not okPC:
            off = next((t for t in range(min(len(rP), len(rC))) if rP[t] != rC[t]), min(len(rP), len(rC)))
            print('      !! Bp!=Bc 首个差异 @ %d' % off)
            dump_diff('o0', rP, rC, k)
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)   [vec 只是结构代理，不是 µs]'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
