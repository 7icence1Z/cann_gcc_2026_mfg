# -*- coding: utf-8 -*-
"""v1975-all8-breakthrough 验收脚本（**本包专用，不是常设门禁**）。

为什么要另建：常设五道门（_suite_vec / _suite_cells / _suite_seg / v1032_pc / _prefire_check）
对**门口快路**（`radius()` 里 L3711 之后）与 **SMALL_US 小臂**（`RadiusSmallDirect` /
`RadiusSmallDirectSeg`）**零覆盖**：

  * `radius_hostsim.extract_core` 只切 `[CORE-BEGIN]..[CORE-END]` ⇒ A1（门口 64 B 窗口）从不编译；
  * 驱动 `drv.cpp` 只调 `RadiusRunRange<DD, FP16>(a)`（`SMALL_US=false`）⇒ `if constexpr (SMALL_US)`
    的两条小臂**连实例化都没有** ⇒ A2/A3 的改动不仅测不到，连"能不能编过"都没人验。

本脚本用三列解决（每列一份独立二进制）：

  A 列 = `RADIUS_HAVE_VEC` 未定义、原驱动  ⇒ 出厂标量链（对每个查询整行扫，写满 [0, e)）
  B 列 = `RADIUS_HAVE_VEC` 定义、原驱动    ⇒ ms 臂（cells + 本包新增模块 C 的 `RadiusUbDirect`）
  C 列 = `RADIUS_HAVE_VEC` 定义、**改驱动** ⇒ 驱动内**逐字复刻 `KernelRadius::Process()` 的
         64 B 相位吸附窗口**，然后直接调 `RadiusSmallDirect` / `RadiusSmallDirectSeg`
         （decline 才回落 `RadiusRunRange`）⇒ 小臂真的跑、且用的是 A1 那套窗口。

判据：每个用例的两列输出**逐字节相同**；C 列还要求打印出**命中计数**（`main_ok` / `seam_ok`），
某格 `main_ok=0` 就说明该格的"小臂覆盖"是零（那一格只证明了回落路径）。

另含 `check_a1_windows()`：A1 的 64 B 窗口公式在 Python 里**独立**重算一遍，逐核检查
① 每个窗口的绝对字节基址/末端都是 64 B 整数倍；② 全部窗口**无缝且不重不漏**地铺满 [0, e)。
这是 A1 唯一不依赖真机的证据（它与 `Process()` 的慢路必须**逐槽等价**）。

用法: python -X utf8 -B build/v1975_all8/test_v1975.py [包名]
"""
import importlib.util
import io
import os
import re
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1975-all8-breakthrough'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---------------------------------------------------------------- 用例矩阵
#   c1..c8 是**判题八格的 shape 类**（build/research/specialize/REPORT.md §2.1 的普查），
#   只取每一类的 1 条代表；总运行时间目标 < 15 s。
#   col='C' ⇒ 该格由小臂承接（n<=2048 ∧ k<=64）；col='B' ⇒ 该格由 ms 臂承接。
#   name              n      m      d   k   r    dt    ign   same  half  bx by bn  col  phases
CASES = [
    ('c1-d3-k64-f32',    1025,    64,  3, 64, 6.0, 'f32', False, False, 400, 1, 1, 20, 'C', (0,)),
    ('c2-bx4-d2-k10',     777,    40,  2, 10, 6.0, 'f32', False, False, 400, 4, 1, 20, 'C', (0, 3)),
    ('c7-f16-d3-k8',     1025,    75,  3,  8, 6.0, 'f16', False, False, 400, 1, 1, 20, 'C', (0,)),
    ('c8-f16-by4-k20',   1025,    61,  2, 20, 6.0, 'f16', False, False, 400, 1, 4, 20, 'C', (0, 5)),
    ('c6-sparse-d2-k10', 6000,   600,  2, 10, 6.0, 'f32', False, False, 400, 1, 1, 40, 'B', (0,)),
    ('c6-dense-d2-k10',  6000,   600,  2, 10, 1.0, 'f32', False, False,   4, 1, 1, 40, 'B', (0,)),
    ('c4-ign-d2-k32',   16384, 16384,  2, 32, 6.0, 'f32', True,  True,  400, 1, 1, 40, 'B', (0,)),
    ('c3-f16-d2-k64',    4097,    97,  2, 64, 6.0, 'f16', False, False, 400, 1, 1, 40, 'B', (0,)),
]

