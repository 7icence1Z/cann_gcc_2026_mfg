# -*- coding: utf-8 -*-
"""dotsem: 把对端 handoff package 的 reference_variants.py（14 个 variant）
与本仓权威 tools/radius_ref.py（冻结）逐字节对拍。

只用 CPU/numpy，不碰真机、不判题。
用法: python -B build/dotverify/dotsem/cmp.py
"""
import os
import sys
import json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding='utf-8')

import tools.radius_ref as R            # noqa: E402  本仓权威（冻结）
import reference_variants as RV         # noqa: E402  对端参考实现

K = 0  # placeholder, per-case below


def f16(a):
    """量化到 fp16 再升回 fp32 —— 两端看到的输入数组完全相同。"""
    return np.asarray(a, dtype=np.float16).astype(np.float32)


def col(vals):
    """(n,) 一维坐标 -> (n,1) 列"""
    return np.asarray(vals, dtype=np.float32).reshape(-1, 1)


def line(coords, dim):
    """把一维坐标铺成 (n, dim) 点（其余维为 0）。"""
    c = np.asarray(coords, dtype=np.float32).reshape(-1, 1)
    if dim == 1:
        return c
    return np.concatenate([c, np.zeros((c.shape[0], dim - 1), np.float32)], axis=1)


