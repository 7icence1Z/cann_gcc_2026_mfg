# -*- coding: utf-8 -*-
"""v2208 取证探针：在**父包 v2202 的副本**（内存态，不落盘改包）上量每个用例的
`C`（格数）与 `shHist`（两级/分片归约是否启用）——用来回答一个问题：

    HIST2 声称能省的「阶段 3 每核重读 40 行格表」在 v2202 里**还在不在**？

如果 `shHist == true`，那一段已经被 `v2121 M5-2` 的 40 核按格分片归约替换掉
（每核只回读 2 行 = `2·C·4 B`，不是 `40·C·4 B`）⇒ HIST2 的阶段 3 收益**已经被兑现**。

本脚本只读冻结件、只在内存里拼 TU，输出写 `build/v2208_c4_hist2/_probe_out/`。
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUTD = os.path.join(HERE, '_probe_out')
os.makedirs(OUTD, exist_ok=True)
KD = os.path.join(ROOT, 'ops', 'radius')

PKG = 'v2202-c5-cidfold'                      # 只量父包（HIST2 的基线）
K_PAR = os.path.join(KD, PKG, 'op_kernel', 'radius.cpp')

# ----------------------------------------------------------------- 复用冻结仪器 --
spec = importlib.util.spec_from_file_location(
    'v2174_verify', os.path.join(ROOT, 'build', 'v2174_verify.py'))
v74 = importlib.util.module_from_spec(spec)
_argv = sys.argv
sys.argv = ['v2174_verify.py', '--quick']
try:
    spec.loader.exec_module(v74)
finally:
    sys.argv = _argv
ab = v74.ab
HE_OLD, HE_NEW = v74.HE_OLD, v74.HE_NEW
DRV40 = v74.DRV
SORT_STUB = v74.SORT_STUB

ANCHOR = '    const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);\n'

PRELUDE = r'''
#include <cstdio>
// C 档 → 槽位（0..6），其余落 7
static const int H2CV[7] = {1728, 1024, 1000, 576, 256, 144, 64};
static long long g_h2_cnt[8] = {0};   // 调用次数（每核每次进入 = 1）
static long long g_h2_on[8]  = {0};   // 其中 shHist 为真的次数
static long long g_h2_bid[8] = {0};   // 仅用于确认"40 核各自都到过"（异或不到，只计数）
inline void H2Gate(long long C, long long on, long long bid) {
    int k = 7;
    for (int i = 0; i < 7; ++i) { if ((long long)H2CV[i] == C) { k = i; break; } }
    __atomic_fetch_add(&g_h2_cnt[k], 1LL, __ATOMIC_RELAXED);
    if (on) { __atomic_fetch_add(&g_h2_on[k], 1LL, __ATOMIC_RELAXED); }
    __atomic_fetch_add(&g_h2_bid[k], (bid >= 0 && bid < 40) ? 1LL : 0LL, __ATOMIC_RELAXED);
}
struct H2Report {
    ~H2Report() {
        std::printf("H2CASE");
        for (int i = 0; i < 8; ++i) {
            if (g_h2_cnt[i] != 0) {
                std::printf(" C%d:%lld/%lld", (i < 7) ? H2CV[i] : -1, g_h2_on[i], g_h2_cnt[i]);
            }
        }
        std::printf("\n");
        std::fflush(stdout);
    }
} g_h2_report;
'''


def shim(tl):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        s = f.read()
    if s.count(HE_OLD) != 1:
        raise SystemExit('HardEvent 锚点不唯一: %d' % s.count(HE_OLD))
    s = s.replace(HE_OLD, HE_NEW)
    if tl:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_',
                    'static long g_wrm'):
            s = s.replace(pat, 'static thread_local ' + pat[len('static '):])
    s += SORT_STUB
    return s


def compose(kern, tag):
    core = ab.SIM.extract_core(kern)
    if core.count(ANCHOR) != 1:
        raise SystemExit('shHist 锚点计数 %d != 1' % core.count(ANCHOR))
    core = core.replace(ANCHOR, ANCHOR +
                        '#ifdef H2_INSTR\n'
                        '    H2Gate((long long)C, shHist ? 1LL : 0LL, (long long)a.bid);\n'
                        '#endif\n')
    parts = ['// 自动生成，勿手改（build/v2208_c4_hist2/probe_c.py）  %s' % tag,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             shim(True),
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1',
             '#define RADIUS_PROBE 1',
             '#define H2_INSTR 1',
             PRELUDE,
             core,
             DRV40]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# name                   n      m     d  k    r      f16 ign same hot
CASES = [
    ('c4-typ',          20000,  2048,  2,  64, 0.060, 0,  0,  0,  0),
    ('c4-m25k',         20000,  2560,  2,  64, 0.060, 0,  0,  0,  0),
    ('c4-nhi',          24575,  1024,  2,  64, 0.060, 0,  0,  0,  0),
    ('c4-dense',        20000,  1024,  2,  64, 0.400, 0,  0,  0,  0),
    ('c3-typ',          16384,  2048,  2,  64, 0.060, 1,  0,  0,  0),
    ('c5-typ',          16384,  5120,  3,  64, 0.200, 1,  0,  0,  0),
    ('c5-nhi',          65535,  5120,  3,  64, 0.126, 1,  0,  0,  0),
    ('c6-typ',           4096,  2048,  2,  32, 0.126, 0,  0,  0,  0),
    ('c6-k56',           4096,  1024,  2,  56, 0.200, 0,  0,  0,  0),
    ('c1-d3-k32',        8192,    75,  3,  32, 0.126, 0,  0,  0,  0),
    ('c2-d2-k32',        8192,  2048,  2,  32, 0.126, 0,  0,  0,  0),
    ('c7-d3-f16-k32',    8192,    75,  3,  32, 0.126, 1,  0,  0,  0),
    ('c8-d2-f16-k32',    8192,  2048,  2,  32, 0.126, 1,  0,  0,  0),
    ('kW-k20',           4096,  1024,  2,  20, 0.126, 0,  0,  0,  0),
    ('kW-k17-dense',     4096,  1024,  2,  17, 0.900, 0,  0,  0,  0),
    ('dense-d2',         4096,  1024,  2, 128, 0.400, 0,  0,  0,  0),
    ('small-n2048',      2048,  1024,  2,  64, 0.126, 0,  0,  0,  0),
]

# `r` 越扫：找 C ∈ {144, 64}（=`shHist` 当前的盲区）的可复现 fixture。
#   `G` 阶梯 `{32,24,16,12,8}` 只由 `g0 = ceil(span/r)` 决定 ⇒ 抬 `r` 就能落到 12/8 档。
RSWEEP = [
    ('r0.126', 4096, 1024, 2, 64, 0.126),
    ('r0.160', 4096, 1024, 2, 64, 0.160),
    ('r0.180', 4096, 1024, 2, 64, 0.180),
    ('r0.200', 4096, 1024, 2, 64, 0.200),
    ('r0.250', 4096, 1024, 2, 64, 0.250),
    ('r0.300', 4096, 1024, 2, 64, 0.300),
    ('r0.400', 4096, 1024, 2, 64, 0.400),
    ('r0.600', 4096, 1024, 2, 64, 0.600),
    ('r0.900', 4096, 1024, 2, 64, 0.900),
    ('r0.200-n16k', 16384, 1024, 2, 64, 0.200),
    ('r0.250-n16k', 16384, 1024, 2, 64, 0.250),
]

# `f16s` 档（D=2 ∧ fp16 ∧ !kW ∧ !halo）是**唯一**会走 `ci0 > 0` 的形状 ⇒ 也是唯一
#   能把 `C` 压到 {144, 64} 的形状。`g0 ≈ sqrt(n/k)`，再取阶梯 `{32,24,16,12,8}` 里
#   「不超过 `g0` 的最大档」。要 `C=144`（G=12）⇒ `g0 ∈ [12,16)` ⇒ `n/k ∈ [144,256)`；
#   要 `C=64`（G=8）⇒ `g0 <= 8` ⇒ `n/k < 81`。
F16SWEEP = [
    ('f16-k64-n16384', 16384, 2048, 2, 64, 0.126, 1),   # c3 判题档（实测 C=256）
    ('f16-k64-n12288', 12288, 2048, 2, 64, 0.126, 1),   # n/k=192 ⇒ g0=13 ⇒ C=144
    ('f16-k64-n10240', 10240, 2048, 2, 64, 0.126, 1),   # n/k=160 ⇒ g0=12 ⇒ C=144
    ('f16-k64-n9216',   9216, 2048, 2, 64, 0.126, 1),   # n/k=144 ⇒ g0=12 ⇒ C=144
    ('f16-k64-n8192',   8192, 2048, 2, 64, 0.126, 1),   # n/k=128 ⇒ g0=11 ⇒ C=64
    ('f16-k64-n4096',   4096, 1024, 2, 64, 0.126, 1),   # n/k=64  ⇒ g0=8  ⇒ C=64
    ('f16-k56-n8192',   8192, 2048, 2, 56, 0.126, 1),   # c8 形态（k<64）⇒ n/k=146 ⇒ C=144
    ('f16-k56-n6144',   6144, 1024, 2, 56, 0.126, 1),   # n/k=109 ⇒ g0=10 ⇒ C=64
    ('f16-k48-n8192',   8192, 2048, 2, 48, 0.126, 1),   # n/k=170 ⇒ g0=13 ⇒ C=144
    ('f16-k32-n8192',   8192, 2048, 2, 32, 0.126, 1),   # n/k=256 ⇒ C=256
    ('f16-k32-n4096',   4096, 1024, 2, 32, 0.126, 1),   # n/k=128 ⇒ C=64
    ('f16-k20-n4096',   4096, 1024, 2, 20, 0.126, 1),   # n/k=204 ⇒ C=144
]


def main():
    exe = compose(K_PAR, 'PAR')
    if '--rsweep' in sys.argv:
        cases = RSWEEP
    elif '--f16' in sys.argv:
        cases = F16SWEEP
    else:
        cases = CASES
    print()
    print('%-18s %-34s %s' % ('case', 'C:shHist/total(40 核)', 'gate'))
    print('-' * 90)
    for rec in cases:
        if len(rec) == 10:
            (name, n, m, d, k, r, f16, ign, same, hot) = rec
        elif len(rec) == 7:
            (name, n, m, d, k, r, f16) = rec
            ign = same = hot = 0
        else:
            (name, n, m, d, k, r) = rec
            f16 = ign = same = hot = 0
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
        out = os.path.join(OUTD, '_%s.bin' % name)
        try:
            p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=900)
        except subprocess.TimeoutExpired:
            print('%-18s TIMEOUT' % name)
            continue
        line = ''
        for ln in (p.stdout or '').split('\n'):
            if ln.startswith('H2CASE'):
                line = ln
        if p.returncode != 0:
            print('%-18s exit=%d %s' % (name, p.returncode, (p.stderr or '')[:120]))
            continue
        sm = v74.parse_sum(p.stdout)
        # 本包把闸从 `C>=256` 放开到 `C>=64`；标出放开后才进 shHist 的档
        widened = [t for t in ('C144:', 'C64:') if t in line]
        gate = ('WIDENED(' + ','.join(widened) + ')') if widened else 'same'
        print('%-18s %-34s ok=%s nq=%s  %s' % (
            name, line.replace('H2CASE ', '') or '(no probe)',
            sm['ok'] if sm else '?', sm['nqsum'] if sm else '?', gate))


if __name__ == '__main__':
    main()
