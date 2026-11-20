#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 v12/v15/v21/v22/v23 的 kernel 语义 1:1 搬到 numpy，然后与 build/golden_radius.py
的 golden 变体族两两对拍，输出"每个槽位一字不差"的矩阵。

为什么要自己搬一遍 kernel：
  tools/radius_hostsim.py 的 run_kernel 只抽 [CORE-BEGIN]..[CORE-END] 段，并且
  **从不设置 RadiusCoreArgs::seg**（默认 false）⇒ 对 v21/v22/v23 它只跑"非 seg
  兜底路径"（全量窗 + 全局剔除），ign 分支一次都没被验证。v21/v22 的差别只在
  CORE 段之外的 SetTiling，hostsim 根本看不到。所以离线对拍器不能当"ign 语义"的判据，
  这里按源码逐行搬（文件头注释标明每个变体的真实判据）。

kernel 语义（读源码得到的真实行为，见报告 §1）：
  v12 : 全量窗 [0,N) + ign 时全局 j==i 剔除
  v15 : 全量窗 + ign 只在 x/y 是同一块 GM 指针时生效（真机 x/y 独立 ⇒ 实际不剔除）
  v21 : ign 时批内窗 + 批内序号剔除 (j-px[b]) == (i-py[b])；非 ign 时全量窗
  v22 : ign 时批内窗 + **完全不剔除**；非 ign 时全量窗（与 v21 同码，SetTiling 里 ignSame=false）
  v23 : ign 时批内窗 + 剔除判据 **(j - px[b]) == i**（v23 源码 bug，见报告 §2）；
        非 ign 时全量窗 + 全局 j==i
  v23fix : 本报告提出的"修正版 v23"：批内窗 + 全局 j==i（= 规格逐字版 impl）
  full_noexcl : 全量窗 + 不剔除

用法：python build/run_matrix.py [--out build/radius_matrix.json]
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from golden_radius import (  # noqa: E402
    VARIANTS, impl, _as_f32, _batch_of, _x_window, _d2,
)
from gen_multi_batch import (  # noqa: E402
    gen_case, tune_radius, fill_count, make_grid, OBSERVED_PRECISION,
)


# ---------------------------------------------------------------- kernels ---
def _kcore(x, y, px, py, r, K, ign, *, seg, excl, pair='y'):
    """kernel 公共扫描器；excl in {None,'global','local','shifted'}。

    pair='y'：batch 号取 i 落在 y 的哪个 batch（v21/v22/v23 源码的行为）；
    pair='x'：batch 号取 i 落在 x 的哪个 batch（假设检验用）。
    """
    xf = _as_f32(x)
    yf = _as_f32(y)
    px = np.asarray(px, dtype=np.int64)
    py = np.asarray(py, dtype=np.int64)
    M = int(yf.shape[0])
    N = int(xf.shape[0])
    K = int(K)
    out = np.full((2, max(M * K, 0)), -1, dtype=np.int64)
    if K <= 0 or M <= 0:
        return out
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    if not (r32 > 0.0):
        return out
    for i in range(M):
        if seg:
            if pair == 'x':
                if i >= N:
                    xb, xe = 0, 0
                else:
                    b = _batch_of(i, px)
                    xb, xe = _x_window(b, px)
            else:
                b = _batch_of(i, py)
                xb, xe = _x_window(b, px)
        else:
            xb, xe = 0, N
        if xe <= xb:
            continue
        d2 = _d2(xf[xb:xe], yf[i])
        ok = d2 <= r2
        j = np.arange(xb, xe, dtype=np.int64)
        if ign and excl is not None:
            if excl == 'global':
                ok &= (j != i)
            elif excl == 'local':
                b = _batch_of(i, py)
                ok &= ((j - xb) != (i - int(py[b])))
            elif excl == 'shifted':
                # v23 源码：调用时传 (i, segOff=px[b], xe, yb=0)，扫描器里判 (j-xb)==(i-yb)
                # ⇒ j - px[b] == i ⇒ 剔的是 j == i + px[b]
                b = _batch_of(i, py)
                xb0 = int(px[b]) if (b + 1 < px.size) else 0
                ok &= ((j - xb0) != i)
            else:
                raise ValueError(excl)
        idx = np.nonzero(ok)[0][:K]
        cnt = int(idx.size)
        if cnt:
            slot = i * K
            out[0, slot:slot + cnt] = i
            out[1, slot:slot + cnt] = xb + idx
    return out