# ---------------------------------------------------------------------------
# 用例集：12 个自造用例（确定性，无随机数）
# 每个用例的 px/py 都保证「b<bx 的分支里 [0,xb) 无命中」⇒ 头段两种读法
# （F[0:c] vs 本批 B）逐字节相同，判决不受 head 歧义影响；唯一的例外是 c12，
# 它专门构造 A_hits≠∅ 用来量化那个歧义。
# ---------------------------------------------------------------------------
def build_cases():
    C = []

    # c01 单批 bx=1，D=2，K < 命中数，距离序 ≠ 扫描序
    n, m, d, k, r = 10, 3, 2, 4, 3.0
    x = line(range(10), d)
    y = line([8.0, 5.0, 2.0], d)
    C.append(('c01-single-bx1-d2-k4',
              'bx=1 by=1 D=2 K=4 r=3；命中 5 个，最近4 vs 扫描序前4 顺序不同',
              R.CASE(x, y, r, k, [0, n], [0, m], False, 'f32')))

    # c02 单批 fp16，D=3（坐标全是 fp16 可精确表示值）
    n, m, d, k, r = 8, 2, 3, 3, 2.0
    x = f16(line([0.5 * j for j in range(8)], d))
    y = f16(line([2.0, 0.5], d))
    C.append(('c02-single-bx1-d3-f16-k3',
              'bx=1 by=1 D=3 fp16 K=3 r=2；j=0 处 d2=4==r^2 闭区间边界',
              R.CASE(x, y, r, k, [0, n], [0, m], False, 'f16')))

    # c03 闭区间 <= 探针 + K>命中数（空槽必须两行 (-1,-1)）
    x = np.asarray([[3, 4], [5, 0], [0, 5], [2, 4], [6, 0], [0, 6]], np.float32)
    y = np.zeros((1, 2), np.float32)
    C.append(('c03-boundary-le-d2-k8',
              'D=2 r=5：d2=[25,25,25,20,36,36]；<= 命中 4 个，K=8 ⇒ 4 空槽',
              R.CASE(x, y, 5.0, 8, [0, 6], [0, 1], False, 'f32')))

    # c04 多批 bx=3 by=3，全部 b<bx，D=3；三个 y 批各自贴自己的 x 块，
    #     [0,xb) 里没有任何命中（距离 >= 7.4 ⇒ d2 远大于 r^2）
    n, m, d, k, r = 12, 6, 3, 4, 2.0
    xc = [0, 1, 2, 3, 10, 11, 12, 13, 20, 21, 22, 23]
    x = line(xc, d)
    y = line([1.8, 3.7, 10.9, 12.6, 22.9, 20.4], d)
    C.append(('c04-multibx3-lt-d3',
              'bx=3 by=3 py=[0,2,4,6] px=[0,4,8,12]；全部 b<bx，A_hits=0',
              R.CASE(x, y, r, k, [0, 4, 8, 12], [0, 2, 4, 6], False, 'f32')))

    # c05 多批 bx=2 by=3：q0,q1 b=0<bx 扫批0；q2,q3 b=1<bx 扫批1；
    #     q4,q5 b=2>=bx ⇒ 整段 (-1,-1)
    n, m, d, k, r = 8, 6, 2, 4, 2.0
    x = line([0, 1, 2, 3, 10, 11, 12, 13], d)
    y = line([1.8, 2.7, 10.9, 12.6, 0.5, 11.5], d)
    C.append(('c05-multibx2-by3-bge',
              'bx=2 by=3 px=[0,4,8] py=[0,2,4,6]；q4,q5 的 b>=bx ⇒ 应全空',
              R.CASE(x, y, r, k, [0, 4, 8], [0, 2, 4, 6], False, 'f32')))

    # c06 bx=1 by=2（c8 形态）：y 批 0 的查询走全量窗，y 批 1 的查询 b>=bx 全空
    n, m, d, k, r = 10, 4, 2, 4, 2.5
    x = line(range(10), d)
    y = line([1.5, 7.5, 2.5, 8.5], d)
    C.append(('c06-bx1-by2',
              'bx=1 by=2 py=[0,2,4]；q2,q3 的 b=1>=bx=1 ⇒ 应全空',
              R.CASE(x, y, r, k, [0, 10], [0, 2, 4], False, 'f32')))

    # c07 r=0（断言式 PASS：两端都必须全 -1）
    n, m, d, k, r = 10, 4, 2, 4, 0.0
    x = line(range(10), d)
    y = line([1.5, 7.5, 2.5, 8.5], d)
    C.append(('c07-r0',
              'r=0 ⇒ 无命中，两端都应全 (-1,-1)',
              R.CASE(x, y, 0.0, 4, [0, n], [0, m], False, 'f32')))

    # c08 r 极大 ⇒ 全命中，但 K<命中数：扫描序前 K vs 最近 K 必然不同
    n, m, d, k, r = 7, 2, 2, 4, 1e6
    x = line(range(7), d)
    y = line([3.9, 0.4], d)
    C.append(('c08-rhuge-all-hit',
              'r=1e6 全命中；K=4 < n=7 ⇒ 序差暴露',
              R.CASE(x, y, 1e6, k, [0, n], [0, m], False, 'f32')))

    # c09 多批 + 非空「回绕尾段」：bx=2 by=2，Y 批 0 的查询贴 x 批 0，
    #     而 x 批 1 里塞了两个落在 y≈1.5 附近的点（j=7,8）⇒ 尾段 [xbe,n) 有命中，
    #     必须按 [xbe,n) 升序接到第 c 槽之后。同时 [0,xb) 对每个查询都无命中
    #     （x 批 0 的坐标 0..4 离批 1 的查询 ~100 远）⇒ A_hits=0，仍是歧义无关用例。
    n, m, d, k, r = 10, 4, 2, 6, 2.0
    x = line([0, 1, 2, 3, 4, 100, 101, 1.4, 1.6, 102.5], d)
    y = line([2.0, 3.0, 101.0, 102.0], d)
    C.append(('c09-wrap-tail-bx2',
              'bx=2 by=2 px=[0,5,10] py=[0,2,4]；q0/q1 尾段应接 j=7,8（回绕段首）',
              R.CASE(x, y, r, k, [0, 5, 10], [0, 2, 4], False, 'f32')))

    # c10 ignore_same_index 开（x 与 y 同点集，单批）
    n, m, d, k, r = 6, 6, 2, 4, 100.0
    x = line(range(6), d)
    y = line(range(6), d)
    C.append(('c10-ign-on-bx1',
              'ign=True 同点集 bx=1：无剔除 = 5 命中，K=4',
              R.CASE(x, y, 100.0, k, [0, n], [0, m], True, 'f32')))

    # c11 ignore_same_index 开 + 多批：q=4 处「全局 j==i」与「批内 (j-xb)==(i-py[b])」
    #     给出不同剔除（j==4 不在窗口内，j==5 在窗口内）⇒ 能检出「用批内号」这个错
    n, m, d, k, r = 10, 8, 2, 4, 1.2
    x = line([0, 1, 2, 3, 4, 10, 11, 12, 13, 14], d)
    y = line([1, 2, 3, 4, 11, 12, 13, 14], d)
    C.append(('c11-ign-multibatch',
              'bx=2 by=2 px=[0,5,10] py=[0,4,8] ign=True；q=4 可分辨全局/批内剔除',
              R.CASE(x, y, r, k, [0, 5, 10], [0, 4, 8], True, 'f32')))

    # c12 唯一的「A_hits ≠ ∅」用例：专门用来量化 F[0:c] vs 本批 B 的头段歧义。
    #     bx=3 by=2 px=[0,3,6,10] py=[0,1,2]；q1 属于 y 批 1 ⇒ 扫批 1，
    #     而 [0,xb)=批0 里有 3 个命中 ⇒ 两种读法给出的前 2 槽完全不同。
    n, m, d, k, r = 10, 2, 2, 4, 1.2
    x = line([0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5], d)
    y = line([0.0, 1.0], d)
    C.append(('c12-head-ambiguity',
              'bx=3 by=2 px=[0,3,6,10] py=[0,1,2]；q1 的 A_hits={0,1,2}≠∅（歧义用例）',
              R.CASE(x, y, r, k, [0, 3, 6, 10], [0, 1, 2], False, 'f32')))
    return C


