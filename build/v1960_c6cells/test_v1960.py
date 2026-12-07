# -*- coding: utf-8 -*-
"""v1960-c6-cells 专用门禁：`c6` 档（`D=2 / fp32 / !seg / k<=32 / k%8!=0`）新增臂的语义 + 覆盖率 + 每核读数。

## 为什么必须另建这个脚本（不是"多跑一遍 _suite_vec"）
`build/_suite_vec.py` 的 29 个用例里 **k 只取 {4,8,16,32,64,128}**，即**全是 8 的倍数**；
而本包新臂的门是 `k % 8 != 0`（这正是 c6 被判题 `RadiusGridScan(NB=512)` 暴力扫描吃掉的原因）。
⇒ 现有门禁对新臂的**触发次数实测为 0**，那种"29/29 全绿"是零证据（AGENTS.md §8.5、§9 第 ⑳ 条）。

## 三列，解决"分支到底跑没跑"这个老坑
同一个内核源码，三种**文本级**变体（不改包内任何字节，只在内存里替换后编译）：
  · `on`  = 原样（新臂开）
  · `off` = 把新臂的调用行删掉        ⇒ 该形状回落到本包既有的 `RadiusGridScan` / 标量链
  · `mut` = 在新臂的"逐查询写回"循环首行插一句 `continue;` ⇒ **新臂照旧做完全部 DMA/过滤，
            但一个槽都不写**（输出保持 drv 的 777 未写哨兵）
判据：
  1. `on` 与 `off` **逐 token 全等**           ⇒ 新臂与既有臂**语义等价**（0 mismatch 才是 PASS）；
  2. `on` 与 `mut` **不**全等                  ⇒ 新臂**真的在写**（写入值进了输出），不是被静默旁路；
  3. 逐核 `ok`：`on` 与 `mut` 在该核的槽区间内**有差异** ⇒ 该核整段由新臂写完（ok=1）；
     无差异 ⇒ 该核回落到旧路（ok=0，例如 `cnt > kPack` 的 fail-closed，或门没进）。
     ⚠️ 一个核如果中途 `cnt > kPack` 而 `return false`，前半段写入已被旧路幂等覆盖 ⇒ 记 ok=0。
     AGENTS.md §9 第 ⑳ 条要求"任何分区/每核工作量相关的分支必须报每核 ok 计数 + Σnq == m"。
  4. `bn=40`（判题拓扑）与 `bn=1` 都要跑；`Σnq == m` 由 `q0 = m*bid/bn` 的构造保证，脚本里校验。

## 附带的两个读数（判题机上读不到，这里是**测试侧复算**，不是内核内计数）
  · 逐核命中数：直接数输出里非 `(-1,-1)` 的槽（`bn=40`）；
  · 局部格候选压缩比：用 numpy 复算新臂的 `6×6` 分格与盒过滤（同一套 `lo/step/round/clamp/盒 + r + 余量`），
    给出"每查询候选点数 / n"。这不是内核自报的数，**只用来判断 `kPack=1024` 的容量闸离险情有多远**。

用法： python -X utf8 -B build/v1960_c6cells/test_v1960.py [--quick]
"""
import importlib.util
import io
import os
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v1960-c6-cells'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
QUICK = '--quick' in sys.argv

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

_spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

os.makedirs(OUTD, exist_ok=True)
# ab2dt 的用例文件是单一共享路径 ⇒ 按 PID 分文件（并行跑两个包会互相盖写，见 _suite_vec L45-48）
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---- 三种文本变体的替换锚点（都在新臂内部，锚点唯一性在 build() 里 assert） ----
ARM_CALL = '        if (RadiusQueryCellsLocal<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
ARM_LOOP = '                for (int32_t tq = 0; tq < nqc; ++tq) {'