def k_v12(x, y, px, py, r, K, ign):
    return _kcore(x, y, px, py, r, K, ign, seg=False, excl='global')


def k_v15(x, y, px, py, r, K, ign):
    # 真机 x/y 是两块独立 GM ⇒ same_xy_ = false ⇒ ignSame 被关掉
    return _kcore(x, y, px, py, r, K, ign, seg=False, excl=None)


def k_full_noexcl(x, y, px, py, r, K, ign):
    return _kcore(x, y, px, py, r, K, ign, seg=False, excl=None)


def k_v21(x, y, px, py, r, K, ign):
    return _kcore(x, y, px, py, r, K, ign, seg=bool(ign), excl='local' if ign else 'global')


def k_v22(x, y, px, py, r, K, ign):
    return _kcore(x, y, px, py, r, K, ign, seg=bool(ign), excl=None)


def k_v23(x, y, px, py, r, K, ign):
    return _kcore(x, y, px, py, r, K, ign, seg=bool(ign),
                  excl='shifted' if ign else 'global')


def k_v23fix(x, y, px, py, r, K, ign):
    return _kcore(x, y, px, py, r, K, ign, seg=bool(ign), excl='global')


def k_v22_xbatch(x, y, px, py, r, K, ign):
    # 假设检验用：批号取"i 落在 x 的哪个 batch"，其余同 v22（不剔除）
    return _kcore(x, y, px, py, r, K, ign, seg=bool(ign), excl=None, pair='x')


def k_xbatch_global(x, y, px, py, r, K, ign):
    # 假设检验用：x-batch 窗 + 全局 j==i（若 golden 是 impl_xbatch，这一列应 =1.0）
    return _kcore(x, y, px, py, r, K, ign, seg=bool(ign), excl='global', pair='x')


KERNELS = {
    'v12': k_v12,
    'v15': k_v15,
    'v21': k_v21,
    'v22': k_v22,
    'v23': k_v23,
    'v23fix': k_v23fix,
    'v22_xbatch': k_v22_xbatch,
    'xbatch_global': k_xbatch_global,
    'full_noexcl': k_full_noexcl,
}
# 题目里说的"我的 6 种变体"（v23fix 起是额外诊断列）
PARENT_KERNELS = ['v12', 'v15', 'v21', 'v22', 'v23', 'full_noexcl']

GOLDEN_ORDER = ['impl', 'impl_local_skip', 'impl_postfilter',
                'impl_nobatch', 'impl_diag_mask', 'impl_postfilter_full',
                'impl_xbatch', 'impl_xbatch_noexcl']
GOLDEN_LABEL = {
    'impl': 'impl（规格逐字：批内窗+全局j==i+first-K前置）',
    'impl_local_skip': 'impl_local_skip（批内序号剔除）',
    'impl_postfilter': 'impl_postfilter（批内窗+先收K再删自配对/不补齐）',
    'impl_nobatch': 'impl_nobatch（全量窗+全局剔除）',
    'impl_diag_mask': 'impl_diag_mask（全量窗+对角inf）',
    'impl_postfilter_full': 'impl_postfilter_full（全量窗+后置删自配对）',
    'impl_xbatch': 'impl_xbatch（x-batch 取批号+全局剔除）',
    'impl_xbatch_noexcl': 'impl_xbatch_noexcl（x-batch 取批号+不剔除）',
}


