# -*- coding: utf-8 -*-
"""vecseg 骨架的语义对拍（纯 CPU，不发炮、不碰待提交包）

三列 oracle，互相独立：
  K 列 = 出厂标量实现（ops/radius/v325-multiplex/op_kernel/radius.cpp 的 CORE 段原样抽出）
  V 列 = build/research/vecseg/vecseg_core.h（本目录骨架，经 build/vec_shim.h 桩）
  R 列 = tools/radius_ref.py（冻结的 numpy 参考实现，用**格的拼接**表达三段写序）

对拍组（每个 case × 每个 oracle = 一组）：
  G1  K(bhead=0)  == V(MODE_WRAP)       —— 每个 j 恰好测一次的那一档
  G2  K(bhead=1)  == V(MODE_BHEAD)      —— 出厂写序 B ++ A ++ B ++ C
  G3  K(probe=1)  == V(MODE_PROBE)      —— v313 三区
  G4  R(拼接)     == V(MODE_BHEAD)      —— 只有 R 能表达的形状
  G5  R(拼接)     == V(MODE_PROBE)      —— 同上，仅 ign=0
  G6  R(wrap 格)  == V(MODE_WRAP)
  G7  R(full 格)  == V(MODE_BHEAD) 的单批/钳末批形（bx=1 且 by>1）
另记一条**非门禁**读数：K(bhead=1) 与 K 的 V(MODE_BHEAD_NODUP) 有多少格不同
——用来量"出厂实现真的会写出重复点"这件事，而不是拿它当判据。
"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
SIM_EXE = os.path.join(HERE, '_sim.exe')
TU = os.path.join(HERE, '_sim_tu.cpp')
CASE = os.path.join(HERE, '_case.txt')
OUT = os.path.join(HERE, '_out.txt')


# ---------------------------------------------------------------- 装配 + 编译
def compose_tu():
    core = SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex',
                                         'op_kernel', 'radius.cpp'))
    with io.open(os.path.join(ROOT, 'build', 'vec_shim.h'), 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(os.path.join(HERE, 'vecseg_core.h'), 'r', encoding='utf-8') as f:
        seg = f.read()
    with io.open(os.path.join(HERE, 'vecseg_sim_driver.cpp'), 'r', encoding='utf-8') as f:
        drv = f.read()
    # 驱动自己 include 了 vec_shim.h；这里改成把桩整段内联在前面（桩没有 include guard）
    drv = '\n'.join(l for l in drv.split('\n') if 'vec_shim.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/research/vecseg/xcheck.py）',
        SIM.PRELUDE,
        SIM.HELPER,
        SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '// 桩口径：桩的 WholeReduceMax 每次 repeat 只写 1 个 float（dstRepStride=1 ⇒ 8 个一格）',
        '#define SEGVEC_GATE_STRIDE 8',
        core,
        seg,
        drv,
    ]
    with io.open(TU, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))


def build():
    compose_tu()
    cmd = [GXX, '-O2', '-std=c++17', '-w', '-o', SIM_EXE, TU]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write(p.stdout or '')
        sys.stderr.write(p.stderr or '')
        raise SystemExit('编译失败')
    return p


# ---------------------------------------------------------------- 造用例
def mk_case(name, n, m, d, k, r, ign, dtype, px, py, seed, ref=True):
    rng = np.random.default_rng(seed)
    # 0.5 网格 ⇒ 命中距离落在 r2 的**精确边界**上（测 <= 与 <），且大量并列（测 first-K 扫描序）
    gx = (rng.integers(-8, 9, size=(n, d)) * 0.5).astype(np.float32)
    gy = (rng.integers(-8, 9, size=(m, d)) * 0.5).astype(np.float32)
    if dtype == 'f16':
        gx = REF._quantize_f16(gx)
        gy = REF._quantize_f16(gy)
    case = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, case, ref)


def case_list():
    L = []
    a = L.append
    # ---- 多批 bx==by（seg 打开、无越界查询）----
    a(mk_case('mb-d2-f32-k4-ign1', 120, 12, 2, 4, 1.2, True, 'f32',
              [0, 40, 80, 120], [0, 4, 8, 12], 1))
    a(mk_case('mb-d3-f32-k8-ign0', 120, 12, 3, 8, 1.7, False, 'f32',
              [0, 40, 80, 120], [0, 4, 8, 12], 2))
    a(mk_case('mb-d3-f16-k8-ign1', 120, 12, 3, 8, 1.7, True, 'f16',
              [0, 40, 80, 120], [0, 4, 8, 12], 3))
    a(mk_case('mb-d2-f16-k64', 120, 12, 2, 64, 2.2, False, 'f16',
              [0, 40, 80, 120], [0, 4, 8, 12], 4))
    a(mk_case('mb-d2-f32-k64-ign1', 120, 11, 2, 64, 2.2, True, 'f32',
              [0, 40, 80, 120], [0, 4, 7, 11], 5))
    a(mk_case('mb-d3-f32-k32-empty-batch', 120, 12, 3, 32, 1.2, False, 'f32',
              [0, 0, 40, 40, 120], [0, 0, 4, 4, 12], 6))
    a(mk_case('mb-d2-f32-k4-r0', 120, 12, 2, 4, 0.0, False, 'f32',
              [0, 40, 80, 120], [0, 4, 8, 12], 7))
    a(mk_case('mb-d2-f32-k4-r0-ign1', 120, 12, 2, 4, 0.0, True, 'f32',
              [0, 40, 80, 120], [0, 4, 8, 12], 8))
    # ---- 多批但 by > bx（越界查询，钳末批）----
    a(mk_case('yb-d2-f32-k4', 120, 12, 2, 4, 1.2, False, 'f32',
              [0, 40, 80, 120], [0, 3, 6, 9, 12], 9))
    a(mk_case('yb-d3-f32-k8-ign1', 120, 12, 3, 8, 1.7, True, 'f32',
              [0, 40, 80, 120], [0, 4, 8, 12, 12], 10))
    # ---- c8 形：bx==1 且 by>1 ----
    a(mk_case('c8-f16-k32', 200, 20, 2, 32, 1.7, False, 'f16',
              [0, 200], [0, 5, 10, 15, 20], 11))
    a(mk_case('c8-f16-k32-ign1', 200, 20, 2, 32, 1.7, True, 'f16',
              [0, 200], [0, 5, 10, 15, 20], 12))
    a(mk_case('c8-f32-k8', 64, 9, 2, 8, 1.2, False, 'f32',
              [0, 64], [0, 3, 6, 9], 13))
    a(mk_case('c8-f32-k4-d3', 64, 9, 3, 4, 1.2, True, 'f32',
              [0, 64], [0, 3, 6, 9], 14))
    # ---- 单批（seg 关）----
    a(mk_case('s1-d2-f32-k8', 300, 17, 2, 8, 1.2, False, 'f32',
              [0, 300], [0, 17], 15))
    a(mk_case('s1-d3-f16-k64-ign1', 300, 17, 3, 64, 1.7, True, 'f16',
              [0, 300], [0, 17], 16))
    a(mk_case('s1-d2-f32-k4-r0', 300, 17, 2, 4, 0.0, True, 'f32',
              [0, 300], [0, 17], 17))
    # ---- 大一点：多块 + 非 64 倍数尾块 ----
    a(mk_case('big-d2-f32-k8', 1000, 9, 2, 8, 1.7, False, 'f32',
              [0, 333, 1000], [0, 4, 9], 18))
    a(mk_case('big-d3-f32-k32-ign1', 1000, 9, 3, 32, 2.2, True, 'f32',
              [0, 333, 1000], [0, 4, 9], 19))
    a(mk_case('big-d2-f16-k4', 999, 7, 2, 4, 1.2, False, 'f16',
              [0, 999], [0, 7], 20))
    a(mk_case('mid-d3-f32-k1', 96, 5, 3, 1, 1.2, False, 'f32',
              [0, 32, 64, 96], [0, 2, 3, 5], 21))
    a(mk_case('mid-d2-f32-k3-tie', 64, 6, 2, 3, 1.0, False, 'f32',
              [0, 16, 32, 64], [0, 2, 4, 6], 22, ref=False))
    # d2 与 r2 精确并列（网格 0.5 ⇒ d2 ∈ 0.25Z；r=1.0 ⇒ r2=1.0）：
    #   冻结参考与 kernel 可能在 fp32 末位上给出相反的 <= 判定 ⇒ 只做 K/V 对拍，
    #   R 列在这两条上不裁决（这是"两种实现在并列点上的取舍"，不是谁的 bug）
    a(mk_case('tie-d2-f32-k8', 200, 13, 2, 8, 1.0, False, 'f32',
              [0, 200], [0, 13], 23, ref=False))
    a(mk_case('tie-d3-f16-k8', 200, 13, 3, 8, 1.5, True, 'f16',
              [0, 100, 200], [0, 6, 13], 24, ref=False))
    return L


# ---------------------------------------------------------------- 跑 + 比对
def run(case, mode, tag):
    REF.dump_case(case, CASE)
    out = OUT + '.%s.%d' % (tag, mode)
    p = subprocess.run([SIM_EXE, CASE, out, str(mode), '1'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or p.stdout or '').strip()
    with io.open(out, 'r', encoding='utf-8') as f:
        toks = f.read().split()
    e = int(toks[0])
    v = [int(t) for t in toks[1:1 + 2 * e]]
    return np.array(v, dtype=np.int64).reshape(2, e), None


def qlists(out, k, m):
    row1 = out[1]
    return [[int(v) for v in row1[i * k:(i + 1) * k] if v >= 0] for i in range(m)]


def to_out(lists, k, m):
    o = np.full((2, m * k), -1, dtype=np.int64)
    for i, lst in enumerate(lists):
        lst = lst[:k]
        for s, j in enumerate(lst):
            o[0, i * k + s] = i
            o[1, i * k + s] = j
    return o


def cmp_out(a, b, k=1):
    """返回 (是否全等, 第一处差异的描述)"""
    if a.shape != b.shape:
        return False, 'shape %s vs %s' % (a.shape, b.shape)
    bad = np.nonzero((a != b).any(axis=0))[0]
    if bad.size == 0:
        return True, ''
    t = int(bad[0])
    kk = max(1, int(k))
    return False, '槽 %d（查询 %d 槽位 %d）：参考 (%d,%d) vs 实得 (%d,%d)' % (
        t, t // kk, t % kk, int(a[0, t]), int(a[1, t]), int(b[0, t]), int(b[1, t]))


def splice_bhead(B, asc, k):
    """出厂写序（bhead=1）的可证等价式：L = (B ++ A ++ B ++ C)[:k] = (B ++ 升序表)[:k]
       —— 因为 A ++ B ++ C 恰好就是全数组升序表（DESIGN §a 引理 1）"""
    res = []
    for b, f in zip(B, asc):
        res.append((b + f)[:k])
    return res


def splice_probe(B, asc, wins, k):
    """v313 三区：头 = 升序表[0:ch]，尾 = 从 xbe 回绕（C ++ A），ch = min(|B|, k)"""
    res = []
    for b, f, (xb, xbe) in zip(B, asc, wins):
        if xbe <= xb:                      # 版本分支：xbe<=xb 时出厂退化成 bhead 路径
            res.append((b + f)[:k])
            continue
        ch = min(len(b), k)
        tail = [j for j in f if j >= xbe] + [j for j in f if j < xb]
        res.append((f[:ch] + tail[:max(0, k - ch)])[:k])
    return res


def windows(c, bx, by):
    """出厂的窗映射（py -> 批号，越界钳末批 v318）。只负责"窗"，不承担命中判定。"""
    px = [int(v) for v in np.asarray(c.ptr_x).reshape(-1)]
    py = [int(v) for v in np.asarray(c.ptr_y).reshape(-1)]
    m = int(c.y.shape[0])
    if bx == 1 and by == 1:
        # 出厂：seg = (bx>1)||(by>1) = false ⇒ xb=0, xe=n, **xbe=0**（门内第一段为空）
        return [(0, 0)] * m
    out = []
    b = 0
    for i in range(m):
        while b + 1 < len(py) - 1 and py[b + 1] <= i:
            b += 1
        be = min(b, bx - 1)
        out.append((px[be], px[be + 1]))
    return out


def main():
    build()
    cases = case_list()
    groups = []
    fails = []
    dup_notes = []

    for cname, c, useref in cases:
        m = int(c.y.shape[0])
        n = int(c.x.shape[0])
        d = int(c.x.shape[1])
        k = int(c.k)
        bx = int(np.asarray(c.ptr_x).size) - 1
        by = int(np.asarray(c.ptr_y).size) - 1

        res = {}
        for mode in (0, 1, 2, 3, 4, 5, 6):
            o, err = run(c, mode, cname)
            if o is None:
                raise SystemExit('用例 %s mode=%d 运行失败：%s' % (cname, mode, err))
            res[mode] = o

        def add(gname, want, got):
            groups.append(gname)
            ok, why = cmp_out(want, got, k)
            if not ok:
                fails.append('%-22s %s D=%d K=%d r=%g ign=%d %s N=%d M=%d px=%s py=%s | %s'
                             % (gname, cname, d, k, c.r, int(c.ignore_same), c.dtype,
                                n, m, list(map(int, c.ptr_x)), list(map(int, c.ptr_y)), why))

        # G1 出厂 bhead=0 vs 骨架 wrap
        add('G1 wrap', res[0], res[4])
        # G2 出厂 bhead=1 vs 骨架 bhead
        add('G2 bhead', res[1], res[3])
        # G3 出厂 probe=1 vs 骨架 probe
        add('G3 probe', res[2], res[5])
        # G2b 单批时 bhead/wrap/probe 三者应互相全等（构造性 no-op）
        if bx == 1 and by == 1:
            add('G2b wrap==bhead', res[0], res[1])
            add('G2c probe==bhead', res[2], res[1])

        # ---- R 列（tools/radius_ref.py，冻结）----
        # 关键技巧：参考用例用 kref = n 造（一条查询最多命中 n 个点 ⇒ kref=n 截不断），
        #   拿到**完整**命中表后再由我们按 k 前缀截断 ⇒ 绕开"k 截断丢尾元素"这个假阳性来源。
        if useref:
          kref = max(n, 1)
          px = [int(v) for v in np.asarray(c.ptr_x).reshape(-1)]
          py = [int(v) for v in np.asarray(c.ptr_y).reshape(-1)]
          cin = REF._mk_case(c.x, c.y, c.r, kref, px, py, ignore_same=bool(c.ignore_same),
                             dtype=c.dtype)
          single = REF._mk_case(c.x, c.y, c.r, kref, [0, n], [0, m],
                                ignore_same=bool(c.ignore_same), dtype=c.dtype)
          asc = qlists(REF.golden(single, 'full-attr-global-scan'), kref, m)   # 全数组升序，完整
          wins = windows(c, bx, by)
          B = [[j for j in f if xb <= j < xbe] for f, (xb, xbe) in zip(asc, wins)]
          exp_bhead = to_out(splice_bhead(B, asc, k), k, m)
          exp_wrap = to_out([(f if bx == 1 else w)[:k] for f, w in
                             zip(asc, qlists(REF.golden(cin,
                                  'wrap-attr-global-scan-beyondclamp'), kref, m))], k, m)
          # G0：两个 oracle 直连（先证明 K 列 == R 列，V 列的不一致才能归因到 V）
          add('G0 K==R-wrap', exp_wrap, res[0])
          add('G0b K==R-bhead', exp_bhead, res[1])
          add('G4 R-bhead', exp_bhead, res[3])
          add('G6 R-wrap', exp_wrap, res[4])
          if not c.ignore_same:
              add('G5 R-probe', to_out(splice_probe(B, asc, wins, k), k, m), res[5])
          if bx > 1 and by == bx:   # 无越界查询 ⇒ closed 格与我们的窗映射必须逐字一致
              clo = qlists(REF.golden(cin, 'closed-attr-global-scan'), kref, m)
              groups.append('G0c wins==closed')
              if clo != B:
                  fails.append('%-22s %s 窗映射与 closed 格不一致' % ('G0c wins==closed', cname))

        # 非门禁读数：出厂实现真的会写出重复点吗？
        lst = qlists(res[1], k, m)
        ndup = sum(len(x) - len(set(x)) for x in lst)
        if ndup:
            dup_notes.append((cname, ndup, sum(1 for x in lst if len(x) < k)))
        if not np.array_equal(res[1], res[6]):
            dup_notes.append((cname + ' [nodup 与出厂不同]', 0, 0))

    # ---- 汇总 ----
    for f in fails:
        print('FAIL ' + f)
    print('')
    tally = {}
    for g in groups:
        tally[g] = tally.get(g, 0) + 1
    print('逐组统计（组名 = 该组用哪一列当参考）：')
    for g in sorted(tally):
        print('   %-18s %3d 组' % (g, tally[g]))
    print('')
    print('用例 %d 条，对拍组 %d 组，失败 %d 组' % (len(cases), len(groups), len(fails)))
    if dup_notes:
        print('')
        print('[非门禁读数] 出厂 bhead 路径上出现**重复索引**的用例（这正是 DESIGN §c 说的 B 被再测一遍）：')
        for nm, nd, nshort in dup_notes:
            if nd:
                print('   %-24s 重复元素 %d 个（短于 K 的查询 %d 条）' % (nm, nd, nshort))
        for nm, nd, nshort in dup_notes:
            if not nd:
                print('   %s' % nm)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