# ------------------------------------------------------- C 列驱动补丁（小臂直调）
#   把 `run_one` 里那一条 `RadiusRunRange<DD, FP16>(a);` 换成下面这段：
#   窗口公式 = `KernelRadius::Process()` L3539-3618 的**逐字复刻**（A1 用的就是它）。
SMALL_BLOCK = r'''        {
            // [v1975 test] 用 Process() 的逐字窗口公式驱动 SMALL_US 小臂
            const int64_t  e_    = E;
            const uint64_t oA_   = (uint64_t)(uintptr_t)a.o0;
            const int64_t  off_  = (int64_t)(oA_ & 63ULL);
            const int64_t  bnc_  = bn;      // 本地桩没有 GetBlockNum/GetBlockIdx
            const int64_t  bidc_ = bid;     // ⇒ 直接用驱动的 (bn, bid)，与 host 同口径
            int64_t q0_ = 0, q1_ = 0, w0a_ = 0, w0b_ = 0, w1a_ = 0, w1b_ = 0;
            bool sok0_ = false, sok1_ = false;
            int64_t tq1_ = 0, tb1_ = 0;
            if (off_ == 0 && (a.k & 7) == 0) {
                q0_ = a.m * bidc_ / bnc_;
                q1_ = a.m * (bidc_ + 1) / bnc_;
                w0a_ = 0; w0b_ = e_; w1a_ = 0; w1b_ = e_;
                sok0_ = (q0_ < q1_);
            } else {
                const int64_t ph0_ = ((64 - off_) & 63) >> 3;
                const int64_t ph1_ = (ph0_ - (e_ & 7)) & 7;
                const int64_t qs0_ = a.m * bidc_ / bnc_;
                const int64_t qs1_ = a.m * (bidc_ + 1) / bnc_;
                int64_t lo0_, hi0_, lo1_, hi1_;
                lo0_ = (bidc_ == 0) ? 0 : (qs0_ * a.k + ((ph0_ - qs0_ * a.k) & 7));
                if (lo0_ > e_) { lo0_ = e_; }
                hi0_ = qs1_ * a.k + ((ph0_ - qs1_ * a.k) & 7);
                if (hi0_ > e_) { hi0_ = e_; }
                if (bidc_ == bnc_ - 1) { hi0_ = e_; }
                lo1_ = (bidc_ == 0) ? ((ph1_ < e_) ? ph1_ : e_)
                                    : (qs0_ * a.k + ((ph1_ - qs0_ * a.k) & 7));
                if (lo1_ > e_) { lo1_ = e_; }
                hi1_ = qs1_ * a.k + ((ph1_ - qs1_ * a.k) & 7);
                if (hi1_ > e_) { hi1_ = e_; }
                if (bidc_ == bnc_ - 1) { hi1_ = e_; }
                if (lo0_ > hi0_) { lo0_ = hi0_; }
                if (lo1_ > hi1_) { lo1_ = hi1_; }
                int64_t qa0_ = 0x7FFFFFFFFFFFFFFFLL, qa1_ = 0;
                if (lo0_ < hi0_) { qa0_ = lo0_ / a.k; qa1_ = (hi0_ + a.k - 1) / a.k; }
                if (lo1_ < hi1_) {
                    const int64_t u0_ = lo1_ / a.k;
                    const int64_t u1_ = (hi1_ + a.k - 1) / a.k;
                    if (u0_ < qa0_) { qa0_ = u0_; }
                    if (u1_ > qa1_) { qa1_ = u1_; }
                }
                if (qa0_ < 0) { qa0_ = 0; }
                if (qa1_ > a.m) { qa1_ = a.m; }
                if (qa0_ < qa1_) {
                    q0_ = qa0_; q1_ = qa1_;
                    w0a_ = lo0_; w0b_ = hi0_; w1a_ = lo1_; w1b_ = hi1_;
                    sok0_ = true;
                }
                if (ph1_ > 0 && hi0_ == e_ && lo0_ < hi0_) {
                    tb1_ = (ph1_ < e_) ? ph1_ : e_;
                    tq1_ = (tb1_ + a.k - 1) / a.k;
                    if (tq1_ > a.m) { tq1_ = a.m; }
                    sok1_ = (tq1_ > 0);
                }
            }
            RadiusCoreArgs ac = a;
            if (sok0_) {
                ac.q0 = q0_; ac.q1 = q1_;
                bool h_ = false;
                if (a.bx > 1) {
                    h_ = RadiusSmallDirectSeg<DD, FP16>(ac, q0_, q1_, w0a_, w0b_, w1a_, w1b_);
                    if (h_) { ++g_sm[1]; }
                } else {
                    h_ = RadiusSmallDirect<DD, FP16>(ac, q0_, q1_, w0a_, w0b_, w1a_, w1b_);
                    if (h_) { ++g_sm[0]; }
                }
                if (!h_) { ++g_sm[2]; RadiusRunRange<DD, FP16, true>(ac, q0_, q1_, w0a_, w0b_, w1a_, w1b_); }
            }
            if (sok1_) {
                ac.q0 = 0; ac.q1 = tq1_;
                bool h2_ = false;
                if (a.bx > 1) {
                    h2_ = RadiusSmallDirectSeg<DD, FP16>(ac, 0, tq1_, 0, 0, 0, tb1_);
                    if (h2_) { ++g_sm[4]; }
                } else {
                    h2_ = RadiusSmallDirect<DD, FP16>(ac, 0, tq1_, 0, 0, 0, tb1_);
                    if (h2_) { ++g_sm[3]; }
                }
                if (!h2_) { ++g_sm[5]; RadiusRunRange<DD, FP16, true>(ac, 0, tq1_, 0, 0, 0, tb1_); }
            }
            if (!sok0_ && !sok1_) { RadiusRunRange<DD, FP16>(a); }
        }'''