# --------------------------------------------------------------- metrics ---
def metrics(golden, kern):
    g = np.asarray(golden)
    k = np.asarray(kern)
    E = g.shape[1]
    if E == 0:
        return {'slot': 1.0, 'elem': 1.0, 'fill_g': 0, 'fill_k': 0,
                'both_fill': 0, 'slot_where_golden_fill': 1.0}
    slot = float(np.mean((g[0] == k[0]) & (g[1] == k[1])))
    elem = float(np.mean(g == k))
    fg = fill_count(g)
    fk = fill_count(k)
    gf = g[0] != -1
    both = int(np.count_nonzero(gf & (k[0] != -1)))
    # golden 填充槽里，kernel 也一字不差的比例（衡量"填的位置/内容"）
    if fg:
        sw = float(np.count_nonzero(gf & (g[0] == k[0]) & (g[1] == k[1])) / fg)
    else:
        sw = 1.0
    return {'slot': slot, 'elem': elem, 'fill_g': fg, 'fill_k': fk,
            'both_fill': both, 'slot_where_golden_fill': sw}


def _max_fill(case, K):
    """r→∞ 时该用例的填充槽位上限：sum_i min(|x 的配对 batch|, K)。"""
    px = case['ptr_x']
    py = case['ptr_y']
    M = case['meta']['M']
    total = 0
    for i in range(M):
        b = _batch_of(i, py)
        xb, xe = _x_window(b, px)
        total += min(max(xe - xb, 0), K)
    return total


