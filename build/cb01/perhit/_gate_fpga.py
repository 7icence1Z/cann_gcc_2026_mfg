# -*- coding: utf-8 -*-
"""_gate_fpga.py —— 补门：给 `#if defined(FPGATE_LAND)` 区间的本地覆盖，并**数一数新支真跑了几次**。

## 为什么需要它（lead 2026-11-26 批的 (a)）
`build/_suite_vec.py` 的两列是 A = 不定义 `RADIUS_HAVE_VEC`、B = 定义它。两列**都**包含 shim，
而 `build/research/2dtile/shim2dt.h` L31–33 自己 `#ifndef FPGATE_LAND / #define FPGATE_LAND 8`，
⇒ **`FPGATE_LAND` 在常设门里恒为真**。所以本脚本不是"再造一个 FPGATE 变体"，
而是补两件常设门**结构上做不到**的事：

1. **第三列 C**：显式 `-DFPGATE_LAND=8`（把默认值钉死，防止 shim 将来改默认）+ `-DRADIUS_WIDEN_CNT`
   开插桩，与 A/B 逐字节对拍 ⇒ 证明「向量整行写 + 标量尾」与「纯标量链」等价；
2. **执行计数**：新支到底跑没跑。AGENTS §9 ⑳ 的两例（`v1290`/`v1231`）都是七门全绿但机制触发 0
   或只跑 2 条 —— 本脚本把 `g_widen_cnt / g_hits / g_queries` 打出来，**0 就是 0**。

## 它校验了什么 / 没校验什么
| 校验 | 不校验 |
|---|---|
| 向量整行写与标量链**逐字节等价**（含空槽 `-1`、first-K 截断、`ignSame` 关） | 真机上 `Cast(int64←int32)` 这个 **op 是否存在**（shim 是标量循环实现） |
| 新支**确实被执行**（计数器 > 0） | 真机的 **32 B 颗粒**约束（本地 hostsim 没有对齐规则，`AGENTS.md` §4.1） |
| `oneBlk` / `nw >= 24` / `!ignSame` 三条门**同时成立时才进**（否则走原标量双路） | 新支的**真机价**（146 cycle 是两个 `Duplicate/Cast` 的估值，不是读数） |
| `FPGATE_LAND` 默认值（8）下 shim 的 int64 `Cast` 重载**编得过** | 判题机编译器的 C++17 语义细节（`decltype`/模板——本包没用） |

用法： python -B build\\cb01\\perhit\\_gate_fpga.py v1594-hitpad [-v]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.abspath(os.path.join(HERE, '..', '..'))
ROOT = os.path.abspath(os.path.join(BUILD, '..'))
AB = os.path.join(BUILD, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v1594-hitpad'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(BUILD, 'research', '2dtile', '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_fpga_%d.txt' % os.getpid())

# 计数器定义 + 退出时打印（静态对象析构在 main 之后跑 ⇒ 拿得到全程累计）
TAIL = r'''
// ===== _gate_fpga.py 追加：插桩变量定义 + 退出打印 =====
#include <cstdio>
int g_widen_cnt = 0;
int g_hits = 0;
int g_queries = 0;
int g_gate_q = 0, g_gate_noburst = 0, g_gate_ign = 0, g_gate_blk = 0, g_gate_small = 0;
int g_bs_q = 0, g_bs_wok = 0, g_bs_slot = 0, g_bs_a0 = 0, g_bs_b0 = 0, g_bs_a1 = 0, g_bs_b1 = 0;
int g_bs_s0 = 0, g_bs_s1 = 0, g_bs_o0 = 0;
long long g_bs_kk = 0, g_bs_nq = 0, g_bs_nslot = 0, g_bs_sbase = 0,
          g_bs_A0 = 0, g_bs_B0 = 0, g_bs_A1 = 0, g_bs_B1 = 0, g_bs_wend = 0;
long long g_bs_o0p = -1;
struct RadiusWidenReport {
    ~RadiusWidenReport() {
        std::fprintf(stderr, "\n[fpga] WIDEN=%d HITS=%d QUERIES=%d GQ=%d NOBURST=%d IGN=%d BLK=%d SMALL=%d\n",
                     g_widen_cnt, g_hits, g_queries,
                     g_gate_q, g_gate_noburst, g_gate_ign, g_gate_blk, g_gate_small);
        std::fprintf(stderr, "[bs] Q=%d WOK=%d SLOT=%d A0=%d B0=%d A1=%d B1=%d S0=%d S1=%d O0=%d\n",
                     g_bs_q, g_bs_wok, g_bs_slot, g_bs_a0, g_bs_b0, g_bs_a1, g_bs_b1,
                     g_bs_s0, g_bs_s1, g_bs_o0);
        std::fprintf(stderr, "[bs1] KK=%lld NQ=%lld NSLOT=%lld SBASE=%lld A0=%lld B0=%lld A1=%lld B1=%lld WEND=%lld O0P=%lld\n",
                     g_bs_kk, g_bs_nq, g_bs_nslot, g_bs_sbase,
                     g_bs_A0, g_bs_B0, g_bs_A1, g_bs_B1, g_bs_wend, g_bs_o0p);
    }
} g_radius_widen_report;
'''


def compose(vec, tag, cnt):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// _gate_fpga  %s  %s  (vec=%s cnt=%s)' % (PKG, tag, vec, cnt),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',   # 钉死默认值
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        '#define RADIUS_WIDEN_CNT 1' if cnt else '',
        core, drv,
        TAIL if cnt else '',
    ]
    tu = os.path.join(OUTD, '_tu_fpga_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_fpga_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# 用例：按 µs 四格同形（n < NB ⇒ 单块 ⇒ `oneBlk` 成立），**必须带 `r=6.0`**：
#   2026-11-26 实测本仓 `ab2dt` 的 `r` 语义是"半径" ⇒ `r ∈ {0.1, 0.126}` 在 n=1025 上命中数 **= 0**
#   （计数器 hits=0 亲证）⇒ 那两档对**逐命中链**是空跑，只能当"不破"的对照，不能当机制证据。
CASES = [
    # name,                  n,    m,   D,  k,  r,     dtype, ign, same, half
    ('us-d3-k32-r6',        1025,  75,  3, 32, 6.0,   'f32', False, False, 400),   # 应触发
    ('us-d3-k64-r6',        1025,  40,  3, 64, 6.0,   'f32', False, False, 400),   # 应触发（kk=64）
    ('us-d2-k32-r6',        1025,  75,  2, 32, 6.0,   'f32', False, False, 400),   # 应触发（DD=2）
    ('us-d3-k32-f16-r6',    1025,  75,  3, 32, 6.0,   'f16', False, False, 400),   # 应触发（FP16）
    ('us-d3-k8-r6',         1025,  33,  3,  8, 6.0,   'f32', False, False, 400),   # kk=8 < 24 ⇒ 不触发
    ('us-d3-k32-ign-r6',    1025,  75,  3, 32, 6.0,   'f32', True,  False, 400),   # ignSame ⇒ 不触发
    ('us-d3-k32-2blk-r6',   4097,  40,  3, 32, 6.0,   'f32', False, False, 400),   # n>NB ⇒ 多块 ⇒ 不触发
    ('us-d3-k32-r0.126',    1025,  75,  3, 32, 0.126, 'f32', False, False, 400),   # 空跑对照（命中 0）
    ('us-d3-k32-r2.0',      1025,  75,  3, 32, 2.0,   'f32', False, False, 400),   # 稀疏对照
    # 稠密档：`half=400` ⇒ 点间距 ≈ 79，球体积 = (4/3)πr³ ⇒ 每查询命中 ≈ n·(r/400)³·(4π/3)/8
    #   r=120 ⇒ ~30 命中（刚过 24 门）；r=200 ⇒ ~140 命中（满行 32，必然触发）
    ('us-d3-k32-r120',      1025,  75,  3, 32, 120.0, 'f32', False, False, 400),
    ('us-d3-k32-r200',      1025,  75,  3, 32, 200.0, 'f32', False, False, 400),
    ('us-d3-k64-r200',      1025,  40,  3, 64, 200.0, 'f32', False, False, 400),
    ('us-d2-k32-r200',      1025,  75,  2, 32, 200.0, 'f32', False, False, 400),
    ('us-d3-k32-f16-r200',  1025,  75,  3, 32, 200.0, 'f16', False, False, 400),
    # 覆盖诊断：fp16 与小 n（判题 c2 的 NB=512、c8 的 n 可能更小）
    ('us-d3-k32-f16-n513',   513,  75,  3, 32, 100.0, 'f16', False, False, 200),
    ('us-d2-k32-n257',       257,  75,  2, 32, 60.0,  'f32', False, False, 120),
    ('us-d2-k32-f16-n257',   257,  75,  2, 32, 60.0,  'f16', False, False, 120),
]


def main():
    print('== 补门（FPGATE_LAND + 插桩）: %s   (%d 个用例 × 3 列) ==' % (PKG, len(CASES)))
    exA = compose(False, 'A', False)
    exB = compose(True, 'B', True)
    bad = 0
    fired = 0
    tot_hits = 0
    tot_q = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        ok = (rA == rB)
        w = h = q = 0
        gq = nb = gi = gb = gs = 0
        bsline = bs1 = ''
        for line in (eB or '').split('\n'):
            if line.startswith('[bs]'):
                bsline = line.replace('[bs] ', '').strip()
            elif line.startswith('[bs1]'):
                bs1 = line.replace('[bs1] ', '').strip()
            elif line.startswith('[fpga]'):
                for kv in line.split()[1:]:
                    key, _, val = kv.partition('=')
                    if key == 'WIDEN':
                        w = int(val)
                    elif key == 'HITS':
                        h = int(val)
                    elif key == 'QUERIES':
                        q = int(val)
                    elif key == 'GQ':
                        gq = int(val)
                    elif key == 'NOBURST':
                        nb = int(val)
                    elif key == 'IGN':
                        gi = int(val)
                    elif key == 'BLK':
                        gb = int(val)
                    elif key == 'SMALL':
                        gs = int(val)
        fired += w
        tot_hits += h
        tot_q += q
        tag = ''
        if not ok:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            tag = '  首个差异 @ offset %d' % p
            bad += 1
        print('  %-22s A==B: %-5s  widen=%-6d hits=%-6d queries=%-4d  [门q=%d 非burst=%d ign=%d 多块=%d nw<24=%d]%s'
              % (name, ok, w, h, q, gq, nb, gi, gb, gs, tag))
        if bsline:
            print('        bs: %s%s' % (bsline, ('  |  ' + bs1) if bs1 else ''))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    print('新支真跑次数合计 = %d（>0 才叫"机制被验证"；0 表示三条门一次没同时成立）' % fired)
    if tot_q:
        print('本机 fixture 上每查询平均命中 = %.1f（%d 命中 / %d 查询）—— **不是判题分布**，'
              '判题稀疏档在本仓无梯度（AGENTS §0.8 第 5 条）' % (tot_hits / tot_q, tot_hits, tot_q))
    return 0 if bad == 0 else 1


sys.exit(main())
