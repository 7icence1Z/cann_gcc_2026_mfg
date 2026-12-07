# -*- coding: utf-8 -*-
# =====================================================================
# [uslean32] **薄路径档 n ≤ 2048 语义对拍台**（34 用例零覆盖的那一档）
#
# ⚠️ 本文件与 `build/uslean2/harness.py`（uslean8 在写）**不同路径、不互相覆盖**：
#   那边是「向量臂 vs 标量链自 oracle + dense/zero/r0/exact 四档」的大矩阵；
#   这边是「向量臂 vs `tools/radius_ref.py` 朴素全扫 golden + 逐核 ok=B/B + 内核实测 Σnq」。
#   两份互不依赖，可交叉验证同一形状。
#
# 为什么需要它（决策 76 / AGENTS ⑳ 的老坑）：
#   `build/v2202_suite/run_suite.py` 的 34 个用例里**只有 `c7-d3k8-f16`（n=1025）**落在薄路径闸
#   `64 ≤ n ≤ 2048` 内；`c1-d3k8-f32` 是 **n=8192**、`dense-*` 是 4097 ⇒ 任何改薄路径
#   （`RadiusSmallDirect` / 薄臂 / 查询维铺开 / blockDim 容量公式）的包，
#   **34 用例里几乎一次都不跑**，"门全绿"等于"旧路自比旧路"。
#
# 本脚本给四件事（前两条是 34 用例从来不给的）：
#   ① 语义：矩阵 n ∈ {64,128,200,512,1024,2048} × m ∈ {20,42,75} × D ∈ {2,3} × k ∈ {8,32}
#      ＋ 顶满 K / ignore_same / fp16 / r=0 / 边界 n —— 与 golden **整表逐字节**比；
#   ② 逐核：把 [0,m) 按派生分区 `q0=m*bid/bn` 切给 bn 个核，逐核比自己那一段 ⇒ `ok=B/B`
#      （核没跑、漏段、重复写都会被打出来）；
#   ③ **实测**机制活性：在 `RadiusSmallDirect` 的**唯一调用点**注入计数器（只改内存里的 TU 文本，
#      `ops/radius/**` 一个字节不动）⇒ 打印 `call/ok/Σnq`；
#      **`Σnq == m` 是内核实测值，不是按公式推的**；
#   ④ 派生分区无缝审计（[DERIVED] 标注，与②③互证）。
#
# 用法：
#   python -B build/uslean2/harness_uslean32.py v2455-bdsmall
#   python -B build/uslean2/harness_uslean32.py v2335-us4-fma --bns=1,8,20,40 --only=n128
#   python -B build/uslean2/harness_uslean32.py v2335-us4-fma --quick --bns=20
#
# 判据：任一 CRASH/DIFF/`ok<B/B`/`Σnq!=m` ⇒ RESULT: FAIL
# =====================================================================
import io
import os
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import numpy as np          # noqa: E402
import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402  （有 `if __name__` 保护，导入不跑 main）

OUTD = rs.OUTD

# ---------------------------------------------------------------------------
# 计数器注入：锚点 = `RadiusSmallDirect` 的**唯一调用点**（薄路径路由器）
# ---------------------------------------------------------------------------
SL_ANCHOR = 'if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
SL_PATCH = ('{ const bool us2_r = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'
            '\n        ++g_us2_call;'
            '\n        if (us2_r) { ++g_us2_ok; g_us2_q += (long long)(qs1 - qs0); return; } }')
rs.DECL = rs.DECL + ('\nstatic long long g_us2_call = 0;\nstatic long long g_us2_ok = 0;\n'
                     'static long long g_us2_q = 0;\n')