# ------------------------------------------------------------------ main ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(HERE, 'radius_matrix.json'))
    ap.add_argument('--md', default=os.path.join(HERE, 'matrix_tables.md'))
    a = ap.parse_args()

    cases = make_grid()
    # 主矩阵两组（题目要求 M=75,K=32 与 M=150,K=64 各一组）+ 同点集/空批/二维补充
    primary = ['A_cloud_B6', 'B_cloud_B8']
    secondary = ['A_same_B3', 'A_same_B4', 'A_cloud_B4', 'B_same_B4', 'edge_d2']

    report = {'cases': {}, 'primary': primary, 'observed': OBSERVED_PRECISION}

    # ---- 1) 矩阵：固定 r（用 impl 标定到 50% 填充），所有变体同一 r 下对拍
    for name, case in cases.items():
        K = case['K']
        M = case['meta']['M']
        E = M * K
        mf = _max_fill(case, K)
        target = int(round(0.50 * min(E, mf)))
        r, f = tune_radius(case, impl, target)
        outs = {g: VARIANTS[g](case['x'], case['y'], case['ptr_x'], case['ptr_y'],
                               r, K, case['ign']) for g in GOLDEN_ORDER}
        kouts = {k: KERNELS[k](case['x'], case['y'], case['ptr_x'], case['ptr_y'],
                               r, K, case['ign']) for k in KERNELS}
        mat = {}
        for g in GOLDEN_ORDER:
            mat[g] = {}
            for k in KERNELS:
                mat[g][k] = metrics(outs[g], kouts[k])
        report['cases'][name] = {
            'meta': case['meta'], 'r': float(r), 'target_fill': target,
            'impl_fill': int(f), 'E': int(E), 'max_fill': int(mf),
            'golden_fill': {g: fill_count(outs[g]) for g in GOLDEN_ORDER},
            'kernel_fill': {k: fill_count(kouts[k]) for k in KERNELS},
            'matrix': mat,
        }
        print('[matrix] %-12s M=%d K=%d mode=%s r=%.4f target=%d impl_fill=%d'
              % (name, M, K, case['meta']['mode'], r, target, f))

    # ---- 2) 1095 复现实验：每个 golden 变体各自标定到"填 1095 槽"，再看各 kernel 的
    #         element-wise precision（= 判题 precision 口径），与真机 5 个读数比 L1。
    obs_names = ['v12', 'v15', 'v21', 'v22', 'v23']
    obs = np.array([OBSERVED_PRECISION[n] for n in obs_names])
    repro = []
    for name, case in cases.items():
        K = case['K']
        M = case['meta']['M']
        if M * K != 2400:
            continue
        for g in GOLDEN_ORDER:
            r, f = tune_radius(case, VARIANTS[g], 1095)
            if abs(f - 1095) > 12:      # 目标不可达，跳过
                continue
            row = {'case': name, 'golden': g, 'r': float(r), 'golden_fill': int(f),
                   'M': M, 'B': case['meta']['B'], 'mode': case['meta']['mode'],
                   'fills': {}, 'prec': {}}
            for k in PARENT_KERNELS:
                out = KERNELS[k](case['x'], case['y'], case['ptr_x'], case['ptr_y'],
                                 r, K, case['ign'])
                g_out = VARIANTS[g](case['x'], case['y'], case['ptr_x'], case['ptr_y'],
                                    r, K, case['ign'])
                row['fills'][k] = fill_count(out)
                row['prec'][k] = metrics(g_out, out)['elem']
            pv = np.array([row['prec'][k] for k in obs_names])
            row['l1_to_observed'] = float(np.abs(pv - obs).sum())
            row['max_abs_err'] = float(np.abs(pv - obs).max())
            repro.append(row)
    report['repro'] = repro
    if repro:
        best = sorted(repro, key=lambda z: z['l1_to_observed'])[:8]
        print('\n[repro] 1095 填充 + 真机 precision 向量最接近的 8 个 (golden, 数据) 组合:')
        print('  %-12s %-22s %-6s %4s %6s  %s  L1'
              % ('case', 'golden', 'mode', 'B', 'r', 'prec[v12,v15,v21,v22,v23]'))
        for z in best:
            pv = [z['prec'][k] for k in obs_names]
            print('  %-12s %-22s %-6s %4d %6.3f  %s  %.3f'
                  % (z['case'], z['golden'], z['mode'], z['B'], z['r'],
                     ' '.join('%.3f' % v for v in pv), z['l1_to_observed']))

    with open(a.out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print('\n[wrote]', a.out)

    # ---- 3) markdown 表
    lines = []
    for name in primary + secondary:
        if name not in report['cases']:
            continue
        c = report['cases'][name]
        m = c['meta']
        lines.append('### %s（M=%d, N=%d, K=%d, B=%d, mode=%s, D=%d, r=%.4f，impl 填充 %d/%d）'
                     % (name, m['M'], m['N'], m['K'], m['B'], m['mode'], m['D'],
                        c['r'], c['impl_fill'], c['E']))
        lines.append('')
        lines.append('**每槽位一字不差比例（slot-match）** 行=golden，列=kernel')
        lines.append('')
        cols = ['v12', 'v15', 'v21', 'v22', 'v23', 'v23fix',
                'v22_xbatch', 'xbatch_global', 'full_noexcl']
        lines.append('| golden \\ kernel | ' + ' | '.join(cols) + ' |')
        lines.append('|---|' + '|'.join(['---:'] * len(cols)) + '|')
        for g in GOLDEN_ORDER:
            cells = ['%.4f' % c['matrix'][g][k]['slot'] for k in cols]
            lines.append('| %s | %s |' % (g, ' | '.join(cells)))
        lines.append('')
        lines.append('**判题口径：逐元素 precision（2×M×K 个 int64 逐元素比）**')
        lines.append('')
        lines.append('| golden \\ kernel | ' + ' | '.join(cols) + ' |')
        lines.append('|---|' + '|'.join(['---:'] * len(cols)) + '|')
        for g in GOLDEN_ORDER:
            cells = ['%.4f' % c['matrix'][g][k]['elem'] for k in cols]
            lines.append('| %s | %s |' % (g, ' | '.join(cells)))
        lines.append('')
        lines.append('**填充槽数**（E=%d）：golden: %s；kernel: %s'
                     % (c['E'],
                        ', '.join('%s=%d' % (g, c['golden_fill'][g]) for g in GOLDEN_ORDER),
                        ', '.join('%s=%d' % (k, c['kernel_fill'][k]) for k in KERNELS)))
        lines.append('')
    with open(a.md, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines))
    print('[wrote]', a.md)


if __name__ == '__main__':
    main()
