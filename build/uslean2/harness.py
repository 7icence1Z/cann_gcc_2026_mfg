# -*- coding: utf-8 -*-
# =====================================================================
# build/uslean2/harness.py —— **n <= 2048 薄路径带的语义门禁**（新目录；不动 build/ 既有脚本、不动 ops/radius/**）
#
# 为什么需要它（AGENTS §9 ⑳ 的同一类坑，这次是**形状 × 编译期档位**两重盲区）：
#   ① 形状：现行 34 用例门禁里 `c1` 那行是 `n = 8192`，超出薄路径闸 `n <= 2048`
#      ⇒ 任何 `n <= 2048` 的新臂在 34 用例里**一次都不跑**。
#   ② 编译期档位（本脚本实测出来的、比 ① 更硬的一条）：
#      薄路径根本不是运行期 `if`，而是**模板参数 `SMALL_US`**：
#        host `radius.cpp` L64-65：`wide_axis = (n >= 8192) || (m*k >= 65536)`；`SMALL_US = wide_axis ? 0 : 1`
#        kernel L3492-3498：`if constexpr (SMALL_US) { RadiusSmallDirect(...) }`
#      而 `ab2dt` 的驱动（以及 `_suite_vec` / `run_suite` 拼的 TU）调的是
#        `RadiusRunRange<DD, FP16>(a)`  —— **SMALL_US 取默认 false**
#      ⇒ 整个 `n <= 2048` 带的生产路径（`RadiusSmallDirect` / `RadiusQueryCells` / `RadiusUbDirect`）
#        在**所有**本地门禁里都是**从没被实例化过**的死码。
#      本脚本因此同时跑两列：`B0 = <DD,FP16>`（现状门禁口径）与 `B1 = <DD,FP16,true>`（判题真实口径）。
#
# 三路对拍（缺一路就不算证据）：
#   ① 金标   = `tools/radius_ref.py : golden(case, {'excl':'attr'})` —— numpy 朴素全量扫
#              （first-K **按扫描序**、空槽 `(-1,-1)`、`out` 是 `(2, M*K)` int64、禁跨批）
#   ② 标量链 = 同包 core，**不给** `RADIUS_HAVE_VEC` ⇒ 逐查询 `RadiusScanQuery`（语义 oracle）
#   ③ 向量臂 = 同包 core，给 `RADIUS_HAVE_VEC 1`，SMALL_US = false / true 各一列
#   判定 = ①==②==③ 逐元素全等（int64 逐字节等价）。
#
# 分支列（防"机制零执行"，AGENTS §9 ⑳ 第二例 v1290-qtile8）：
#   `sl`   = `RadiusSmallDirect<DD,FP16>(...)` **被调用**的次数（注入在唯一调用点 L3497）
#   `slok` = 它返回 true ⇒ 该核批次真的被薄臂接管
#   `vec`  = shim 计数：向量指令条数（来自 stderr STAT）
#
# ⚠️ 本驱动的边界（REPORT.md 里也写了）：驱动走 `RadiusRunRange(a)` 单参入口，
#   **`Process()` 与 `RadiusRunSegs` 从不执行** ⇒ `bx>1`/`by>1`（多批）用例**不能**用本脚本判语义，
#   只判 A vs B1 的一致性（标 `N/A(seg)`）。空 batch / 禁跨批这两条合同必须另用 `Process` 级驱动覆盖。
#
# 用法：
#   python -B build/uslean2/harness.py                  # 全矩阵（默认包 v2335-us4-fma）
#   python -B build/uslean2/harness.py v2450-xxx        # 换包
#   python -B build/uslean2/harness.py --quick          # 只跑每形状的 dense 档
#   python -B build/uslean2/harness.py --bn=40          # 判题拓扑（每核工作量）
# 退出码 0 = 全 PASS；1 = 有不一致；2 = 编译失败。
# =====================================================================
import io
import os
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import ab2dt as ab          # noqa: E402  （只用 GXX/DRV/SIM/SHIM/REF/parse，不跑它的 main）
import run_suite as rs      # noqa: E402  （只用它的 build_exe / parse_all，不跑它的 main）

REF = ab.REF
OUTD = os.path.join(HERE, '_out')
CASD = os.path.join(HERE, '_case')
os.makedirs(OUTD, exist_ok=True)
os.makedirs(CASD, exist_ok=True)

# 合同口径的参考 cell：`excl='attr'` = `ignore_same_index` 时按**全局 j**剔除（STATEMENT_MAP L279）。
# 其余 key 取 radius_ref 的默认值：window='closed'（单批）/ order='scan'（扫描序 first-K）/ fill=-1 / band='le'。
CELL = {'excl': 'attr'}