TRUE_CELL = 'wrap-attr-global-scan'   # 本仓真语义格（v218：B ++ C ++ A，first-K）

# 用来给「对端的语义到底是哪一格」做假设检验
def hypothesis_cells():
    return {
        'TRUE wrap/scan      ': TRUE_CELL,
        'full/scan           ': 'full-attr-global-scan',
        'closed/scan         ': 'closed-attr-global-scan',
        'full/dist(nearest-K)': dict(window='full', excl='attr', jframe='global',
                                     order='dist', beyond='empty'),
        'full/dist+beyondfull': dict(window='full', excl='attr', jframe='global',
                                     order='dist', beyond='full'),
        'wrap/dist           ': dict(window='wrap', excl='attr', jframe='global',
                                     order='dist', beyond='empty'),
    }


def golden_of(case, cell):
    return np.asarray(R.golden(case, cell), np.int64).reshape(2, -1)


def run_variant(name, case):
    fn = RV.VARIANTS[name]
    got = fn(np.asarray(case.x, np.float32), np.asarray(case.y, np.float32),
             case.r, int(case.k), bool(case.ignore_same))
    return np.asarray(got, np.int64).reshape(2, -1)


def first_diff(ref, got):
    """返回 (slot, row, (exp0,exp1), (got0,got1), n_bad_slots) 或 None。"""
    if ref.shape != got.shape:
        return (-1, -1, ref.shape, got.shape, -1)
    L = ref.shape[1]
    bad = 0
    first = None
    for s in range(L):
        if ref[0, s] != got[0, s] or ref[1, s] != got[1, s]:
            bad += 1
            if first is None:
                row = 0 if ref[0, s] != got[0, s] else 1
                first = (s, row, (int(ref[0, s]), int(ref[1, s])),
                         (int(got[0, s]), int(got[1, s])), None)
    if first is None:
        return None
    return (first[0], first[1], first[2], first[3], bad)


def set_diag(ref, got, m, k):
    """逐查询看：(row0 是否一致) / (row1 多重集是否一致) / (是否只是顺序不同)"""
    r0_ok = sets_ok = order_only = 0
    filled_ref = 0
    for q in range(m):
        a = ref[:, q * k:(q + 1) * k]
        b = got[:, q * k:(q + 1) * k]
        fa = a[1][a[1] >= 0]
        fb = b[1][b[1] >= 0]
        filled_ref += fa.size
        ok0 = np.array_equal(a[0][a[1] >= 0], b[0][b[1] >= 0])
        okset = sorted(fa.tolist()) == sorted(fb.tolist())
        r0_ok += int(ok0)
        sets_ok += int(okset)
        order_only += int(okset and ok0 and not np.array_equal(a, b))
    return dict(m=m, k=k, filled_ref=filled_ref, row0_ok=r0_ok, set_ok=sets_ok,
                order_only=order_only)


