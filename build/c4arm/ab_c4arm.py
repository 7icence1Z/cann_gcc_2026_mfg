# -*- coding: utf-8 -*-
"""build/c4arm/ab_c4arm.py —— c4 真形状上「cells 臂 vs CSR 臂」的 **Process 级 A/B**。

只读既有包 + 只写 build/c4arm/**：
  * `ops/radius/v2571-yub` 整目录复制到 `build/c4arm/_pkgA`（**基线**，零改动）
    与 `build/c4arm/_pkgB`（**唯一变量**：`Process` 里 fp32 `d==2` 先试 RadiusQueryCells，
    失败再回 RadiusGlobalCSR）。两版其余文件逐字节相同。
  * TU = 冻结 shim（rs.SHIMBASE，UB 数组已 thread_local 化）+ rs.SHIMTXT（排序族）
        + 包内 [CORE-BEGIN]..[CORE-END] + 包内 `struct DevSyncAll`..`Process()` 尾段
        + build/c4arm/drv_process.cpp（40 线程伪并发，每线程调 `Process()`）
  * 计数器：shim 的 g_n_* 在内存里改成 `__atomic_fetch_add`（否则 40 线程丢数）；
    另在五个臂入口注入 `g_c4_*`（调用次数 + Σ 查询）。

口径（必须先声明，见输出表头）：
  * `vec`  = 向量指令**发射条数**（每次调用 1 条；shim 没有 repeat 模型，不按 lane 展开）
  * `dc`   = DataCopy(GM->UB) **元素数**（唯一带"宽度"的量）
  * `get/set/getGM` = UB/GM 标量访问次数
  * **没有 cycle 模型**：本台只能报"执行了多少条 op / 动了多少元素"，不能报周期，也不能报 µs。
  * `qc/csr/...` = 臂入口**被调用**的次数（不是"成功次数"）；成功与否另用逐核 ok=B/B 判。

用法：
  python -X utf8 -B build/c4arm/ab_c4arm.py
  python -X utf8 -B build/c4arm/ab_c4arm.py --keep
"""
import io
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

import numpy as np          # noqa: E402
import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402

OUTD = rs.OUTD
PARENT = 'v2571-yub'
BN = 40

# c4 判题形状（build/real_shape_bn40.py L101-102：n=24025 m=7585 k=64 D=2 f32 单批）
CASE = ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1)

# ---------------------------------------------------------------------------
# B 版补丁：唯一变量 = Process 里 fp32 d==2 先试 cells 臂
# ---------------------------------------------------------------------------
P_OLD = """            if constexpr (!kIsFp16) {
                if (td_.d == 2u) {
                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
"""
P_NEW = """            if constexpr (!kIsFp16) {
                if (td_.d == 2u) {
                    // [c4arm B 版] 先试 cells 臂，失败再回 CSR（本行是本包唯一变量）
                    {
                        const bool armWorthC4 =
                            ((float)args_.n * (0.156f - 6.0f / 128.0f) - 1400.0f
                             - (float)args_.n * 128.0f / (float)args_.m) > 0.0f;
                        if (bn == 40 && armWorthC4 && args_.bx == 1 && args_.by == 1) {
                            const int64_t cq0 = m * bid / bn;
                            const int64_t cq1 = m * (bid + 1) / bn;
                            if (cq0 < cq1 &&
                                RadiusQueryCells<2, false>(args_, cq0, cq1, 0, e, 0, e)) { return; }
                        }
                    }
                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
"""

C4_DECL = """
// ===== build/c4arm/ab_c4arm.py 注入：Process 级驱动所需的宿主桩（不改包） =====
struct C4Bar {
    int n, cnt, gen;
    std::mutex mu;
    std::condition_variable cv;
    explicit C4Bar(int n_) : n(n_), cnt(0), gen(0) {}
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen;
        if (++cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        cv.wait(lk, [&] { return gen != g; });
    }
};
static C4Bar *g_c4_bar = nullptr;
static thread_local int64_t g_c4_bn = 1;
static thread_local int64_t g_c4_bid = 0;
static inline int64_t GetBlockNum() { return g_c4_bn; }
static inline int64_t GetBlockIdx() { return g_c4_bid; }
namespace AscendC {
static inline void SyncAll() { if (g_c4_bar) { g_c4_bar->wait(); } }
}
// 逐核统计（判题拓扑下"总 op 数"可能掩盖核间极差 ⇒ 必须报 max/mean/p50）
static long long g_c4_qc = 0, g_c4_qcq = 0, g_c4_csr = 0, g_c4_t4 = 0, g_c4_gs = 0, g_c4_ub = 0;
static long long g_c4_tvec[64] = {0};
static long long g_c4_tget[64] = {0};
static long long g_c4_tset[64] = {0};
"""

