# -*- coding: utf-8 -*-
"""build/drawaudit/audit.py -- 抽签敏感度审计（只读，产物全部落在 build/drawaudit/）

四个决策点，全部用 numpy 按 tools/radius_ref.py 的**逐位语义**重算（不是另写语义）：
  1) 边界判据 d2 <= r*r vs d2 < r*r
  2) ignore_same_index 的全局号 (j == i) vs 批内号 ((j-px[b]) == (i-py[b]))
  3) K 截断（first-K，按扫描序）在命中数 >= K / == K / == K+1 时的分岔面
  4) r == 0（以及 r>0 但 r*r 下溢为 0 的 r=1e-30 档）

关键：d2 的算法与 golden() 完全一致 —— float32、按 dim 0..D-1 顺序累加
(radius_ref.py L674-L679:  t = xs[:,dd]-yi[dd];  d2 += t*t)。
r2 也照 golden 的写法：r2 = f32(f32(r) * f32(r))，且 r<=0（或 NaN）时 golden 整段早退。

用法：
    python build/drawaudit/audit.py                 # 三个语料全跑
    python build/drawaudit/audit.py --corpus pairwise178
"""
import argparse
import io
import os
import sys
import hashlib
from collections import Counter, OrderedDict

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
HERE = os.path.join(ROOT, 'build', 'drawaudit')
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import caselib as CL
import radius_ref as R

CORPORA = OrderedDict([
    ('old519', os.path.join(ROOT, 'build', 'check_v211', 'cases')),
    ('pairwise178', os.path.join(ROOT, 'build', 'covermatrix', 'cases')),
    ('full1800', os.path.join(ROOT, 'build', 'covermatrix', 'cases_full')),
])

# ---------------------------------------------------------------------------
# 语料标签（sat 类别：随机均匀 / 构造饱和 / 构造无命中 / 构造边界）
# ---------------------------------------------------------------------------


def load_index(dirpath):
    """index.tsv -> {casefile: (tag, sat_class)}；没有 index.tsv 就返回 {}。"""
    p = os.path.join(dirpath, 'index.tsv')
    out = {}
    if not os.path.exists(p):
        return out
    with io.open(p, 'r', encoding='utf-8-sig', newline='') as f:
        for ln in f.read().split('\n'):
            if not ln.strip() or ln.startswith('#'):
                continue
            cols = ln.split('\t')
            if len(cols) < 3:
                continue
            tag = cols[1]
            sat = 'other'
            if '_edge_' in tag or tag.endswith('_edge'):
                sat = 'edge'
            elif '_sparse_' in tag:
                sat = 'sparse'
            elif '_sat_' in tag or tag.endswith('_sat'):
                sat = 'sat'
            out['case%04d.txt' % int(cols[0])] = (tag, sat)
    return out


# ---------------------------------------------------------------------------
# 单用例分析
# ---------------------------------------------------------------------------


def f32(v):
    return np.float32(v)


def query_batch_map(py, by, bx):
    """golden 的 batch='py' + beyond='empty' 分支（radius_ref L611-L620）。"""
    m = int(py[-1])
    b = np.searchsorted(py, np.arange(m, dtype=np.int64), side='right') - 1
    np.clip(b, 0, by - 1, out=b)
    return b


def dist2_full(x, yi):
    """d2 = sum_dd (x[:,dd]-yi[dd])^2，float32、按 dim 顺序累加（同 golden）。"""
    n, dim = int(x.shape[0]), int(x.shape[1])
    d2 = np.zeros(n, dtype=np.float32)
    for dd in range(dim):
        t = x[:, dd] - np.float32(yi[dd])
        d2 += t * t
    return d2


def fill(two, frm, to, row1):
    two[0, frm:to] = 1  # 占位，真正写入在下面
    two[0, frm:to] = -1
    two[1, frm:to] = -1