ARGV = [a for a in sys.argv[1:] if not a.startswith('-')]
OPTS = [a for a in sys.argv[1:] if a.startswith('-')]
PKG = ARGV[0] if ARGV else 'v2335-us4-fma'
QUICK = '--quick' in OPTS
# ⚠️ 默认 bn=20 是**判题 µs 四格拓扑**（n<=2048 带就落在这四格）。
#    薄路径入口有一个 `nq <= 16` 的门（`kk % 8 == 0` 支，见 kernel L2340-2341）
#    ⇒ bn=1 时 nq == m ∈ {20,42,75} > 16 ⇒ 薄臂 **100% 拒收**（实测 sl=1 / slok=0）。
#    这就是 AGENTS §9 ⑳ 的第三例：门禁全跑 bn=1 ⇒ 依赖每核工作量的分支零覆盖。
BN = 20
for _o in OPTS:
    if _o.startswith('--bn='):
        BN = int(_o.split('=', 1)[1])
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# ---------------------------------------------------------------------------
# 计数器注入：**只改内存里的 core 文本**，`ops/radius/**` 一个字节不动。
#   锚点 = `RadiusSmallDirect` 的唯一 7 参调用点（L3497），且在 `if constexpr (SMALL_US)` 里。
# ---------------------------------------------------------------------------
SL_ANCHOR = 'if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
SL_PATCH = ('{ const bool us2_sl = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'
            '\n        ++g_us2_sl; if (us2_sl) { ++g_us2_sl_ok; return; } }')
DRV_ANCHOR = 'RadiusRunRange<DD, FP16>(a);'
SMUS_OLD = 'bool SMALL_US = false, bool USE_CSR = false>'
SMUS_NEW = 'bool SMALL_US = true, bool USE_CSR = false>'

rs.DRVFIX = list(rs.DRVFIX) + [
    ('cvi=%lld\\n"', 'cvi=%lld sl=%lld slok=%lld\\n"'),
    ('(long long)g_n_cvi);', '(long long)g_n_cvi, g_us2_sl, g_us2_sl_ok);'),
]
rs.DECL = rs.DECL + '\nstatic long long g_us2_sl = 0;\nstatic long long g_us2_sl_ok = 0;\n'
rs.INJ = list(rs.INJ) + [(SL_ANCHOR, SL_PATCH)]
rs.OUTD = OUTD
rs.ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def build_vec(tag, smallus):
    """③ 向量臂（run_suite 的 compose：shim + shim_sort + RADIUS_HAVE_VEC）。
    smallus=True ⇒ 把 core 里 `SMALL_US` 的**默认实参**改成 true ⇒ 驱动的
    `RadiusRunRange<DD,FP16>(a)` 实例化到 `SMALL_US=1`（判题真实口径：host L64-65
    `wide_axis = (n>=8192)||(m*k>=65536)` ⇒ µs 四格 SMALL_US=1）。
    只改内存里的 core 文本（两处 template 声明），`ops/radius/**` 不动。"""
    nrep = [0]
    _orig = rs.ab.SIM.extract_core

    def _extract(path):
        core = _orig(path)
        nrep[0] = core.count(SMUS_OLD)
        assert nrep[0] >= 1, 'SMALL_US 默认实参锚点没找到'
        return core.replace(SMUS_OLD, SMUS_NEW)

    if smallus:
        rs.ab.SIM.extract_core = _extract
    try:
        exe, dt = rs.build_exe(PKG, tag)
    finally:
        rs.ab.SIM.extract_core = _orig
    if smallus:
        print('       （SMALL_US 默认实参改写 %d 处 → true）' % nrep[0])
    print('  编译 OK: %-22s %-40s %5.1f s'
          % ('向量臂 SMALL_US=%d' % (1 if smallus else 0), os.path.basename(exe), dt))
    return exe