def main():
    cases = build_cases()
    vnames = list(RV.VARIANTS.keys())
    out = {'cases': [], 'matrix': {}, 'hypo': {}, 'classes': {}}
    print('== 对端 reference_variants.py (%d variants)  vs  本仓 tools/radius_ref.py  =='
          % len(vnames))
    print('  真语义格 = %s ；用例 = %d\n' % (TRUE_CELL, len(cases)))

    hypos = hypothesis_cells()
    # ---- 逐用例 ----
    for (cname, note, case) in cases:
        m = int(np.asarray(case.y).shape[0])
        k = int(case.k)
        ref = golden_of(case, TRUE_CELL)
        rec = dict(name=cname, note=note, m=m, k=k, n=int(np.asarray(case.x).shape[0]),
                   bx=len(case.ptr_x) - 1, by=len(case.ptr_y) - 1,
                   r=case.r, ign=bool(case.ignore_same), dtype=case.dtype,
                   diff={}, hypo={})
        print('-- %s  n=%d m=%d K=%d r=%s bx=%d by=%d ign=%s %s'
              % (cname, rec['n'], m, k, case.r, rec['bx'], rec['by'],
                 rec['ign'], case.dtype))
        print('   %s' % note)

        # 空槽/命中分布，便于读 offset
        per_q = [int(np.count_nonzero(ref[1, q * k:(q + 1) * k] >= 0))
                 for q in range(m)]
        print('   golden 命中数/查询 = %s  (总填充 %d / %d 槽)'
              % (per_q, sum(per_q), m * k))

        # 歧义量化：F[0:c] 读法 vs 本批 B 读法
        headfirst = headfirst_reading(case)
        rec['head_ambiguous'] = not np.array_equal(headfirst, ref)
        if rec['head_ambiguous']:
            fd = first_diff(ref, headfirst)
            print('   !! 头段歧义：F[0:c] 读法与本仓 wrap 格不同，首差 slot=%d %s vs %s'
                  % (fd[0], fd[2], fd[3]))
        # 假设检验：该用例上哪几个候选格与真语义不同（不同的才有分辨力）
        refs = {h: golden_of(case, c) for h, c in hypos.items()}
        rec['discriminating'] = [h.strip() for h, a in refs.items()
                                 if not np.array_equal(a, ref)]
        print('   本用例可分辨的候选格 = %s' % rec['discriminating'])

        for v in vnames:
            got = run_variant(v, case)
            fd = first_diff(ref, got)
            rec['diff'][v] = None if fd is None else dict(
                slot=fd[0], offset=fd[0] * 2 + fd[1], row=fd[1],
                exp=fd[2], got=fd[3], bad_slots=fd[4])
            # 命中哪个候选格
            hit = [h.strip() for h, a in refs.items() if np.array_equal(a, got)]
            rec['hypo'][v] = hit
            if fd is None:
                print('   %-22s PASS' % v)
            else:
                print('   %-22s slot=%-4d off=%-4d exp=(%d,%d) got=(%d,%d) bad=%d/%d'
                      % (v, fd[0], fd[0] * 2 + fd[1], fd[2][0], fd[2][1],
                         fd[3][0], fd[3][1], fd[4], m * k))
        out['cases'].append(rec)
        print('')

    # ---- 错误类别探针 ----
    print('== 五个错误类别探针 ==')
    cls = {}
    # ① ignore_same 全局号 vs 批内号（c11；用「命中点集合」比，剥离顺序错）
    case11 = [c for c in cases if c[0] == 'c11-ign-multibatch'][0][2]
    g_attr = golden_of(case11, TRUE_CELL)
    g_attrloc = golden_of(case11, 'wrap-attrlocal-global-scan')

    def sets_of(arr, m, k):
        out = []
        for q in range(m):
            row = arr[1, q * k:(q + 1) * k]
            out.append(frozenset(int(z) for z in row if z >= 0))
        return out

    m11, k11 = 8, 4
    sa, sl = sets_of(g_attr, m11, k11), sets_of(g_attrloc, m11, k11)
    nres = sum(1 for a, b in zip(sa, sl) if a != b)
    # 14 个 variant 逐字节相同（见下方内部一致性），逐变体统计同一张表
    tally = {}
    for v in vnames:
        sv = sets_of(run_variant(v, case11), m11, k11)
        tally[v] = (sum(1 for a, b in zip(sv, sa) if a == b),
                    sum(1 for a, b in zip(sv, sl) if a == b))
    cls['1_ign_global_vs_local'] = dict(case='c11', queries_resolving=nres,
                                        match_attr_or_local=tally)
    print(' ① ignore_same 用批内号?  c11 可分辨查询 %d/%d ; 变体「集合」与全局剔除一致 %s / 与批内剔除一致 %s'
          % (nres, m11, [t[0] for t in tally.values()][0],
             [t[1] for t in tally.values()][0]))

    # ② 尾段回绕：c09 有非空 [xbe,n) 尾段，且 [0,xb) 对每个查询无命中
    case9 = [c for c in cases if c[0] == 'c09-wrap-tail-bx2'][0][2]
    g9 = golden_of(case9, TRUE_CELL)
    v9 = run_variant('baseline', case9)

    def row1(a, q, k):
        return [int(z) for z in a[1, q * k:(q + 1) * k]]
    wrap_hits = {}
    for h in ('TRUE wrap/scan      ',):
        wrap_hits[h.strip()] = [c['name'] for c in out['cases']
                                if any(h.strip() in c['hypo'][v] for v in vnames)]
    cls['2_wrap'] = dict(case='c09', golden_q0=row1(g9, 0, 6),
                         variant_q0=row1(v9, 0, 6),
                         golden_q2=row1(g9, 2, 6), variant_q2=row1(v9, 2, 6),
                         only_case_matching_true_cell=wrap_hits)
    print(' ② 尾段回绕/起点：c09 q0 期望 %s（第5槽=回绕段首点7）实际 %s'
          % (row1(g9, 0, 6), row1(v9, 0, 6)))
    print('              c09 q2 期望 %s 实际 %s ；命中真语义格的用例 = %s'
          % (row1(g9, 2, 6), row1(v9, 2, 6), wrap_hits))

    # ③ 空槽写法
    case7 = [c for c in cases if c[0] == 'c07-r0'][0][2]
    r7 = golden_of(case7, TRUE_CELL)
    v7 = {v: run_variant(v, case7) for v in vnames}
    cls['3_empty_slot'] = dict(
        r0_all_minus1=bool(np.all(r7 == -1)),
        variants_all_minus1={v: bool(np.all(a == -1)) for v, a in v7.items()})
    print(' ③ 空槽写成 (i,-1)?  r=0 用例：golden 全 -1=%s ; 各 variant 全 -1=%s'
          % (cls['3_empty_slot']['r0_all_minus1'],
             all(cls['3_empty_slot']['variants_all_minus1'].values())))

    # ④ d2 <= r*r 写成 <
    case3 = [c for c in cases if c[0] == 'c03-boundary-le-d2-k8'][0][2]
    g3 = golden_of(case3, TRUE_CELL)
    lt_cell = dict(window='closed', excl='attr', jframe='global', order='scan',
                   band='lt', beyond='empty')
    g3lt = golden_of(case3, lt_cell)
    v3 = {v: run_variant(v, case3) for v in vnames}
    cls['4_band'] = dict(case='c03', le_fills=int(np.count_nonzero(g3[1] >= 0)),
                         lt_fills=int(np.count_nonzero(g3lt[1] >= 0)),
                         variants_match_le=[v for v in vnames
                                            if np.array_equal(v3[v], g3)],
                         variants_match_lt=[v for v in vnames
                                            if np.array_equal(v3[v], g3lt)])
    print(' ④ d2<=r*r 写成 <?  c03: le 填 %d 槽 / lt 填 %d 槽 ; 命中 le 的 variant=%d 个 ; 命中 lt 的=%d 个'
          % (cls['4_band']['le_fills'], cls['4_band']['lt_fills'],
             len(cls['4_band']['variants_match_le']),
             len(cls['4_band']['variants_match_lt'])))

    # ⑤ 按扫描序前 K vs 最近 K
    ord_cases = []
    for c in out['cases']:
        case = [x for x in cases if x[0] == c['name']][0][2]
        v0 = run_variant('baseline', case)
        d = set_diag(golden_of(case, TRUE_CELL), v0, c['m'], c['k'])
        if d['order_only'] > 0:
            ord_cases.append((c['name'], d))
    cls['5_scan_vs_nearest'] = ord_cases
    print(' ⑤ 扫描序前 K 写成最近 K：%d/%d 用例出现「集合相同、顺序不同」'
          % (len(ord_cases), len(out['cases'])))
    for nm, d in ord_cases:
        print('     %-24s order-only 查询 %d/%d (row0_ok %d, set_ok %d)'
              % (nm, d['order_only'], d['m'], d['row0_ok'], d['set_ok']))
    out['classes'] = cls

    # ⑥（额外）边缘：r^2 溢出 —— 对端 `not isfinite(r2)` 早退全空，本仓 golden 照收
    xs = np.asarray([[0., 0.], [1., 0.], [2., 0.]], np.float32)
    ys = np.zeros((1, 2), np.float32)
    ov = []
    for rr in (1e19, 1e20, float('inf')):
        cc = R.CASE(xs, ys, rr, 4, [0, 3], [0, 1], False, 'f32')
        g = golden_of(cc, TRUE_CELL)
        vv = run_variant('baseline', cc)
        ov.append(dict(r=rr, equal=bool(np.array_equal(g, vv)),
                       golden=[int(z) for z in g[1]],
                       variant=[int(z) for z in vv[1]]))
    cls['6_r2_overflow'] = ov
    print(' ⑥(额外) r^2 溢出：%s'
          % ['r=%g equal=%s golden=%s variant=%s'
             % (o['r'], o['equal'], o['golden'], o['variant']) for o in ov])

    # ---- 汇总矩阵 ----
    print('\n== 汇总：variant × 用例（PAS S / 首差 slot） ==')
    hdr = 'variant'.ljust(22) + ''.join(('c%02d ' % (i + 1)) for i in range(len(cases)))
    print(hdr)
    summary = {}
    for v in vnames:
        row = v.ljust(22)
        npass = 0
        for c in out['cases']:
            d = c['diff'][v]
            if d is None:
                row += ' P  '
                npass += 1
            else:
                row += ('%-4d' % d['slot'])[:4]
        print(row + '  PASS %d/%d' % (npass, len(cases)))
        summary[v] = dict(pass_cases=npass, total=len(cases),
                          pass_names=[c['name'] for c in out['cases']
                                      if c['diff'][v] is None])
    out['summary'] = summary

    # 对端内部一致性：每个 variant vs 对端自己的 baseline
    print('\n== 对端内部一致性：variant vs reference_variants.baseline（同一批用例） ==')
    for v in vnames:
        bad = 0
        for (cname, _n, case) in cases:
            a = run_variant('baseline', case)
            b = run_variant(v, case)
            if not np.array_equal(a, b):
                bad += 1
        print('   %-22s 与自家 baseline 不同用例数 = %d/%d' % (v, bad, len(cases)))

    with open(os.path.join(HERE, 'cmp_results.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('\n写到 %s' % os.path.join(HERE, 'cmp_results.json'))


def headfirst_reading(case):
    """【诊断用，非权威】题面文字的字面读法：头 = 全数组 F[0:c]，尾 = [xbe,n)++[0,xb)。
    只用来量化 c12 那种 A_hits≠∅ 的歧义，判决不用它。"""
    x = np.asarray(case.x, np.float32)
    y = np.asarray(case.y, np.float32)
    n = x.shape[0]
    m = y.shape[0]
    k = int(case.k)
    px = np.asarray(case.ptr_x, np.int64)
    py = np.asarray(case.ptr_y, np.int64)
    bx, by = px.size - 1, py.size - 1
    out = np.full((2, m * k), -1, np.int64)
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0):
        return out
    r2 = np.float32(r32 * r32)
    d2all = np.zeros(n, np.float32)
    for q in range(m):
        b = int(np.searchsorted(py, q, side='right')) - 1
        b = min(max(b, 0), by - 1)
        if not (b < bx):
            continue
        xb, xbe = int(px[b]), int(px[b + 1])
        d2 = np.zeros(n, np.float32)
        for dd in range(x.shape[1]):
            t = x[:, dd] - y[q, dd]
            d2 += t * t
        hit = np.flatnonzero(d2 <= r2)
        if case.ignore_same:
            hit = hit[hit != q]
        cb = int(np.count_nonzero((hit >= xb) & (hit < xbe)))
        head = hit[:min(cb, k)]
        tail = np.concatenate([hit[hit >= xbe], hit[hit < xb]])
        seq = np.concatenate([head, tail])
        seq = seq[:k]
        base = q * k
        out[0, base:base + seq.size] = q
        out[1, base:base + seq.size] = seq
    return out


if __name__ == '__main__':
    main()