def analyze(case, meta):
    """返回该用例的所有计数（int），以及若干 (2,E) 输出矩阵用于差集统计。"""
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    k = int(case.k)
    px = np.asarray(case.ptr_x, dtype=np.int64)
    py = np.asarray(case.ptr_y, dtype=np.int64)
    bx = int(px.size) - 1
    by = int(py.size) - 1
    ign = bool(case.ignore_same)
    r = float(case.r)

    res = Counter()
    res['cases'] = 1
    res['pairs'] = n * m
    if n == 0 or m == 0 or k == 0:
        res['degenerate'] = 1
        return res, None

    r32 = np.float32(r)
    r_nonpos = not (float(r32) > 0.0)
    if r_nonpos:
        res['cases_r_lt0'] = 1
        res['cases_r_eq0'] += 1 if float(r32) == 0.0 else 0
        r2 = np.float32(0.0)
    else:
        with np.errstate(over='ignore', invalid='ignore'):
            r2 = np.float32(r32 * r32)
        if float(r2) == 0.0:
            res['cases_r2_underflow'] = 1

    out = {}
    E = m * k
    for nm in ('spec', 'lt', 'loc', 'last'):
        out[nm] = np.full((2, E), -1, dtype=np.int64)

    b_of_i = query_batch_map(py, by, bx)
    kk = k
    for i in range(m):
        b = int(b_of_i[i])
        if b >= bx:
            continue                     # beyond='empty'
        j0 = int(px[b]); j1 = int(px[b + 1])
        if j0 < 0:
            j0 = 0
        if j1 > n:
            j1 = n
        d2 = dist2_full(x, y[i])
        # --- 全局（任意 j）精确边界 / 近边界 ---
        res['pairs_all'] += n
        eq_all = d2 == r2
        neq = int(eq_all.sum())
        if neq:
            res['tie_all'] += neq
            if float(r2) > 0.0:
                res['tie_all_r2gt0'] += neq
            else:
                res['tie_all_r2zero'] += neq
        near_abs = np.abs(d2 - r2) <= np.float32(1e-12)
        res['near1e12_all'] += int(near_abs.sum())
        if j1 <= j0:
            continue
        d2p = d2[j0:j1]
        seq = np.arange(j0, j1, dtype=np.int64)
        res['queries_eval'] += 1
        eq = d2p == r2
        tiep = int(eq.sum())
        res['pairs_pool'] += int(j1 - j0)
        if tiep:
            res['tie_pool'] += tiep
            if float(r2) > 0.0:
                res['tie_pool_r2gt0'] += tiep
            else:
                res['tie_pool_r2zero'] += tiep
        res['near1e12_pool'] += int((np.abs(d2p - r2) <= np.float32(1e-12)).sum())
        res['near1e6_pool'] += int((np.abs(d2p - r2) <= np.float32(1e-6)).sum())
        # 相对容差 1e-6（对 r2 归一）
        den = max(abs(float(r2)), 1e-30)
        res['near_rel1e6_pool'] += int((np.abs(d2p - r2) <= np.float32(1e-6 * den)).sum())

        le = d2p <= r2
        lt = d2p < r2
        if ign:
            keep_g = le & (seq != i)                              # 全局号
            keep_l = le & ((seq - px[b]) != (i - py[b]))          # 批内号
            keep_lt = lt & (seq != i)
        else:
            keep_g = le
            keep_l = le
            keep_lt = lt
        res['hits_pre'] += int(le.sum())
        hg = int(keep_g.sum())
        res['hits'] += hg
        res['excl_global'] += int(le.sum()) - hg
        res['excl_local'] += int(le.sum()) - int(keep_l.sum())
        if hg >= kk:
            res['q_hits_ge_k'] += 1
            if hg == kk:
                res['q_hits_eq_k'] += 1
            if hg == kk + 1:
                res['q_hits_eq_k1'] += 1
            if hg > kk:
                res['q_hits_gt_k'] += 1
            res['slots_oversub'] += kk
        if hg == 0:
            res['q_hits_0'] += 1
        if hg < kk:
            res['slots_under'] += kk - hg

        sel_spec = seq[keep_g][:kk]
        sel_loc = seq[keep_l][:kk]
        sel_lt = seq[keep_lt][:kk]
        sel_last = seq[keep_g][-kk:] if hg else seq[keep_g]
        base = i * kk
        for nm, sel in (('spec', sel_spec), ('loc', sel_loc),
                        ('lt', sel_lt), ('last', sel_last)):
            if sel.size:
                out[nm][0, base:base + sel.size] = i
                out[nm][1, base:base + sel.size] = sel
        # 每条查询的 first-K 集合差（用于 K 截断的“换序代价”分解）
        if hg > kk:
            res['setdiff_k'] += kk           # 任何另一种选法集合必不同：K 个 row1
    return res, out