OLD_CALL = '        RadiusRunRange<DD, FP16>(a);'
MARK_FAIL = 'static int g_fail = 0;'
MARK_OPEN = '    FILE *o = fopen(argv[2], "wb");'
SM_PRINT = ('    fprintf(stderr, "SMALL main_ok=%ld main_seg=%ld main_fb=%ld '
            'seam_ok=%ld seam_seg=%ld seam_fb=%ld\\n",\n'
            '            g_sm[0], g_sm[1], g_sm[2], g_sm[3], g_sm[4], g_sm[5]);\n')
#   GM 侧 `out` 的 64 B 相位：真机上 host 分配的 GM 是页对齐的（`outA & 63 == 0`，
#   v1972 的 `outOK` 正是靠这一点），而本地 `std::vector` 只保证 16 B ⇒ 必须显式摆相位，
#   否则 `k % 8 == 0` 的格全部会被小臂的 32 B 基址闸 decline（那是"本地不真实"，不是内核问题）。
ALIGN = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
     '    const char *sh_env = getenv("V1975_SHIFT");\n'
     '    const int64_t SH_ = (sh_env ? atoll(sh_env) : 0) & 7;\n'
     '    const uint64_t bph_ = (uint64_t)((uintptr_t)(big.data() + PAD) & 63ULL);\n'
     '    const int64_t ooff_ = (int64_t)((((uint64_t)(SH_ * 8) + 64ULL - bph_) & 63ULL) >> 3);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = big.data() + PAD + ooff_;'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + ooff_ + t)] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + ooff_ + t)]; }'),
]