def build(core, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/v1960_c6cells/test_v1960.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


def variants():
    core = ab.SIM.extract_core(KERNEL)
    assert core.count(ARM_CALL) == 1, 'ARM_CALL 锚点不唯一（被改动过？）'
    assert core.count(ARM_LOOP) == 1, 'ARM_LOOP 锚点不唯一（被改动过？）'
    on = core
    off = core.replace(ARM_CALL, '        // [test] v1960 新臂：本列关闭', 1)
    mut = core.replace(
        ARM_LOOP,
        ARM_LOOP + '\n                    if (tq >= 0) { continue; }  // [test] mut：只做筛选、不写回', 1)
    return on, off, mut


def toks(raw):
    return raw.split() if raw is not None else []


def diff_count(a, b):
    if a is None or b is None:
        return -1
    ta, tb = toks(a), toks(b)
    if len(ta) != len(tb):
        return abs(len(ta) - len(tb)) + 1
    return sum(1 for x, y in zip(ta, tb) if x != y)


def parse_out(raw):
    """drv 的落盘格式：第 1 行 E，第 2 行 = o0 的 E 个 int64，第 3 行 = o1。"""
    ln = raw.decode('utf-8').split('\n')
    E = int(ln[0])
    o0 = np.array(ln[1].split(), dtype=np.int64)
    o1 = np.array(ln[2].split(), dtype=np.int64)
    assert o0.size == E and o1.size == E, 'E=%d o0=%d o1=%d' % (E, o0.size, o1.size)
    return o0, o1


def per_core(m, k, bn):
    """与 drv/host 同一套分段：q0 = m*bid/bn（AGENTS §4）⇒ 这里只复算，不参与内核。"""
    return [(m * b // bn, m * (b + 1) // bn) for b in range(bn)]


def core_ok(on_raw, mut_raw, m, k, bn):
    """逐核判定"该核整段由新臂写完"：在它自己的查询槽区间里，on 与 mut 有差异 ⇒ ok=1。"""
    o0, o1 = parse_out(on_raw)
    n0, n1 = parse_out(mut_raw)
    res = []
    for (q0, q1) in per_core(m, k, bn):
        s0, s1 = q0 * k, q1 * k
        same = bool(np.array_equal(n0[s0:s1], o0[s0:s1]) and np.array_equal(n1[s0:s1], o1[s0:s1]))
        res.append(0 if same else 1)
    return res


def core_hits(raw, m, k, bn):
    o0, o1 = parse_out(raw)
    res = []
    for (q0, q1) in per_core(m, k, bn):
        s0, s1 = q0 * k, q1 * k
        hit = np.count_nonzero(o0[s0:s1] != -1)
        res.append(int(hit))
    return res


# ---------------------------------------------------------------- 测试侧复算：6x6 局部格候选压缩比
def replica(case, r, bn, k, m):
    """复算新臂的格划分与盒过滤，返回 (每核候选/n 均值, 每核最大候选数, 是否超 kPack)。

    与内核逐句对应：lo/hi = 本块 bbox（非有限坐标按 0 处理）；step = (hi-lo)/6；
    t = clamp(round((y-lo)/step), 0, 5)（魔数 2^23 + 往返 + clamp）；cell = ty*6 + tx；
    盒 = 格切点（首末格贴 bbox）± r ± 余量 mg = step*1e-3 + (|b0|+|b1|)*1e-6 + 1e-30。
    """
    x = np.asarray(case.x, dtype=np.float32)
    y = np.asarray(case.y, dtype=np.float32)
    n = x.shape[0]
    r2 = np.float32(r) * np.float32(r)
    out = []
    for (q0, q1) in per_core(m, k, bn):
        yy = y[q0:q1].astype(np.float64)
        yy[~np.isfinite(yy)] = 0.0
        lo = yy.min(0)
        hi = yy.max(0)
        step = (hi - lo) / 6.0
        for d in range(2):
            if not (step[d] > 0.0) or not (step[d] <= 3.0e38):
                step[d] = 1.0
                hi[d] = lo[d] + 6.0
        t = np.clip(np.rint((yy - lo) / step), 0.0, 5.0)          # round-to-nearest（魔数往返）
        cell = (t[:, 1] * 6.0 + t[:, 0]).astype(np.int64)
        xd = x.astype(np.float64)
        cnts = np.zeros(yy.shape[0], dtype=np.int64)
        for c in range(36):
            sel = np.nonzero(cell == c)[0]
            if sel.size == 0:
                continue
            clo = np.empty(2)
            chi = np.empty(2)
            for d in range(2):
                cid = (c % 6) if d == 0 else (c // 6)
                b0 = lo[d] + (float(cid) - 0.5) * step[d]
                b1 = lo[d] + (float(cid) + 0.5) * step[d]
                if cid == 0:
                    b0 = lo[d]
                if cid == 5:
                    b1 = hi[d]
                mg = step[d] * 1.0e-3 + (abs(b0) + abs(b1)) * 1.0e-6 + 1.0e-30
                clo[d] = b0 - r - mg
                chi[d] = b1 + r + mg
            v = np.maximum(xd, clo) - np.minimum(xd, chi)          # 到盒的距离（分量为 0 就在盒内）
            d2 = (v * v).sum(1)
            cnt = int(np.count_nonzero(d2 <= float(r2)))
            cnts[sel] = cnt
        out.append((float(cnts.mean()) / n, int(cnts.max()), bool(cnts.max() > 1024)))
    return out


# ---------------------------------------------------------------- 用例矩阵
# c6 真形状：D=2 / fp32 / !seg / n∈[4096,8192) / m≥12288 / k≤32 ∧ k%8!=0 / ignSame=0
F = 'f32'
CASES = [
    # ---- k 扫：k%8!=0 的六格必须进新臂；k=16/32 是**反例对照**（门拒，arm 必须为 0 次） ----
    ('k1-n4096-m12288',    4096, 12288, 2, 1,  0.5, 40, F, False),
    ('k4-n4096-m12288',    4096, 12288, 2, 4,  0.5, 40, F, False),
    ('k10-n4096-m12288',   4096, 12288, 2, 10, 0.5, 40, F, False),
    ('k12-n4096-m12288',   4096, 12288, 2, 12, 0.5, 40, F, False),
    ('k20-n4096-m12288',   4096, 12288, 2, 20, 0.5, 40, F, False),
    ('k30-n4096-m12288',   4096, 12288, 2, 30, 0.5, 40, F, False),
    ('k16-n4096-m12288',   4096, 12288, 2, 16, 0.5, 40, F, False),   # 反例：k%8==0
    ('k32-n4096-m12288',   4096, 12288, 2, 32, 0.5, 40, F, False),   # 反例：k%8==0
    # ---- n 扫（含上界 8192 = 常驻容量顶格） ----
    ('n2048-k10-m12288',   2048, 12288, 2, 10, 0.5, 40, F, False),
    ('n6000-k10-m12288',   6000, 12288, 2, 10, 0.5, 40, F, False),
    ('n8192-k10-m12288',   8192, 12288, 2, 10, 0.5, 40, F, False),
    # ---- m 扫（每核 nq 从 25 到 500；查询块 2048 的分块在这几档里都只有 1 块） ----
    ('m1024-k10-n4096',    4096, 1024,  2, 10, 0.5, 40, F, False),
    ('m20000-k10-n4096',   4096, 20000, 2, 10, 0.5, 40, F, False),
    # ---- 三密度（AGENTS §0.0 硬性要求 r ∈ {0.1, 0.126, 2.0}）----
    ('r0.1-n8192-m12288',  8192, 12288, 2, 10, 0.1,  400, F, False),
    ('r0.126-n8192-m12288', 8192, 12288, 2, 10, 0.126, 400, F, False),
    ('r2.0-n8192-m12288',  8192, 12288, 2, 10, 2.0,  400, F, False),
    # ---- 容量闸：half=10 + r=2.0 ⇒ 单格候选数冲过 kPack=1024 ⇒ 必须 fail-closed 且输出仍全等 ----
    #   期望列 `skip`：这一格**故意**让候选数爆容量，要证的是"爆了也逐字节等价、且整核回退"。
    ('ovf-r2.0-half10',    8192, 4096,  2, 10, 2.0,  10,  F, False, 'skip'),
    # ---- 门必须拒的格（fp16 / D=3）：arm 触发次数必须为 0 ----
    ('neg-d3-k10',         4096, 12288, 3, 10, 0.5, 40, F, False),
    ('neg-f16-k10',        4096, 12288, 2, 10, 0.5, 40, 'f16', False),
]


def main():
    print('=' * 118)
    print('[v1960] c6 档新臂专用门禁：语义等价（on==off）＋ 覆盖率（on!=mut）＋ 逐核 ok/hits/候选压缩比')
    print('  内核：%s' % os.path.relpath(KERNEL, ROOT))
    print('=' * 118)
    core = ab.SIM.extract_core(KERNEL)
    on_c, off_c, mut_c = variants()
    ex_on = build(on_c, 'on')
    ex_off = build(off_c, 'off')
    ex_mut = build(mut_c, 'mut')

    # bn=40 是判题拓扑（AGENTS §9 第 ⑳ 条）；bn=1 是既有的逐查询单一分区。
    plan = []
    for spec in CASES:
        name, n, m, d, k, r, half, dt, ign = spec[:9]
        exp = spec[9] if len(spec) > 9 else 'auto'
        bns = [1, 40]
        if QUICK and n * m > 60_000_000:
            bns = [1]
        plan.append((name, n, m, d, k, r, half, dt, ign, bns, exp))

    bad = 0
    rows = []
    print('')
    print('  %-22s %6s %6s %3s %5s %5s %3s  %-8s %-6s %-5s %-15s %-7s %s'
          % ('case', 'n', 'm', 'k', 'r', 'half', 'bn', 'on==off', 'arm', 'cores', 'hits(min/avg/max)', 'cand%', 'ovf'))
    for (name, n, m, d, k, r, half, dt, ign, bns, exp) in plan:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, case = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, half=half)
        gate_ok = (d == 2 and dt == 'f32' and (k % 8) != 0 and 1024 <= n <= 8192 and 1 <= k <= 32)
        for bn in bns:
            # nq ≥ 64 是内核里的**摊销闸**（36 格 × 全点扫一遍与查询条数无关，nq 太小就亏）
            nq_min = min(q1 - q0 for (q0, q1) in per_core(m, k, bn))
            arm_expect = (gate_ok and nq_min >= 64) if exp == 'auto' else (exp == 'ran')
            o_on = os.path.join(OUTD, '%s.%s.bn%d.on.txt' % (PKG, name, bn))
            o_off = os.path.join(OUTD, '%s.%s.bn%d.off.txt' % (PKG, name, bn))
            o_mut = os.path.join(OUTD, '%s.%s.bn%d.mut.txt' % (PKG, name, bn))
            r_on, e_on = ab.run(ex_on, case, o_on, bn)
            r_off, e_off = ab.run(ex_off, case, o_off, bn)
            r_mut, e_mut = ab.run(ex_mut, case, o_mut, bn)
            if r_on is None or r_off is None or r_mut is None:
                print('  %-22s bn=%d 运行失败 on=%s off=%s mut=%s' % (name, bn, e_on, e_off, e_mut))
                bad += 1
                continue
            n_diff = diff_count(r_on, r_off)
            n_arm = diff_count(r_on, r_mut)
            oks = core_ok(r_on, r_mut, m, k, bn)
            hits = core_hits(r_on, m, k, bn)
            if d == 2:
                rep = replica(case, r, bn, k, m)
                cand = 100.0 * float(np.mean([c for (c, _mx, _o) in rep]))
                ovf = any(o for (_c, _mx, o) in rep)
            else:
                rep = None            # D≠2 时新臂恒不进（门是 DD==2），复算无意义
                cand = -1.0
                ovf = False
            # Σnq == m 校验（分段构造本身的体检）
            tot = sum(q1 - q0 for (q0, q1) in per_core(m, k, bn))
            sem_ok = (n_diff == 0)
            arm_ran = (n_arm > 0)
            cov_ok = (arm_ran == arm_expect)
            if not sem_ok:
                bad += 1
            if not cov_ok:
                bad += 1
            if tot != m:
                bad += 1
            rows.append((name, bn, sem_ok, arm_ran, arm_expect, sum(oks), len(oks),
                         min(hits), float(np.mean(hits)), max(hits), cand, ovf, tot == m))
            print('  %-22s %6d %6d %3d %5.3f %5d %3d  %-8s %-6s %-5s %-15s %6.2f%%  %s'
                  % (name, n, m, k, r, half, bn,
                     'OK' if sem_ok else ('DIFF %d' % n_diff),
                     ('ran' if arm_ran else 'skip') + ('' if cov_ok else '!EXPECTED'),
                     '%d/%d' % (sum(oks), len(oks)),
                     '%d/%.1f/%d' % (min(hits), float(np.mean(hits)), max(hits)),
                     cand, 'YES' if ovf else '-'))
            if not cov_ok:
                print('        ^ 覆盖率与门判据不符：arm_expect=%s 实测=%s（k%%8=%d, d=%d, %s, n=%d）'
                      % (arm_expect, arm_ran, k % 8, d, dt, n))

    # ---- 逐核明细（只打两格代表：c6 正形状 + 三密度最稠的一格） ----
    for want in ('k10-n4096-m12288', 'r2.0-n8192-m12288'):
        for (name, bn, sem_ok, arm_ran, arm_expect, nok, nc, hmin, havg, hmax, cand, ovf, sumok) in rows:
            if name != want or bn != 40:
                continue
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            n, m, k, r, half = [(c[1], c[2], c[4], c[5], c[6]) for c in CASES if c[0] == name][0]
            _nm, case = ab.case_of(name, n, m, 2, k, r, dtype=F, seed=seed, half=half)
            r_on = ab.run(ex_on, case, os.path.join(OUTD, '_detail.txt'), bn)[0]
            oks = core_ok(r_on, ab.run(ex_mut, case, os.path.join(OUTD, '_detail_m.txt'), bn)[0], m, k, bn)
            hits = core_hits(r_on, m, k, bn)
            rep = replica(case, r, bn, k, m)
            print('')
            print('  ── 逐核明细 %s (bn=%d, Σnq=%d) ──' % (name, bn, m))
            print('    %-24s %s' % ('ok(0/1)', ' '.join(str(x) for x in oks)))
            print('    %-24s %s' % ('hits', ' '.join(str(x) for x in hits)))
            print('    %-24s %s' % ('cand%',
                                    ' '.join('%.1f' % (100.0 * c) for (c, _mx, _o) in rep)))
            print('    %-24s %s' % ('candMax(>1024⇒fail)',
                                    ' '.join(str(mx) for (_c, mx, _o) in rep)))

    n_fail = sum(1 for r in rows if not r[2])
    n_cov = sum(1 for r in rows if r[3])
    print('')
    print('汇总：%d 个 (case,bn) 组合；语义不一致 %d；新臂实际触发 %d 组；'
          '扫描过的核数 %d（其中 ok=1 %d）' % (len(rows), n_fail, n_cov,
                                              sum(r[6] for r in rows), sum(r[5] for r in rows)))
    print('边界（老实说）：本脚本证明的是「新臂与既有臂在窗口全放开的几何下逐字节等价」＋「新臂确实在写」＋'
          '「每核覆盖情况」；')
    print('  它**不**覆盖 `Process()` 慢路的按核窗口裁剪（drv 桩把 a0/b0 传成 0/INT64_MAX，见本包 NOTES §7），'
          '也不给 µs。')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL  (%d 项)' % bad))
    return 0 if bad == 0 else 1


sys.exit(main())