def diff_mats(a, b, k):
    """返回 (槽差, 元素差, 受影响查询数)。槽 = 两行的 2 元组，元素 = 单个 int64。"""
    if a is None or b is None:
        return (0, 0, 0)
    assert a.shape == b.shape
    ne = int((a != b).sum())
    colneq = (a[0] != b[0]) | (a[1] != b[1])
    ns = int(colneq.sum())
    qids = np.unique(np.flatnonzero(colneq) // k) if k else np.array([], int)
    return (ns, ne, int(qids.size))


# ---------------------------------------------------------------------------
# 构造探针
# ---------------------------------------------------------------------------


def probe_samepoints_multibatch():
    """ignore_same_index 的 liveness 探针：x 与 y 同一组点，但两套 ptr 切法不同。

    gen_case(same_points=True) 强制 ptr_y = ptr_x，于是 px[b] == py[b]、两种剔除
    形式恒等 —— 用它作探针会读到"零差"，那是假阴性。这里手工造 px=[0,14,24]、
    py=[0,10,24]（bx=by=2），并让 x 与 y 逐位相同 ⇒ 自身对 (j==i) 的 d2 恒为 0，
    必命中 ⇒ 两种形式的差别完全暴露。
    """
    rng = np.random.default_rng(20261118)
    n = m = 24
    x = rng.random((n, 2), dtype=np.float32)
    return R.CASE(x=np.ascontiguousarray(x), y=np.ascontiguousarray(x.copy()),
                  r=1.0, k=8,
                  ptr_x=np.array([0, 14, 24], dtype=np.int64),
                  ptr_y=np.array([0, 10, 24], dtype=np.int64),
                  ignore_same=True, dtype='f32')


def probe_tiny_r(shared_shift=0, ign=0):
    """r>0 但 r*r 下溢为 0 的 liveness 探针（r=1e-30）。

    shared_shift=0 : x 与 y 逐位相同，j==i 的 d2 恒为 0；
    shared_shift=1 : y[i] = x[(i+1) % n] ⇒ 重合点在 j=i+1（不被 ign 剔掉）。
    golden 的门控是 r>0（radius_ref L579），r2 = f32(r*r) = 0 ⇒ 判据是 d2 <= 0，
    于是这些重合点**会命中**；而"门控看 r2>0"的实现整段不扫 ⇒ 全 (-1,-1)。
    """
    rng = np.random.default_rng(1120)
    n = m = 8
    x = rng.random((n, 2), dtype=np.float32)
    y = np.roll(x, -shared_shift, axis=0) if shared_shift else x.copy()
    return R.CASE(x=np.ascontiguousarray(x), y=np.ascontiguousarray(y),
                  r=1e-30, k=4,
                  ptr_x=np.array([0, n], dtype=np.int64),
                  ptr_y=np.array([0, m], dtype=np.int64),
                  ignore_same=bool(ign), dtype='f32')


def probe_integer_grid(d=2, span=3, n=64, m=16, r=1.0, k=8, seed=7):
    """整型坐标探针：判题若用整型网格坐标，d2 == r*r 就不再是零测集。"""
    rng = np.random.default_rng(seed)
    x = rng.integers(0, span + 1, size=(n, d)).astype(np.float32)
    y = rng.integers(0, span + 1, size=(m, d)).astype(np.float32)
    case = R.CASE(x=np.ascontiguousarray(x), y=np.ascontiguousarray(y),
                  r=float(r), k=int(k),
                  ptr_x=np.array([0, n], dtype=np.int64),
                  ptr_y=np.array([0, m], dtype=np.int64),
                  ignore_same=False, dtype='f32')
    return case


SPEC = dict(window='closed', excl='attr', jframe='global', order='scan',
            beyond='empty')
CELLS = {
    'spec': dict(SPEC),
    'lt': dict(SPEC, band='lt'),
    'loc': dict(SPEC, excl='attrlocal'),
    'last': dict(SPEC, trunc='last'),
}



# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------


def merge(dst, src):
    for key, v in src.items():
        dst[key] += v


def pct(a, b):
    return (100.0 * a / b) if b else 0.0


def run_corpus(name, dirpath, limit=0):
    cases = CL.list_cases(dirpath)
    if limit:
        cases = cases[:limit]
    idx = load_index(dirpath)
    agg = Counter()
    by_sat = {}
    pairs = Counter()          # 差分聚合
    tie_cases = []
    r2zero_cases = []
    rzero_cases = []
    ndeg = 0
    for fn in cases:
        case, meta = CL.load(os.path.join(dirpath, fn))
        tag, sat = idx.get(fn, ('', 'old'))
        if meta['degenerate']:
            ndeg += 1
            agg['cases'] += 1
            continue
        res, out = analyze(case, meta)
        res['cases'] = 1
        merge(agg, res)
        s = by_sat.setdefault(sat, Counter())
        merge(s, res)
        if res['tie_pool'] or res['tie_all']:
            tie_cases.append((fn, sat, float(case.r), res['tie_all'],
                              res['tie_pool'], res['tie_pool_r2gt0'],
                              res['tie_pool_r2zero']))
        if float(meta['k']) > 0 and float(case.r) == 0.0:
            rzero_cases.append(fn)
        if res['cases_r2_underflow']:
            r2zero_cases.append((fn, sat, dtstr(case.dtype), res['tie_pool'],
                                 res['hits']))
        # 差分（四对）
        for label, (A, B) in (
                ('le_vs_lt', ('spec', 'lt')),
                ('glo_vs_loc', ('spec', 'loc')),
                ('first_vs_last', ('spec', 'last')),
        ):
            ns, ne, nq = diff_mats(out[A], out[B], case.k)
            pairs[label + '_slots'] += ns
            pairs[label + '_elems'] += ne
            pairs[label + '_queries'] += nq
            if ns:
                pairs[label + '_cases'] += 1
                ps = by_sat.setdefault(sat, Counter())
                ps[label + '_slots'] += ns
                ps[label + '_elems'] += ne
    return dict(agg=agg, by_sat=by_sat, pairs=pairs, tie_cases=tie_cases,
                r2zero_cases=r2zero_cases, rzero_cases=rzero_cases,
                ncases=len(cases), ndeg=ndeg, index=idx)


def dtstr(dt):
    return str(dt)


def fmt_agg(name, agg, pairs, ncases, ndeg):
    L = []
    P = L.append
    P('=== %s : %d 用例（退化 N/M/K==0: %d）' % (name, ncases, ndeg))
    P('  扫描对（query x 全 x 数组）        pairs_all = %-12d  池内 pairs_pool = %d'
      % (agg['pairs_all'], agg['pairs_pool']))
    P('  d2 == r2 精确相等（全数组）        tie_all      = %-8d (= %.6g%% of pairs_all)'
      % (agg['tie_all'], pct(agg['tie_all'], agg['pairs_all'])))
    P('     其中 r2 > 0                      tie_all_r2gt0 = %d' % agg['tie_all_r2gt0'])
    P('     其中 r2 == 0（r=0 或下溢）       tie_all_r2zero= %d' % agg['tie_all_r2zero'])
    P('  d2 == r2 精确相等（扫描池内）      tie_pool     = %d  (r2>0: %d, r2==0: %d)'
      % (agg['tie_pool'], agg['tie_pool_r2gt0'], agg['tie_pool_r2zero']))
    P('  |d2-r2| <= 1e-12（全数组 / 池内）  %d / %d' % (agg['near1e12_all'], agg['near1e12_pool']))
    P('  |d2-r2| <= 1e-6（池内）            %d' % agg['near1e6_pool'])
    P('  相对容差 1e-6（池内）              %d' % agg['near_rel1e6_pool'])
    P('  --- 输出级差分 ---')
    for lbl, txt in (('le_vs_lt', '<=  vs  <      '),
                     ('glo_vs_loc', 'j==i vs 批内号 '),
                     ('first_vs_last', 'first-K vs last-K')):
        P('  %s  槽 %-8d 元素 %-8d 查询 %-6d 用例 %d'
          % (txt, pairs[lbl + '_slots'], pairs[lbl + '_elems'],
             pairs[lbl + '_queries'], pairs[lbl + '_cases']))
    P('  --- 命中数分布（spec 窗/剔除）---')
    P('  评估查询数 %d' % agg['queries_eval'])
    P('  hits >= K : %d (%.4f%%)   == K : %d   == K+1 : %d   > K : %d   == 0 : %d'
      % (agg['q_hits_ge_k'], pct(agg['q_hits_ge_k'], agg['queries_eval']),
         agg['q_hits_eq_k'], agg['q_hits_eq_k1'], agg['q_hits_gt_k'],
         agg['q_hits_0']))
    P('  平均命中 hits/query = %.3f   被剔自身对 global=%d local=%d'
      % (agg['hits'] / max(agg['queries_eval'], 1), agg['excl_global'], agg['excl_local']))
    P('  r<=0 用例 %d（其中 r==0: %d）; r>0 但 r2 下溢为 0 的用例 %d'
      % (agg['cases_r_lt0'], agg['cases_r_eq0'], agg['cases_r2_underflow']))
    return L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', default='all')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--out', default=os.path.join(HERE, 'audit_out.txt'))
    a = ap.parse_args()

    names = list(CORPORA) if a.corpus == 'all' else [a.corpus]
    lines = []
    def P(*s):
        lines.append(' '.join(str(x) for x in s))
        print(*s)

    for nm in names:
        d = CORPORA[nm]
        r = run_corpus(nm, d, a.limit)
        P('')
        for ln in fmt_agg(nm, r['agg'], r['pairs'], r['ncases'], r['ndeg']):
            P(ln)
        P('  --- 按 sat 类别 ---')
        order = ['sat', 'sparse', 'edge', 'old', 'other']
        for sat in order:
            if sat not in r['by_sat']:
                continue
            s = r['by_sat'][sat]
            P('  [%s] cases=%d queries_eval=%d hits>=K=%d (%.2f%%) ==K=%d ==K+1=%d >K=%d'
              % (sat, s['cases'], s['queries_eval'], s['q_hits_ge_k'],
                 pct(s['q_hits_ge_k'], s['queries_eval']), s['q_hits_eq_k'],
                 s['q_hits_eq_k1'], s['q_hits_gt_k']))
            P('        tie_all=%d tie_pool=%d | le_vs_lt slots=%d elems=%d | glo_vs_loc slots=%d elems=%d'
              % (s['tie_all'], s['tie_pool'], s['le_vs_lt_slots'],
                 s['le_vs_lt_elems'], s['glo_vs_loc_slots'], s['glo_vs_loc_elems']))
        if r['tie_cases']:
            P('  --- 有精确边界 tie 的用例（最多 12 条）---')
            for t in r['tie_cases'][:12]:
                P('   %s [%s] r=%-12g tie_all=%-6d tie_pool=%-6d (r2>0: %d, r2==0: %d)' % t)
            P('   合计 %d 条用例含 tie（占非退化用例 %.2f%%）'
              % (len(r['tie_cases']), pct(len(r['tie_cases']), r['ncases'] - r['ndeg'])))
        if r['r2zero_cases']:
            tot_t = sum(x[3] for x in r['r2zero_cases'])
            P('  --- r>0 但 r*r 下溢为 0（r=1e-30）的用例 %d 条，池内 d2==0 的 tie 合计 %d ---'
              % (len(r['r2zero_cases']), tot_t))
            for t in r['r2zero_cases'][:12]:
                P('   %s [%s] %s tie_pool=%d hits=%d' % t)
        if r['rzero_cases']:
            P('  r == 0 的非退化用例 %d 条' % len(r['rzero_cases']))

    # ---------------- 构造探针 ----------------
    P('')
    P('================ 构造探针 ================')
    work = os.path.join(HERE, 'work')
    os.makedirs(work, exist_ok=True)

    # (a) ignore_same_index liveness：同一点集 + 两套不同的批切法
    case = probe_samepoints_multibatch()
    meta = dict(n=case.x.shape[0], m=case.y.shape[0], d=case.x.shape[1],
                k=case.k, ign=1, dtype=case.dtype,
                bx=case.ptr_x.size - 1, by=case.ptr_y.size - 1, degenerate=False,
                d2pairs=0)
    res, out = analyze(case, meta)
    P('[a] 同点集不同批切法探针 (N=M=24, D=2, bx=2 by=2, K=8, r=1.0, ign=1)')
    P('    px=%s py=%s' % (list(case.ptr_x), list(case.ptr_y)))
    P('    hits=%d  被剔自身对 global=%d local=%d'
      % (res['hits'], res['excl_global'], res['excl_local']))
    ns, ne, nq = diff_mats(out['spec'], out['loc'], case.k)
    P('    全局号 vs 批内号：槽 %d / 元素 %d / 查询 %d  （>0 ⇒ 分支活着）'
      % (ns, ne, nq))
    R.dump_case(case, os.path.join(work, 'probe_samepoints_pxne.py.txt'))
    P('    用例写出: build/drawaudit/work/probe_samepoints_pxne.py.txt')
    # 顺带证明 gen_case(same_points=True) 是假阴性探针
    csp = R.gen_case(20261118, 24, 24, d=2, bx=2, by=2, k=8, r=1.0,
                     ignore_same=True, dtype='f32', same_points=True)
    msp = dict(n=24, m=24, d=2, k=8, ign=1, dtype='f32', bx=2, by=2,
               degenerate=False, d2pairs=0)
    rsp, osp = analyze(csp, msp)
    ns2, ne2, nq2 = diff_mats(osp['spec'], osp['loc'], csp.k)
    P('    [对照] gen_case(same_points=True) 探针（ptr_y 强制 = ptr_x）：槽 %d / 元素 %d'
      % (ns2, ne2))
    R.dump_case(csp, os.path.join(work, 'probe_samepoints_gencase.txt'))

    # (b) 整型坐标探针：边界 tie 在"整型网格"数据上的密度
    P('[b] 整型网格坐标探针（判题若用整型坐标，d2==r*r 就不是零测集）')
    for rv in (1.0, 2.0, 1.5):
        c2 = probe_integer_grid(r=rv)
        m2 = dict(n=c2.x.shape[0], m=c2.y.shape[0], d=2, k=c2.k, ign=0,
                  dtype='f32', bx=1, by=1, degenerate=False, d2pairs=0)
        rr, oo = analyze(c2, m2)
        ns, ne, nq = diff_mats(oo['spec'], oo['lt'], c2.k)
        P('    N=64 M=16 D=2 坐标∈{0..3}^2 r=%-4g  r2=%-8g pairs_all=%d tie_all=%d (%.2f%%)'
          % (rv, float(f32(rv) * f32(rv)), rr['pairs_all'], rr['tie_all'],
             pct(rr['tie_all'], rr['pairs_all'])))
        P('        <= vs < : 槽 %d / 元素 %d / 查询 %d' % (ns, ne, nq))

    # (c)/(d) r>0 但 r2 下溢：golden 门控看 r>0，看 r2>0 的实现会整段漏
    P('[c] r=1e-30（r>0、r*r 下溢为 0）golden 门控探针')
    for shift, ign in ((0, 0), (1, 1)):
        c3 = probe_tiny_r(shared_shift=shift, ign=ign)
        m3 = dict(n=8, m=8, d=2, k=4, ign=ign, dtype='f32', bx=1, by=1,
                  degenerate=False, d2pairs=0)
        rr, oo = analyze(c3, m3)
        g = R.golden(c3, CELLS['spec'])
        filled = int((g[0] >= 0).sum())
        P('    shift=%d ign=%d : tie_pool(d2==r2==0)=%d  golden 填充槽=%d  hits(spec)=%d'
          % (shift, ign, rr['tie_pool'], filled, rr['hits']))
        R.dump_case(c3, os.path.join(work, 'probe_tinyr_shift%d_ign%d.txt'
                                     % (shift, ign)))

    # (e) 我的手工语义 vs 冻结 oracle：四格逐元素交叉验证
    P('[e] 与本仓冻结 oracle 的交叉验证（radius_ref.golden，四格）')
    for nm in names:
        cases = CL.list_cases(CORPORA[nm])
        step = max(1, len(cases) // 40)
        bad = 0
        checked = 0
        for fn in cases[::step]:
            case, meta = CL.load(os.path.join(CORPORA[nm], fn))
            if meta['degenerate']:
                continue
            res, out = analyze(case, meta)
            for key in ('spec', 'lt', 'loc', 'last'):
                want = R.golden(case, CELLS[key])
                got = out[key]
                if got.shape != want.shape or not np.array_equal(got, want):
                    bad += 1
                    if bad <= 3:
                        P('    !! %s %s 与 golden[%s] 不一致' % (nm, fn, key))
            checked += 1
        P('    %s : 抽查 %d 条 x 4 格，不一致 %d' % (nm, checked, bad))


    with io.open(a.out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n-> %s' % a.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