def build_scalar(tag):
    """② 标量链（不给 RADIUS_HAVE_VEC）⇒ 逐查询 `RadiusScanQuery`，语义 oracle。"""
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/uslean2/harness.py · 标量链）  pkg=%s' % PKG,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '// 标量链：**不定义** RADIUS_HAVE_VEC',
        core,
        drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s%s.cpp' % (PKG, tag))
    exe = os.path.join(OUTD, '_%s%s.exe' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: 标量链')
    print('  编译 OK: %-22s %-40s %5.1f s' % ('标量链', os.path.basename(exe), dt))
    return exe


# ---------------------------------------------------------------------------
# 用例矩阵
#   形状：n ∈ {64,128,200,512,1024,2048} × m ∈ {20,42,75} × D ∈ {2,3} × k ∈ {8,32,64}
#   每形状三个语义档：
#     dense = r=2.0 覆盖全域 ⇒ 命中数 > k ⇒ **first-K 按扫描序截断**
#     zero  = y 挪到 [8,9] ⇒ **0 命中** ⇒ 全空槽 (-1,-1)
#     r0    = r = 0       ⇒ 题面 L256「整段 (-1,-1)」
#     exact = n == k 且 r 覆盖全域 ⇒ **恰好 k 个命中**（不溢出）
#   另加：ignore_same_index（y ≡ x，m = n）、空 batch（bx=2 且第 0 批 0 点）、fp16。
# ---------------------------------------------------------------------------
def case_list():
    cs = []

    def add(tag, n, m, d, k, **kw):
        cs.append(dict(tag=tag, n=n, m=m, d=d, k=k, **kw))

    for d in (2, 3):
        for n in (64, 128, 200, 512, 1024, 2048):
            for m in (20, 42, 75):
                for k in (8, 32, 64):
                    base = dict(seed=1000 + n + 7 * m + 11 * d + 13 * k)
                    add('dense', n, m, d, k, r=2.0, **base)
                    if QUICK:
                        continue
                    add('zero', n, m, d, k, r=0.5, y_lo=8.0, y_hi=9.0, **base)
                    add('r0', n, m, d, k, r=0.0, **base)
                    if n == k:
                        add('exact', n, m, d, k, r=2.0, **base)
    if not QUICK:
        # 空 batch：bx=2 且第 1 批 0 点 ⇒ ptr_x = [0,0,n]（题面「空 batch 的 ptr 相邻元素相等」）
        #   ⚠️ 多批 ⇒ 只判 A==B1，不判 golden（驱动不执行 `RadiusRunSegs`）
        for n in (64, 512, 2048):
            add('emptyb', n, 20, 2, 8, r=2.0, bx=2, empty_x=1, seed=3000 + n)
        # ignore_same_index：y 与 x 同点集（m == n），r 覆盖全域 ⇒ 命中 n-1 个（剔除 j == i）
        for n in (64, 128, 200, 512, 1024, 2048):
            add('ign-on', n, n, 2, 32, r=2.0, ign=True, same_points=True, seed=4000 + n)
            add('ign-off', n, n, 2, 32, r=2.0, ign=False, same_points=True, seed=4000 + n)
        # fp16 三档（c2/c8 是 fp16）
        for (n, m, d, k) in ((2048, 43, 2, 8), (512, 42, 2, 8), (2048, 42, 3, 32)):
            add('f16-dense', n, m, d, k, r=2.0, dtype='f16', seed=5000 + n + d)
            add('f16-zero', n, m, d, k, r=0.5, dtype='f16', y_lo=8.0, y_hi=9.0, seed=6000 + n + d)
    return cs


def make_case(c):
    kw = {kk: vv for kk, vv in c.items()
          if kk in ('bx', 'by', 'empty_x', 'empty_y', 'counts_x', 'counts_y',
                    'x_lo', 'x_hi', 'y_lo', 'y_hi', 'lo', 'hi')}
    return REF.gen_case(c['seed'], c['n'], c['m'], d=c['d'], k=c['k'],
                        r=c.get('r', 2.0), ignore_same=bool(c.get('ign', False)),
                        dtype=c.get('dtype', 'f32'), **kw)


def run_exe(exe, cpath, opath):
    p = subprocess.run([exe, cpath, opath, '1', str(BN), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, rs.parse_all(p.stderr), (p.stderr or '')


def load_out_or_none(path):
    try:
        return np.asarray(REF.load_out(path), dtype=np.int64).reshape(2, -1)
    except Exception:
        return None


def main():
    print('=' * 132)
    print('== 04 Radius · n<=2048 薄路径带语义门禁 ==  pkg=%s  bn=%d  quick=%s  cell=%s'
          % (PKG, BN, QUICK, CELL))
    print('=' * 132)
    if not os.path.isfile(KERNEL):
        print('找不到包: %s' % KERNEL)
        return 2
    print('  kernel %s  %d B' % (os.path.relpath(KERNEL, ROOT).replace('\\', '/'),
                                 os.path.getsize(KERNEL)))
    exA = build_scalar('_A')
    exB0 = build_vec('_B0', False)
    exB1 = build_vec('_B1', True)

    cs = case_list()
    print('  用例数 %d / 形状 %d 种' % (len(cs), len({(c['n'], c['m'], c['d'], c['k']) for c in cs})))
    print('')
    hdr = ('%-14s %5s %4s %2s %3s %5s %-3s %-3s %-3s | %-5s %-5s %-5s %-5s | %6s %4s %7s | %s'
           % ('case', 'n', 'm', 'D', 'K', 'r', 'ign', 'seg', 'f16',
              'g==A', 'g==B0', 'g==B1', 'A==B1', 'vec', 'sl', '接管', '判定'))
    print(hdr)
    print('-' * len(hdr))

    bad = 0
    n_seg_na = 0
    rows = []
    cov = {}
    for c in cs:
        case = make_case(c)
        name = '%s-n%d-m%d-d%d-k%d' % (c['tag'], c['n'], c['m'], c['d'], c['k'])
        cp = os.path.join(CASD, name + '.txt')
        REF.dump_case(case, cp)
        g = np.asarray(REF.golden(case, CELL), dtype=np.int64).reshape(2, -1)
        seg = (c.get('bx', 1) > 1) or (c.get('by', 1) > 1)
        outs = {}
        stats = {}
        for tag, exe in (('A', exA), ('B0', exB0), ('B1', exB1)):
            op = os.path.join(OUTD, name + '.' + tag + '.txt')
            rc, st, err = run_exe(exe, cp, op)
            outs[tag] = (rc, load_out_or_none(op), err)
            stats[tag] = st

        def eq(t1, t2):
            v1, v2 = outs[t1][1], outs[t2][1]
            return (v1 is not None) and (v2 is not None) and bool(np.array_equal(v1, v2))

        def eqg(t):
            v = outs[t][1]
            return (v is not None) and v.shape == g.shape and bool(np.array_equal(v, g))

        gA, gB0, gB1, AB1 = eqg('A'), eqg('B0'), eqg('B1'), eq('A', 'B1')
        rcs_ok = all(outs[t][0] == 0 for t in outs)
        if seg:
            # 驱动不执行 `Process`/`RadiusRunSegs` ⇒ 多批语义不可判（见文件头）
            ok = rcs_ok and AB1
            n_seg_na += 1
        else:
            ok = rcs_ok and gA and gB0 and gB1 and AB1
        if not ok:
            bad += 1
        sl = stats['B1'].get('sl', 0)
        slok = stats['B1'].get('slok', 0)
        verdict = ('N/A(sg)' if seg else ('PASS' if ok else 'FAIL'))
        print('%-14s %5d %4d %2d %3d %5.3g %-3s %-3s %-3s | %-5s %-5s %-5s %-5s | %6d %4d %7s | %s'
              % (name[:14], c['n'], c['m'], c['d'], c['k'], c.get('r', 2.0),
                 'Y' if c.get('ign') else '.', 'Y' if seg else '.',
                 'Y' if c.get('dtype') == 'f16' else '.',
                 'OK' if gA else 'DIFF', 'OK' if gB0 else 'DIFF',
                 'OK' if gB1 else 'DIFF', 'OK' if AB1 else 'DIFF',
                 stats['B1'].get('vec', 0), sl, '%d/%d' % (slok, BN), verdict))
        if not ok:
            for tag in ('A', 'B0', 'B1'):
                v, err = outs[tag][1], outs[tag][2]
                if v is None:
                    print('    [%s] rc=%d 输出不可读: %s' % (tag, outs[tag][0], err.strip()[:300]))
                elif v.shape != g.shape:
                    print('    [%s] shape %s != golden %s' % (tag, v.shape, g.shape))
                elif not np.array_equal(v, g):
                    dd = np.argwhere(v != g)
                    print('    [%s] %d 处不等，首个 @ (row%d, idx%d): %d != golden %d'
                          % (tag, len(dd), dd[0][0], dd[0][1], v[tuple(dd[0])], g[tuple(dd[0])]))
        key = (c['n'], c['m'], c['d'], c['k'])
        cov.setdefault(key, [0, 0])
        cov[key][0] += 1
        if sl > 0:
            cov[key][1] += 1
        rows.append((name, ok, sl, slok, seg))

    print('')
    print('-' * 132)
    print('覆盖矩阵（`RadiusSmallDirect` 在 SMALL_US=1 下是否真的被执行：该形状跑了几档 / 其中 sl>0 的档数）')
    print('-' * 132)
    hit = 0
    for key in sorted(cov):
        n, m, d, k = key
        tot, ran = cov[key]
        if ran:
            hit += 1
        print('  n=%-5d m=%-4d D=%d k=%-3d  %d 档  sl>0: %d  %s'
              % (n, m, d, k, tot, ran, '薄臂接管' if ran else '**薄臂未跑**'))
    print('')
    nz = [r for r in rows if not r[4]]
    nsl = sum(1 for r in nz if r[2] > 0)
    nfull = sum(1 for r in nz if r[3] == BN)
    print('统计：%d 用例（可判 %d / 多批 N/A %d）/ %d 不一致 / 可判档里 sl>0 的 %d（%.0f%%）/ '
          '**全核接管 %d（%.0f%%）** / 形状覆盖 %d/%d'
          % (len(rows), len(nz), n_seg_na, bad, nsl,
             100.0 * nsl / max(1, len(nz)), nfull,
             100.0 * nfull / max(1, len(nz)), hit, len(cov)))
    if nfull == 0 and BN > 1:
        print('⚠️ 薄臂**全核零接管**：本包 `RadiusSmallDirect` 在这条带里一次都没接管（机制零执行）')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