rs.DRVFIX = list(rs.DRVFIX) + [
    ('cvi=%lld\\n"', 'cvi=%lld slcall=%lld slok=%lld slq=%lld\\n"'),
    ('(long long)g_n_cvi);', '(long long)g_n_cvi, g_us2_call, g_us2_ok, g_us2_q);'),
    # ===== 关键修正（本 harness 存在的理由）=====
    # 冻结驱动（`build/research/2dtile/drv.cpp`）调的是 `RadiusRunRange<DD, FP16>(a)`，
    # 而 `RadiusRunRange` 的第 3 个模板参 `SMALL_US` **默认 false**，薄路径写在
    #   `if constexpr (SMALL_US) { if (RadiusSmallDirect<...>(...)) return; }`   ← 父包 L3496-3498
    # 里 ⇒ **默认实例化的那个 TU 根本没有这行代码**（编译期剔除，实测 `call=0`）。
    # 判题机走的是 `KernelRadius<DT_X, SMALL_US=1>::Process()`（host L64-65：
    #   `wide_axis = (n >= 8192) || (m*k >= 65536)`，`SMALL_US = wide_axis ? 0 : 1`）
    # ⇒ **µs 四格恒 SMALL_US=1**。
    # ⇒ 不改驱动的「五门全绿」对薄路径 = **零覆盖**，连"n 超限"都不是，是**路径不存在**。
    # 下面这条 **INJ（core 侧）** 把那个 `if constexpr (SMALL_US)` 换成无条件块 ⇒ 判题同款语义。
]
SL_ANCHOR = ('if constexpr (SMALL_US) {\n'
             '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
SL_PATCH = ('{   // [uslean32 harness] 判题机 µs 四格 = SMALL_US=1 ⇒ 无条件尝试薄路径\n'
            '        const bool us2_r = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
            '        ++g_us2_call;\n'
            '        if (us2_r) { ++g_us2_ok; g_us2_q += (long long)(qs1 - qs0); return; }')
rs.INJ = list(rs.INJ) + [(SL_ANCHOR, SL_PATCH)]
rs.ab.CASE = os.path.join(OUTD, '_case_us2_%d.txt' % os.getpid())


def matrix(only=None, quick=False, dens=False, seedsw=False):
    """(name, n, m, d, k, r, dtype, ign, same, half, bx, by) —— 与 run_suite.CASES 同构。"""
    out = []
    Ns = (64, 128, 200, 2048) if quick else (64, 128, 200, 512, 1024, 2048)
    Ms = (20, 42, 75)
    Ks = (8, 32) if quick else (8, 32)
    for n in Ns:
        for m in Ms:
            for d in (2, 3):
                for k in Ks:
                    tag = 'n%d-m%d-d%dk%d' % (n, m, d, k)
                    if only and only not in tag:
                        continue
                    out.append(('sp-' + tag, n, m, d, k, 6.0, 'f32', 0, False, 400, 1, 1))
    extra = [
        ('full-n128', 128, 75, 3, 8, 2.0, 'f16', 0, False, 4, 1, 1),
        ('full-n200', 200, 42, 2, 8, 2.0, 'f32', 0, False, 4, 1, 1),
        ('full-n512', 512, 75, 3, 32, 2.0, 'f32', 0, False, 4, 1, 1),
        ('ign-n128', 128, 128, 3, 8, 6.0, 'f32', 1, True, 400, 1, 1),
        ('ign-n200', 200, 200, 2, 32, 6.0, 'f16', 1, True, 400, 1, 1),
        ('f16-n128', 128, 75, 3, 32, 6.0, 'f16', 0, False, 400, 1, 1),
        ('f16-n512', 512, 42, 2, 8, 6.0, 'f16', 0, False, 400, 1, 1),
        ('f16-n2048', 2048, 75, 3, 32, 6.0, 'f16', 0, False, 400, 1, 1),
        ('f16-n1024', 1024, 75, 3, 8, 6.0, 'f16', 0, False, 400, 1, 1),
        ('r0-n128', 128, 75, 3, 32, 0.0, 'f32', 0, False, 400, 1, 1),
        ('edge-n64', 64, 20, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1),
        ('edge-n65', 65, 42, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1),
        ('edge-n2048', 2048, 20, 2, 32, 6.0, 'f32', 0, False, 400, 1, 1),
        ('edge-m1', 200, 1, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1),
        ('k64-n128', 128, 75, 3, 64, 6.0, 'f32', 0, False, 400, 1, 1),
        ('k64-n512', 512, 42, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1),
        # ===== `n > 2048` 档：薄路径闸（父包 L2330）会**拒绝** ⇒ 落到厚路径 =====
        # 这一档是给 `v2433-bd8probe` 的 WA 定位用的：
        #   c1 若 `n > 2048`，`bn=8` 时走的**不是** `RadiusSmallDirect`，而是
        #   `RadiusQueryCells` / `RadiusGridScan`（它们在 `bn` 小时是否有容量洞，本地可判）。
        ('bound-n2049', 2049, 20, 2, 8, 6.0, 'f32', 0, False, 400, 1, 1),
        ('bound-n4096', 4096, 20, 2, 8, 6.0, 'f32', 0, False, 400, 1, 1),
        # ===== 多批（`bx>1` / `by>1`）= **c2 / c8 的形状类** =====
        # 薄路径闸是 `!((!a.seg) || (a.bx == 1) || segA)`；`segA` 只在 `DD==2 ∧ !FP16 ∧ kk<64` 成立
        # ⇒ **c2 那类形状能不能进薄路径，跟单批完全不是一回事**，而此前 88 例全是单批。
        ('seg-n128-bx3', 128, 60, 2, 8, 6.0, 'f32', 0, False, 400, 3, 1),
        ('seg-n128-bx3k32', 128, 60, 2, 32, 6.0, 'f32', 0, False, 400, 3, 1),
        ('seg-n200-bx2d3', 200, 42, 3, 8, 6.0, 'f32', 0, False, 400, 2, 1),
        ('seg-n128-by3', 128, 60, 2, 8, 6.0, 'f32', 0, False, 400, 1, 3),
        ('seg-n128-bx4f16', 128, 60, 2, 8, 6.0, 'f16', 0, False, 400, 4, 1),
        ('seg-n512-bx2', 512, 40, 2, 64, 6.0, 'f32', 0, False, 400, 2, 1),
        ('seg-n128-bx3ign', 128, 128, 2, 8, 6.0, 'f32', 1, True, 400, 3, 1),
        ('big-n4096', 4096, 75, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1),
        ('big-n8192', 8192, 75, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1),
        ('big-n8192k64', 8192, 75, 3, 64, 6.0, 'f32', 0, False, 400, 1, 1),
        ('big-n8192f16', 8192, 77, 2, 8, 6.0, 'f16', 0, False, 400, 1, 1),
        ('big-n4096m28', 4096, 28, 2, 8, 6.0, 'f32', 0, False, 400, 1, 1),
    # [c5csr] 新增：唯一能打开 RadiusGlobalCSR<3,true> 的用例
    #   m=1515 >= 512 且 n=8192 >= 4096 且 m*k=96960 >= 65536 ⇒ SMALL_US=0, USE_CSR=1
    #   r=42.5 / half=400 ⇒ r/L=0.0531（= 判题 c5 的比值）；c=800/9=88.9 ⇒ 2r/c=0.956 < 1 ⇒ v=8
    ('c5v8-a', 8192, 1515, 3, 64, 42.5, 'f16', 0, False, 400, 1, 1),
    ]
    for t in extra:
        if only and only not in t[0]:
            continue
        out.append(t)
    # `--dens`：只做**密度扫描**（同 `n=128, m=75, D=3, k=8, fp16`，只改云尺度 `half` 与 `r`）
    #   目的：判定 `v2149` 在 `bn≥19` 上的多写命中是「fp16 稠密并列」导致，还是与密度无关。
    # `--seedsw`：**同形状换种子**（名字驱动种子 ⇒ 只改名字即可换随机云）。
    #   目的：判定 `full-n128` 在 `bn>=19` 上的多写命中是「某一发随机云特有」还是「普遍」，
    #   以及它是不是**父包也有的精度边**（fp16 距离恰落在 `r` 上 ⇒ 严格 `<` 与 `<=` 分叉）。
    if seedsw:
        for sd in range(1, 17):
            nm = 'seed-k%02d' % sd
            if only and only not in nm:
                continue
            out.append((nm, 128, 75, 3, 8, 2.0, 'f16', 0, False, 4, 1, 1))
    if dens:
        for hf in (4, 20, 60, 140, 400):
            for rr in (1.0, 2.0):
                nm = 'dens-h%d-r%.1f' % (hf, rr)
                if only and only not in nm:
                    continue
                out.append((nm, 128, 75, 3, 8, rr, 'f16', 0, False, hf, 1, 1))
    return out


def partition(m, bn):
    seg = [(m * b // bn, m * (b + 1) // bn) for b in range(bn)]
    ok = seg[0][0] == 0 and seg[-1][1] == m and all(
        seg[i][1] == seg[i + 1][0] for i in range(bn - 1))
    return seg, ok


def parse_out(raw):
    toks = raw.split()
    E = int(toks[0])
    return np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, E)


def main(argv):
    if len(argv) < 2 or argv[1].startswith('-'):
        raise SystemExit('用法: python -B build/uslean2/harness_uslean32.py <包名> '
                         '[--bns=1,8,20,40] [--only=子串] [--quick]')
    pkg = argv[1]
    bns = [1, 8, 20, 40]
    only = None
    quick = '--quick' in argv
    thinbig = '--thinbig' in argv
    DENS = '--dens' in argv
    SEEDSW = '--seedsw' in argv
    for a in argv[2:]:
        if a.startswith('--bns='):
            bns = [int(x) for x in a.split('=', 1)[1].split(',') if x]
        elif a.startswith('--only='):
            only = a.split('=', 1)[1]
    if thinbig:
        # `--thinbig`：**反证用**，不是候选包。把薄路径闸里的 `n > 2048` 放宽到 `n > 8192`，
        # 只改内存里的 TU 文本 ⇒ 用它回答「那条 2048 是**结构容量**还是**保守选择**」：
        #   若 n ∈ {4096,8192} 放宽后 golden 仍逐字节全对 ⇒ 2048 是选择，可发"放宽档"包；
        #   若 DIFF/CRASH ⇒ 2048 是结构下界，方向关闭。
        assert ab.SIM.extract_core(os.path.join(
            ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')).count('n > 2048') == 1
        rs.INJ = list(rs.INJ) + [('n > 2048', 'n > 8192')]
        print('[--thinbig] 已把薄路径闸 `n > 2048` 放宽到 `n > 8192`（只改内存 TU）')
    pdir = os.path.join(ROOT, 'ops', 'radius', pkg)
    if not os.path.isdir(pdir):
        raise SystemExit('包不存在: ops/radius/%s' % pkg)
    os.makedirs(OUTD, exist_ok=True)

    cases = matrix(only, quick, dens=DENS, seedsw=SEEDSW)
    print('=' * 126)
    print('[uslean32][harness] %s —— 薄路径档 n∈{64..2048}：golden 整表 + 逐核 ok=B/B + 内核实测 Σnq' % pkg)
    print('  用例 %d × bn %s = %d 次跑（golden = tools/radius_ref.py 朴素全量扫）'
          % (len(cases), bns, len(cases) * len(bns)))
    print('=' * 126)

    exe, cdt = rs.build_exe(pkg, '_us2')
    print('编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))

    npass = nfail = 0
    bad = []
    tot = 0.0
    t_all = time.monotonic()
    for spec in cases:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by = spec
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          same=bool(same), bx=bx, by=by, half=hf)
        c = case[1]
        gold = ab.REF.golden(c, rs.cell_name(c))
        for bn in bns:
            out = os.path.join(OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
            t0 = time.monotonic()
            raw, err = ab.run(exe, c, out, bn)
            tot += time.monotonic() - t0
            seg, cov = partition(m, bn)
            if raw is None:
                print('%-22s b%-2d CRASH %s' % (name, bn, (err or '')[-150:]))
                nfail += 1
                bad.append((name, bn, 'CRASH', (err or '')[-150:]))
                continue
            got = parse_out(raw)
            st = rs.parse_all(err)
            slcall, slok, slq = st.get('slcall', 0), st.get('slok', 0), st.get('slq', 0)
            shape_ok = got.shape == gold.shape
            nb = int((got != gold).sum()) if shape_ok else -1
            okb = 0
            emptyb = 0
            firstbad = ''
            for b, (q0, q1) in enumerate(seg):
                if q1 <= q0:
                    emptyb += 1
                    continue
                sl = slice(q0 * k, q1 * k)
                if shape_ok and np.array_equal(got[:, sl], gold[:, sl]):
                    okb += 1
                elif not firstbad:
                    i = np.argwhere(got[:, sl] != gold[:, sl]) if shape_ok else np.zeros((0, 2))
                    if len(i):
                        p = int(i[0][1]) + q0 * k
                        rr = int(i[0][0])
                        firstbad = 'q%d[s%d] got(%d,%d) gold(%d,%d)' % (
                            p // k, p % k, got[0, p], got[1, p], gold[0, p], gold[1, p])
            live = bn - emptyb
            # 多批（`bx>1`/`by>1`）用例：核是按 **batch** 切的，`partition(m,bn)` 不再是判据
            # ⇒ 只判整表（漏写/重复写/跨批串写都会让整表不等）。
            if name.startswith('seg-'):
                okb = live if (shape_ok and nb == 0) else 0
            sq_ok = (slq == m) if slok else None            # 只有薄路径被接受时才有意义
            good = shape_ok and nb == 0 and cov and okb == live
            # Σnq 只在「薄路径真的接了这一格」时作硬判据
            if good and slok and not sq_ok:
                good = False
                firstbad = firstbad or 'Σnq=%d != m=%d' % (slq, m)
            npass += 1 if good else 0
            nfail += 0 if good else 1
            print('%-22s b%-2d %-4s ok=%2d/%2d 空核%2d cov=%-5s tok=%-4s 薄路:call=%-3d ok=%-3d Σnq=%d/%d %s %4.0f ms%s' % (
                name, bn, 'PASS' if good else 'FAIL', okb, live, emptyb,
                'OK' if cov else 'GAP', 'OK' if nb == 0 else str(nb),
                slcall, slok, slq, m,
                '==m' if sq_ok else ('--' if sq_ok is None else '!=m'),
                (time.monotonic() - t0) * 1e3,
                ('  <-- ' + firstbad) if firstbad else ''))
            if not good:
                bad.append((name, bn, 'DIFF', firstbad or 'shape=%s cov=%s' % (shape_ok, cov)))
    print('-' * 126)
    print('用例 %d/%d PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 %.1f s'
          % (npass, npass + nfail, tot))
    thin = sum(1 for _ in range(0))            # 占位，明细见上表
    del thin
    for b in bad[:14]:
        print('  └ %-22s b%-2d %s %s' % b)
    for f in os.listdir(OUTD):
        try:
            os.remove(os.path.join(OUTD, f))
        except OSError:
            pass
    print('RESULT: %s  （%.1f s）' % ('PASS' if nfail == 0 else 'FAIL', time.monotonic() - t_all))
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