def compose(col, tag):
    """col: 'A' 标量链 / 'B' ms 臂 / 'C' 小臂直调。"""
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if col == 'C':
        assert drv.count(OLD_CALL) == 1, drv.count(OLD_CALL)
        drv = drv.replace(OLD_CALL, SMALL_BLOCK)
        assert drv.count(MARK_FAIL) == 1
        drv = drv.replace(MARK_FAIL, MARK_FAIL + '\nstatic long g_sm[6];')
        assert drv.count(MARK_OPEN) == 1
        drv = drv.replace(MARK_OPEN, SM_PRINT + MARK_OPEN)
        for a, b in ALIGN:
            assert drv.count(a) == 1, a
            drv = drv.replace(a, b)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// generated by build/v1975_all8/test_v1975.py  %s  col=%s' % (PKG, col),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '// A 列：标量链' if col == 'A' else '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, col))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, col))
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s col=%s' % (PKG, col))
    return exe


def check_a1_windows():
    """A1 的 64 B 窗口公式：逐核铺满 [0, 2e) 且首尾字节 64 B 对齐（张量两端除外）。

    坐标统一到**绝对槽号** `g = row*e + s`（`o1 = o0 + e`）⇒ 两行是同一条连续张量。
    允许两个例外，都只属于**单个核**、且 `outOK` 已保证 `outA % 32 == 0`：
      · `g == 0`（张量头：只有 0 号核的 row0 头段从这里起）；
      · `g == 2e`（张量尾：只有最后一个核的 row1 尾段到这里止）。
    """
    print('== A1 窗口模型（Process L3539-3618 的逐字复算；bn=20/40, k%8!=0）==')
    bad = 0
    worst = 0
    for bn in (20, 40):
        for k in (1, 3, 4, 7, 10, 12, 20):
            for m in (40, 61, 64, 75, 109, 512):
                e = m * k
                for off in (0, 8, 16, 24, 32, 40, 56):
                    if off == 0 and (k & 7) == 0:
                        continue
                    ph0 = ((64 - off) & 63) >> 3
                    ph1 = (ph0 - (e & 7)) & 7
                    cov = [0] * (2 * e)
                    for bid in range(bn):
                        qs0 = m * bid // bn
                        qs1 = m * (bid + 1) // bn
                        ivs = []          # 绝对槽号区间（本核）
                        if off == 0 and (k & 7) == 0:
                            if qs0 < qs1:
                                ivs = [(qs0 * k, qs1 * k), (e + qs0 * k, e + qs1 * k)]
                        else:
                            lo0 = 0 if bid == 0 else qs0 * k + ((ph0 - qs0 * k) & 7)
                            lo0 = min(lo0, e)
                            hi0 = min(qs1 * k + ((ph0 - qs1 * k) & 7), e)
                            if bid == bn - 1:
                                hi0 = e
                            lo1 = (min(ph1, e) if bid == 0
                                   else qs0 * k + ((ph1 - qs0 * k) & 7))
                            lo1 = min(lo1, e)
                            hi1 = min(qs1 * k + ((ph1 - qs1 * k) & 7), e)
                            if bid == bn - 1:
                                hi1 = e
                            lo0, lo1 = min(lo0, hi0), min(lo1, hi1)
                            qa0 = None
                            qa1 = None
                            if lo0 < hi0:
                                qa0, qa1 = lo0 // k, -(-hi0 // k)
                            if lo1 < hi1:
                                u0, u1 = lo1 // k, -(-hi1 // k)
                                qa0 = u0 if qa0 is None else min(qa0, u0)
                                qa1 = u1 if qa1 is None else max(qa1, u1)
                            if qa0 is not None:
                                qa0, qa1 = max(qa0, 0), min(qa1, m)
                                if qa0 < qa1:
                                    if lo0 < hi0:
                                        ivs.append((lo0, hi0))
                                    if lo1 < hi1:
                                        ivs.append((e + lo1, e + hi1))
                            if ph1 > 0 and hi0 == e and lo0 < hi0:
                                b1 = min(ph1, e)
                                if min(-(-b1 // k), m) > 0:
                                    ivs.append((e, e + b1))
                        # 同一核的相邻区间合并（接缝行与 row0 尾段是同一条 64 B 行）
                        ivs.sort()
                        merged = []
                        for lo, hi in ivs:
                            if merged and lo <= merged[-1][1]:
                                merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
                            else:
                                merged.append((lo, hi))
                        for lo, hi in merged:
                            bb = off + 8 * lo
                            eb = off + 8 * hi
                            if (bb % 64 and lo != 0) or (eb % 64 and hi != 2 * e):
                                print('   FAIL align bn=%d k=%d m=%d off=%d bid=%d [%d,%d) '
                                      'bytes %d..%d' % (bn, k, m, off, bid, lo, hi, bb, eb))
                                bad += 1
                            for g in range(lo, hi):
                                cov[g] += 1
                    for g in range(2 * e):
                        if cov[g] == 0:
                            print('   FAIL gap bn=%d k=%d m=%d off=%d slot=%d'
                                  % (bn, k, m, off, g))
                            bad += 1
                            break
                    worst = max(worst, max(cov))
    print('  windows: %s   (max multiplicity = %d; 1 = 每个 64 B 行恰好写一次)'
          % ('OK' if bad == 0 else 'FAIL(%d)' % bad, worst))
    return bad


def main():
    print('== v1975-all8 验收：%d 格 × 对拍 + A1 窗口模型 ==' % len(CASES))
    exA = compose('A', 'A')
    exB = compose('B', 'B')
    exC = compose('C', 'C')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, bx, by, bn, col, phases) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, bx=bx, by=by)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, bn)
        if rA is None:
            print('  %-18s 运行失败 A=%s' % (name, eA[:60]))
            bad += 1
            continue
        for ph in phases:
            os.environ['V1975_SHIFT'] = str(ph)
            oX = os.path.join(OUTD, '%s.%s.%s.p%d.txt' % (PKG, name, col, ph))
            rX, eX = ab.run(exB if col == 'B' else exC, c, oX, bn)
            if rX is None:
                print('  %-18s 运行失败 X=%s' % (name, eX[:60]))
                bad += 1
                continue
            ok = (rA == rX)
            note = ''
            if not ok:
                lim = min(len(rA), len(rX))
                p = next((t for t in range(lim) if rA[t] != rX[t]), lim)
                note = '  首个差异 @ %d' % p
                bad += 1
            hm = ''
            if col == 'C':
                mm = re.search(r'SMALL main_ok=(\d+) main_seg=(\d+) main_fb=(\d+) '
                               r'seam_ok=(\d+) seam_seg=(\d+) seam_fb=(\d+)', eX or '')
                if mm:
                    g = [int(x) for x in mm.groups()]
                    hm = '  [main ok=%d seg=%d fb=%d | seam ok=%d seg=%d fb=%d]' % tuple(g)
                    if g[0] + g[1] == 0:
                        hm += ' <-- 小臂零命中！'
                        bad += 1
            print('  %-18s bn=%-2d k=%-2d phase=%d col=%s  A==X: %-5s%s%s'
                  % (name, bn, k, ph, col, ok, note, hm))
    nb = check_a1_windows()
    print('')
    print('RESULT: %s   (对拍不一致 %d 格 / 共 %d；A1 窗口模型 %s)'
          % ('PASS' if (bad == 0 and nb == 0) else 'FAIL', bad, len(CASES),
             'OK' if nb == 0 else 'FAIL'))
    return 0 if (bad == 0 and nb == 0) else 1


sys.exit(main())