# 臂入口计数（锚点与 build/nocsr_arms.py 同一批，逐条断言唯一）
ARM_INJ = [
    ('const int64_t slots=a.m*a.k;',
     '{ ++g_c4_qc; g_c4_qcq += (long long)(qs1 - qs0); }\n    const int64_t slots=a.m*a.k;'),
    ('    if (a.bid < 0 || a.bid >= 40) { return false; }',
     '    ++g_c4_csr;\n    if (a.bid < 0 || a.bid >= 40) { return false; }'),
    ('    const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048',
     '    ++g_c4_t4;\n    const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048'),
    ('    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);',
     '    ++g_c4_gs;\n    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'),
    ('    if constexpr (DD != 2 || FP16) { return false; } else {',
     '    ++g_c4_ub;\n    if constexpr (DD != 2 || FP16) { return false; } else {'),
]

ATOM_CNT = re.compile(r'\+\+(g_n_[A-Za-z_]+);')
ATOM_ADD = re.compile(r'(g_n_dc) \+= \(long long\)count - 1;')


def patch_shim_atomic(txt):
    txt = txt.replace('++g_n_get;',
                      '{ __atomic_fetch_add(&g_n_get, 1LL, __ATOMIC_RELAXED); '
                      '__atomic_fetch_add(&g_c4_tget[g_c4_bid], 1LL, __ATOMIC_RELAXED); }')
    txt = txt.replace('++g_n_set;',
                      '{ __atomic_fetch_add(&g_n_set, 1LL, __ATOMIC_RELAXED); '
                      '__atomic_fetch_add(&g_c4_tset[g_c4_bid], 1LL, __ATOMIC_RELAXED); }')
    txt = txt.replace('++g_n_vec;',
                      '{ __atomic_fetch_add(&g_n_vec, 1LL, __ATOMIC_RELAXED); '
                      '__atomic_fetch_add(&g_c4_tvec[g_c4_bid], 1LL, __ATOMIC_RELAXED); }')
    txt = ATOM_CNT.sub(r'__atomic_fetch_add(&\1, 1LL, __ATOMIC_RELAXED);', txt)
    txt = ATOM_ADD.sub(r'__atomic_fetch_add(&g_n_dc, (long long)count - 1, __ATOMIC_RELAXED);', txt)
    return txt


def copy_pkg(dst):
    src = os.path.join(ROOT, 'ops', 'radius', PARENT)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def make_pkgs():
    a = copy_pkg(os.path.join(HERE, '_pkgA'))
    b = copy_pkg(os.path.join(HERE, '_pkgB'))
    fb = os.path.join(b, 'op_kernel', 'radius.cpp')
    txt = io.open(fb, encoding='utf-8').read()
    assert txt.count(P_OLD) == 1, 'B 版补丁锚点命中 %d 次' % txt.count(P_OLD)
    txt = txt.replace(P_OLD, P_NEW)
    io.open(fb, 'w', encoding='utf-8', newline='\n').write(txt)
    return a, b


def assemble(pkgdir, tag):
    src = io.open(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
    core = ab.SIM.extract_core(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'))
    for old, new in ARM_INJ:
        assert core.count(old) == 1, '臂计数锚点命中 %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    i = src.index('struct DevSyncAll {')
    j = src.index('template <typename DT_X, bool SMALL_US, bool USE_CSR>\n__global__')
    tail = src[i:j]
    tiling = io.open(os.path.join(pkgdir, 'op_kernel', 'radius_tiling.h'), encoding='utf-8').read()
    tiling = '\n'.join(l for l in tiling.split('\n')
                       if not l.startswith('#pragma') and not l.startswith('#include'))
    drv = io.open(os.path.join(HERE, 'drv_process.cpp'), encoding='utf-8').read()
    parts = [
        '// auto-generated by build/c4arm/ab_c4arm.py  pkg=%s tag=%s' % (pkgdir, tag),
        '#include <thread>', '#include <mutex>', '#include <condition_variable>',
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#define GM_ADDR void*',
        '#define V2202_SHIM_INLINED 1',
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        C4_DECL,
        patch_shim_atomic(rs.SHIMBASE),
        rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        tiling,
        core,
        tail,
        drv,
    ]
    tu = os.path.join(OUTD, '_c4arm_%s.cpp' % tag)
    exe = os.path.join(OUTD, '_c4arm_%s.exe' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: %s (%s)' % (tag, pkgdir))
    return exe, dt


def parse_all(err):
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'C4ARM ', 'C4PC '):
            if not ln.startswith(pre):
                continue
            for it in ln[len(pre):].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


def parse_tvl(err):
    for ln in (err or '').split('\n'):
        if ln.startswith('C4TVL'):
            return [int(x) for x in ln[5:].split()]
    return []


def per_core_ok(raw, case, bn):
    """逐核 ok：把 [0,m) 按 q0=m*bid/bn 切开，逐核对两行。返回 (ok数, 坏核列表)。"""
    g = ab.REF.golden(case, rs.cell_name(case))
    toks = raw.split()
    E = int(toks[0])
    got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, E)
    m, k = int(case.y.shape[0]), int(case.k)
    bad = []
    for bid in range(bn):
        q0 = m * bid // bn
        q1 = m * (bid + 1) // bn
        if q0 >= q1:
            continue
        seg = got[:, q0 * k:q1 * k]
        gs = g[:, q0 * k:q1 * k]
        if not np.array_equal(seg, gs):
            bad.append(bid)
    return bn - len(bad), bad


def main(argv):
    keep = '--keep' in argv
    rhos = [6.0]
    for a_ in argv:
        if a_.startswith('--rhos='):
            rhos = [float(x) for x in a_.split('=', 1)[1].split(',')]
    os.makedirs(OUTD, exist_ok=True)
    a, b = make_pkgs()
    import hashlib
    ka = io.open(os.path.join(a, 'op_kernel', 'radius.cpp'), 'rb').read()
    kb = io.open(os.path.join(b, 'op_kernel', 'radius.cpp'), 'rb').read()
    kp = io.open(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'), 'rb').read()
    print('== c4arm A/B  pkgA=%s（基线，kernel md5 %s）' % (PARENT, hashlib.md5(ka).hexdigest()))
    print('   pkgA 与父包 kernel 逐字节相同: %s   pkgB 与 pkgA 字节差: %+d'
          % (ka == kp, len(kb) - len(ka)))

    name, n, m, d, k, r0, dt, ign, same, hf, bx, by = CASE
    exes = {}
    for tag, pkg in (('A', a), ('B', b)):
        exe, sec = assemble(pkg, tag)
        exes[tag] = (exe, sec)
        print('   [%s] 编译 %.1fs  exe=%s' % (tag, sec, os.path.basename(exe)))

    allrows = {}
    for rr in rhos:
        case = ab.case_of(name, n, m, d, k, rr, ign=bool(ign), dtype=dt,
                          seed=(__import__('zlib').crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=same, bx=bx, by=by, half=hf)[1]
        print('-' * 120)
        print('   case=%s n=%d m=%d k=%d D=%d %s bn=%d  r=%.3f' % (name, n, m, k, d, dt, BN, rr))
        rows = dict()
        for tag in ('A', 'B'):
            exe, _ = exes[tag]
            out = os.path.join(OUTD, '_c4arm_%s.txt' % tag)
            raw, err = ab.run(exe, case, out, BN)
            if raw is None:
                print('   [%s] CRASH  %s' % (tag, (err or '')[-300:]))
                rows[tag] = None
                continue
            ok, msg, det = rs.cmp_gold(raw, case)
            st = parse_all(err)
            tvl = parse_tvl(err)
            okc, bad = per_core_ok(raw, case, BN)
            rows[tag] = (ok, st, okc, msg, det, bad)
            print('   [%s] %s  ok=%d/%d  Σnq=%s  qc=%s csr=%s t4=%s gs=%s ub=%s'
                  % (tag, 'PASS' if ok else 'FAIL', okc, BN, st.get('qcq', '-'),
                     st.get('qc', 0), st.get('csr', 0), st.get('t4', 0),
                     st.get('gs', 0), st.get('ub', 0)))
            print('       逐核 vec: max=%s mean=%s p50=%s min=%s  tget_max=%s tset_max=%s'
                  % (st.get('tvec_max'), st.get('tvec_mean'), st.get('tvec_p50'),
                     st.get('tvec_min'), st.get('tget_max'), st.get('tset_max')))
            if tvl:
                print('       逐核 vec 明细(bid 0..39): %s' % ' '.join(str(x) for x in tvl))
            if not ok:
                print('       └ %s %s  bad=%s' % (msg, det, bad[:8]))
            print('       STAT dc=%s get=%s set=%s vec=%s | ST2 gath=%s dcCalls=%s sf=%s '
                  'wait=%s bar=%s getGM=%s | ST3 cmp=%s gmsk=%s cvi=%s'
                  % (st.get('dc'), st.get('get'), st.get('set'), st.get('vec'),
                     st.get('gath'), st.get('dcCalls'), st.get('sf'), st.get('wait'),
                     st.get('bar'), st.get('getGM'), st.get('cmp'), st.get('gmsk'),
                     st.get('cvi')))
        allrows[rr] = rows

    print('=' * 120)
    keys = (('vec', 'vec 发射条数'), ('dc', 'dc 元素数'), ('get', 'get 标量读'),
            ('set', 'set 标量写'), ('cmp', 'cmp 次数'), ('gmsk', 'gmsk 次数'),
            ('dcCalls', 'dc 调用数'), ('gath', 'gath 次数'), ('bar', 'bar 次数'),
            ('sf', 'sf'), ('cvi', 'cvi 次数'), ('getGM', 'getGM 标量读'))
    for rr in rhos:
        rows = allrows[rr]
        if not rows.get('A') or not rows.get('B'):
            continue
        sa, sb = rows['A'][1], rows['B'][1]
        print('r=%.3f   %-12s %14s %14s %10s' % (rr, 'op类', 'A:CSR', 'B:cells', 'A/B(>1=cells省)'))
        for key, label in keys:
            va, vb = sa.get(key, 0), sb.get(key, 0)
            print('        %-12s %14d %14d %10s' % (key, va, vb,
                                                    ('%.3f' % (va / float(vb))) if vb else 'inf'))
    if not keep:
        for f in os.listdir(OUTD):
            if f.startswith('_c4arm_'):
                try:
                    os.remove(os.path.join(OUTD, f))
                except OSError:
                    pass
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
