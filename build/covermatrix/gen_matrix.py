# -*- coding: utf-8 -*-
"""build/covermatrix/gen_matrix.py —— Radius 本地用例矩阵生成器（覆盖式，确定性）

为什么要有这个文件
------------------
`tools/radius_hostsim.py --all` 现场生成的 519 条本地用例分布极窄（实测见 REPORT.md），
导致一批分支在本地是**永不可达的死代码**。本脚本生成一份**每一维都取到边界**的矩阵：

    K  : 1,2,3,4,5,7,8,9,16,17,32,63,64,65,129      （含 64/65、8 的倍数/非倍数）
    M  : 0,1,2,3,4,7,8,9,40,257
    N  : 0,1,2,9,64,257,4096
    D  : 2,3
    r  : 0, 1e-30, 0.5, 1.0, 1e9                    （r2 下溢 / 单位 / 饱和）
    dt : fp32, fp16
    ign: 0, 1
    bx : 1,2,3,5      by : 1,2,3,5                  （含 bx != by）
    bpat: none/lead/mid/trail/nonuniform            （前导/中间/尾随空批 + ptr 非等分）
    sat : sparse/sat/edge                           （零候选 / 候选数>>K / d^2 恰好==r^2）

输出格式**逐字复用** `tools/radius_hostsim.py` 的 `--io-case` 读入格式
（与 `build/check_v211/mk_cases.py` 的 dump 完全一致，7 个 token 组）：

    line1: N M D K IGN DTYPE          DTYPE = f32 | f16
    line2: R_HEX                      float.hex()（C 端 strtod 能读）
    line3: BX BY
    line4: ptr_x[0..BX]               空格分隔
    line5: ptr_y[0..BY]
    line6: X_HEX                      原始小端字节的连续十六进制；空则 "-"
    line7: Y_HEX

两种产出（同一份种子，完全确定）：
    python build/covermatrix/gen_matrix.py            # 默认：贪心两两覆盖的最小覆盖集
    python build/covermatrix/gen_matrix.py --full     # 全集（默认 1800 条，可 --target 调）

写盘一律 newline='\\n'（Windows 上必须，见 AGENTS.md §7 1b）。
"""

import argparse
import collections
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DEFAULT = os.path.join(ROOT, 'build', 'covermatrix', 'cases')
OLD_INDEX = os.path.join(ROOT, 'build', 'check_v211', 'cases', 'index.tsv')

SEED = 20261117

# --------------------------------------------------------------------------
# 维度表：每个轴的值列表即为"边界取值表"。pairwise 覆盖也按这些轴做。
# --------------------------------------------------------------------------
AXES = [
    # K=0 不是题面给的边界值，但它是 kernel 里 4 处守卫的触发点（`td_.k == 0u`），
    # 旧 519 里恰好有 1 条；不带 0 会把那个分支从"真假都有"退化成"恒真"。
    ('K',    [0, 1, 2, 3, 4, 5, 7, 8, 9, 16, 17, 32, 63, 64, 65, 129]),
    ('M',    [0, 1, 2, 3, 4, 7, 8, 9, 40, 257]),
    ('N',    [0, 1, 2, 9, 64, 257, 4096]),
    ('r',    [0.0, 1e-30, 0.5, 1.0, 1e9]),
    ('dt',   [0, 1]),                       # 0 = f32, 1 = f16
    ('ign',  [0, 1]),
    ('bx',   [1, 2, 3, 5]),
    ('by',   [1, 2, 3, 5]),
    ('patx', ['none', 'lead', 'mid', 'trail', 'nonuniform']),
    ('paty', ['none', 'lead', 'mid', 'trail', 'nonuniform']),
    ('sat',  ['sparse', 'sat', 'edge']),
    ('D',    [2, 3]),
]
AXN = [a for a, _ in AXES]
AXV = dict(AXES)
NCH = len(AXES)
IDX = {a: i for i, a in enumerate(AXN)}
DT_LABEL = {0: 'f32', 1: 'f16'}


def f32(x):
    """舍入到 float32（模拟 host 侧 r*r 与 kernel 里的 float 运算）。"""
    return struct.unpack('<f', struct.pack('<f', x))[0]


def vals(key):
    """索引元组 -> 各轴实值 dict。"""
    return {a: AXV[a][i] for a, i in zip(AXN, key)}


# --------------------------------------------------------------------------
# 可行性：某些组合在题面/核语义下无意义（例如 N=0 却要求"饱和"）
# --------------------------------------------------------------------------
def _bpat_ok(npts, nb, pat):
    """把 npts 个点分成 nb 个批，按 pat 摆空批；返回失败原因或 None。"""
    if nb < 1:
        return 'nb<1'
    if npts == 0:
        # 0 点：任何批数都合法（ptr 全等，天然是"空批"）
        return None
    if pat == 'none':
        if npts < nb:
            return 'none: npts<nb'
        return None
    if pat in ('lead', 'trail'):
        if nb < 2:
            return '%s: nb<2' % pat
        return None
    if pat == 'mid':
        if nb < 3:
            return 'mid: nb<3'
        return None
    if pat == 'nonuniform':
        if nb < 2:
            return 'nonuniform: nb<2'
        if npts < nb:
            return 'nonuniform: npts<nb'
        return None
    return 'bad pat %r' % pat


def _sat_box(r):
    """饱和用例的坐标盒半径：0.25r，但 fp16 不能超过 1024（否则 inf）。"""
    return min(0.25 * abs(r), 1024.0)


def feasible(key):
    """返回 (ok, reason)。reason 只在 ok=False 时有意义。"""
    c = vals(key)
    N, M, K, r = c['N'], c['M'], c['K'], c['r']
    bx, by, sat, D = c['bx'], c['by'], c['sat'], c['D']
    if D not in (2, 3):
        return False, 'D'
    why = _bpat_ok(N, bx, c['patx']) or _bpat_ok(M, by, c['paty'])
    if why:
        return False, why
    r2 = f32(r * r)
    if sat == 'sat':
        if r2 <= 0.0:
            return False, 'sat: r2==0（无候选，谈不上饱和）'
        if N < 2 * K + 8:
            return False, 'sat: N<2K+8（候选数不满足 >> K）'
        box = _sat_box(r)
        maxd2 = D * 4.0 * box * box          # 盒内两点最大距离平方
        if f32(maxd2) >= r2 * 0.9:
            return False, 'sat: 盒太大，不能保证全部命中'
    elif sat == 'sparse':
        if N < 0:
            return False, 'sparse: N<0'
        if f32(r2) >= 50.0:
            return False, 'sparse: r2>=50（远处点会被半径吃掉）'
    elif sat == 'edge':
        if r not in (0.5, 1.0):
            return False, 'edge: r 必须是 0.5/1.0（要 d^2 恰好可表示地 == r^2）'
        if N < 1:
            return False, 'edge: N<1'
    else:
        return False, 'sat'
    return True, ''


# --------------------------------------------------------------------------
# 单条用例的数据构造
# --------------------------------------------------------------------------
def _lcg(seed):
    s = seed & 0xFFFFFFFF
    while True:
        s = (1103515245 * s + 12345) & 0x7FFFFFFF
        yield s / float(0x7FFFFFFF)


def _rand_box(gen, n, d, half):
    """n*d 个坐标，均匀落在 [-half, half]^d。"""
    return [round((next(gen) * 2.0 - 1.0) * half, 6) for _ in range(n * d)]


def build_ptr(npts, nb, pat):
    """把 [0, npts] 切成 nb 段（含空批）。返回长度 nb+1 的 ptr 列表。"""
    ptr = [0]
    if nb == 1:
        return [0, npts]
    if pat == 'none':
        base, rem = divmod(npts, nb)
        for b in range(nb):
            ptr.append(ptr[-1] + base + (1 if b < rem else 0))
        return ptr
    if pat == 'nonuniform':
        base, rem = divmod(npts, nb)
        sizes = [base + (1 if b < rem else 0) for b in range(nb)]
        # 把后半批的规模挪给第一批：保证"非等分"且不出现空批
        for b in range(1, nb):
            take = sizes[b] // 2
            sizes[b] -= take
            sizes[0] += take
        for b in range(nb):
            ptr.append(ptr[-1] + sizes[b])
        return ptr
    # 空批形态
    if pat == 'lead':
        empty = 0
    elif pat == 'trail':
        empty = nb - 1
    else:                                  # mid
        empty = nb // 2
    rest = nb - 1
    base, rem = divmod(npts, rest) if rest else (0, 0)
    sizes = [0 if b == empty else (base + (1 if b < rem else 0)) for b in range(nb)]
    # 上面 b<rem 的分配与空批位置错位，直接重算：把配额按非空批顺序发
    k = 0
    for b in range(nb):
        if b == empty:
            sizes[b] = 0
        else:
            sizes[b] = base + (1 if k < rem else 0)
            k += 1
    ptr = [0]
    for b in range(nb):
        ptr.append(ptr[-1] + sizes[b])
    return ptr


def build_xyz(c, seed):
    """返回 (xvals, yvals)，长度分别为 N*D / M*D。"""
    N, M, D, r, sat = c['N'], c['M'], c['D'], c['r'], c['sat']
    gen = _lcg(seed)
    if sat == 'sat':
        half = _sat_box(r)
        xv = _rand_box(gen, N, D, half)
        yv = _rand_box(gen, M, D, half)
    elif sat == 'sparse':
        # 所有点都远离原点：|coord| >= 50 ⇒ d^2 >= 2500 > r^2 (r <= 1.0)
        xv = []
        for t in range(N * D):
            sgn = 1.0 if (t % 2 == 0) else -1.0
            xv.append(sgn * (50.0 + (t % 97)))
        yv = [0.0] * (M * D)
    else:                                   # edge：一半点恰好落在 d^2 == r^2 上
        xv = []
        for i in range(N):
            for j in range(D):
                if j == 0:
                    xv.append(r if i % 2 == 0 else round(1.25 * r, 6))
                else:
                    xv.append(0.0)
        yv = [0.0] * (M * D)
    return xv, yv


def _encode(vals_, is_f16):
    if is_f16:
        buf = bytearray(2 * len(vals_))
        for i, v in enumerate(vals_):
            struct.pack_into('<e', buf, 2 * i, v)
        return bytes(buf)
    return struct.pack('<%df' % len(vals_), *vals_)


def _decode(raw, is_f16):
    n = len(raw) // (2 if is_f16 else 4)
    if is_f16:
        return list(struct.unpack('<%de' % n, raw))
    return list(struct.unpack('<%df' % n, raw))


def case_tags(c, px=None, py=None):
    """任务要求的 6 个标签 + 几个补充标签。空批标签按真实 ptr 判定。"""
    K, M, D = c['K'], c['M'], c['D']
    if px is None:
        px = build_ptr(c['N'], c['bx'], c['patx'])
    if py is None:
        py = build_ptr(c['M'], c['by'], c['paty'])
    has_empty = (any(px[i] == px[i + 1] for i in range(len(px) - 1)) or
                 any(py[i] == py[i + 1] for i in range(len(py) - 1)))
    tags = collections.OrderedDict()
    tags['kge64'] = 1 if K >= 64 else 0
    tags['align8'] = 1 if (M * K) % 8 == 0 else 0     # v213: tail = M*K % 8
    tags['emptyb'] = 1 if has_empty else 0
    tags['sat'] = 1 if c['sat'] == 'sat' else 0
    tags['dtype'] = DT_LABEL[c['dt']]
    tags['ign'] = c['ign']
    tags['bxneby'] = 1 if c['bx'] != c['by'] else 0
    tags['r2zero'] = 1 if f32(c['r'] * c['r']) == 0.0 else 0
    return tags


def tag_string(c, px=None, py=None):
    t = case_tags(c, px, py)
    return 'K%d_m%d_n%d_%s_ig%d_%dx%d_%s+%s_%s_d%d%s%s%s' % (
        c['K'], c['M'], c['N'], t['dtype'], c['ign'], c['bx'], c['by'],
        c['patx'], c['paty'], c['sat'], c['D'],
        '_k64' if t['kge64'] else '',
        '_a8' if t['align8'] else '',
        '_eb' if t['emptyb'] else '')


def make_case(key):
    """索引元组 -> 完整用例（含自检）。"""
    c = vals(key)
    ok, why = feasible(key)
    if not ok:
        raise ValueError('不可行组合: %r (%s)' % (c, why))
    px = build_ptr(c['N'], c['bx'], c['patx'])
    py = build_ptr(c['M'], c['by'], c['paty'])
    h = 0
    for n, i in enumerate(key):
        h = (h * 131 + i * 7919 + n * 1000003) & 0x7FFFFFFF
    xv, yv = build_xyz(c, h ^ SEED)
    is16 = bool(c['dt'])
    xbuf = _encode(xv, is16)
    ybuf = _encode(yv, is16)
    assert len(xbuf) == c['N'] * c['D'] * (2 if is16 else 4), 'x 字节数不符'
    assert len(ybuf) == c['M'] * c['D'] * (2 if is16 else 4), 'y 字节数不符'
    if c['sat'] == 'edge' and c['N'] > 0:
        _check_edge(xbuf, ybuf, is16, c)
    return c, px, py, xbuf, ybuf


def _check_edge(xbuf, ybuf, is16, c):
    """自检：edge 用例里必须真的存在一个 d^2 恰好 == r^2 的点。"""
    D = c['D']
    r2 = f32(c['r'] * c['r'])
    xv = _decode(xbuf, is16)
    yv = _decode(ybuf, is16) or [0.0] * D
    if len(xv) < D:
        return
    d2 = 0.0
    for j in range(D):
        q = f32(xv[j] - yv[j])
        d2 = f32(d2 + f32(q * q))
    if d2 != r2:
        raise AssertionError('edge 自检失败: d2=%r r2=%r (r=%r dt=%s)'
                             % (d2, r2, c['r'], DT_LABEL[c['dt']]))


# --------------------------------------------------------------------------
# 覆盖池：pairwise 块 + 确定性填充
# --------------------------------------------------------------------------
def pairs_of(key):
    """一条用例覆盖的"轴-值对"集合。"""
    s = set()
    for i in range(NCH):
        si = key[i]
        for j in range(i + 1, NCH):
            s.add((i, si, j, key[j]))
    return s


def fill_rand(base, skip, gen):
    """把除 skip 以外的轴按确定性随机流填满（比线性旋转的覆盖率高得多）。"""
    key = list(base)
    for i in range(NCH):
        if i in skip:
            continue
        m = len(AXV[AXN[i]])
        key[i] = int(next(gen) * m) % m
    return tuple(key)


def pairwise_pool(max_tries=800):
    """对每个轴对，产出 max(|Ai|,|Aj|) 条用例，使该轴对的所有值组合都出现。"""
    pool = []
    seen = set()
    unreached = []
    for i in range(NCH):
        ai, li = AXN[i], len(AXV[AXN[i]])
        for j in range(i + 1, NCH):
            aj, lj = AXN[j], len(AXV[AXN[j]])
            for t in range(max(li, lj)):
                base = [0] * NCH
                base[i] = t % li
                base[j] = t % lj
                got = None
                gen = _lcg(SEED ^ ((i + 1) * 1000003 + (j + 1) * 10007 + t * 131 + 7))
                for u in range(max_tries):
                    key = fill_rand(base, {i, j}, gen)
                    if feasible(key)[0]:
                        got = key
                        break
                if got is None:
                    unreached.append((ai, base[i], aj, base[j]))
                    continue
                if got not in seen:
                    seen.add(got)
                    pool.append(got)
    return pool, unreached


def random_fill(need, pool, seen):
    """确定性伪随机填充到 need 条（去重、只收可行组合）。"""
    rng = _lcg(SEED)
    out = []
    guard = 0
    while len(out) < need and guard < 400000:
        guard += 1
        key = tuple(int(next(rng) * len(AXV[a])) % len(AXV[a]) for a in AXN)
        if key in seen:
            continue
        if not feasible(key)[0]:
            continue
        seen.add(key)
        out.append(key)
    return out


def greedy_cover(pool):
    """贪心集合覆盖 + 反向删除，得到近似最小的两两覆盖集。"""
    sets = [(k, pairs_of(k)) for k in pool]
    universe = set()
    for _, s in sets:
        universe |= s
    remain = set(universe)
    chosen = []
    while remain:
        best, gain = None, 0
        for k, s in sets:
            g = len(s & remain)
            if g > gain:
                best, gain = k, g
        if best is None:
            break
        chosen.append(best)
        remain -= dict(sets)[best]
    # 反向删除：能删就删
    cnt = collections.Counter()
    for k in chosen:
        for p in dict(sets)[k]:
            cnt[p] += 1
    keep = list(chosen)
    for k in reversed(chosen):
        s = dict(sets)[k]
        if all(cnt[p] > 1 for p in s):
            for p in s:
                cnt[p] -= 1
            keep.remove(k)
    return keep, universe, remain


# --------------------------------------------------------------------------
# 写盘
# --------------------------------------------------------------------------
def write_case(path, N, M, D, K, ign, c, px, py, xbuf, ybuf):
    lines = [
        '%d %d %d %d %d %s' % (N, M, D, K, ign, DT_LABEL[c['dt']]),
        float(c['r']).hex(),
        '%d %d' % (c['bx'], c['by']),
        ' '.join(str(v) for v in px) + ' ',
        ' '.join(str(v) for v in py) + ' ',
        xbuf.hex() if xbuf else '-',
        ybuf.hex() if ybuf else '-',
    ]
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def old_matrix_stats(path):
    """读旧 519 的 index.tsv，统计每一维实测取值（用于 REPORT 的对比表）。"""
    if not os.path.exists(path):
        return None
    rows = []
    with open(path, 'r', encoding='utf-8') as f:
        for ln in f:
            t = ln.rstrip('\n').split('\t')
            if len(t) >= 11:
                rows.append(t)
    st = {}
    st['n'] = len(rows)
    for name, col in (('N', 2), ('M', 3), ('D', 4), ('K', 5), ('ign', 6),
                      ('dt', 7), ('r', 8), ('bx', 9), ('by', 10)):
        st[name] = collections.Counter(r[col] for r in rows)
    st['bx_ne_by'] = sum(1 for r in rows if r[9] != r[10])
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--full', action='store_true', help='出全集（默认只出两两覆盖集）')
    ap.add_argument('--target', type=int, default=1800, help='--full 的目标条数（1500-3000）')
    ap.add_argument('--out', default=OUT_DEFAULT)
    ap.add_argument('--compare-old', default=OLD_INDEX,
                    help='旧用例 index.tsv，用来印"哪些边界值以前一条都没有"')
    ap.add_argument('--limit', type=int, default=0, help='只为调试：最多写多少条')
    a = ap.parse_args()

    print('== 维度 ==')
    for name, vs in AXES:
        print('  %-5s %s' % (name, vs))
    space = 1
    for _, vs in AXES:
        space *= len(vs)
    print('  全维组合空间 = %d' % space)

    pool, unreached = pairwise_pool()
    seen = set(pool)
    print('== pairwise 块: %d 条（不可达值对 %d 个）==' % (len(pool), len(unreached)))
    for u in unreached[:20]:
        print('   不可达: %s=%s × %s=%s' % (u[0], AXV[u[0]][u[1]], u[2], AXV[u[2]][u[3]]))

    universe = set()
    for k in pool:
        universe |= pairs_of(k)
    print('  覆盖到的值对 = %d' % len(universe))

    if a.full:
        extra = random_fill(a.target - len(pool), pool, seen)
        full = pool + extra
        print('== 全集: pairwise %d + 填充 %d = %d 条 ==' % (len(pool), len(extra), len(full)))
        chosen = full
    else:
        chosen, universe2, remain = greedy_cover(pool)
        print('== 两两最小覆盖集: %d 条，覆盖 %d/%d 值对（缺 %d）=='
              % (len(chosen), len(universe2 - remain), len(universe2), len(remain)))
        # 覆盖集里若还缺值对，从池里把那几个补上（保证 100%）
        if remain:
            for k in pool:
                if k not in chosen and (pairs_of(k) & remain):
                    chosen.append(k)
                    remain -= pairs_of(k)
                if not remain:
                    break
            print('   补洞后: %d 条，缺 %d' % (len(chosen), len(remain)))

    if a.limit:
        chosen = chosen[:a.limit]

    os.makedirs(a.out, exist_ok=True)
    for fn in os.listdir(a.out):
        if fn.startswith('case') or fn in ('index.tsv', 'matrix.tsv'):
            os.remove(os.path.join(a.out, fn))

    idx_rows = []
    mat_rows = []
    total = 0
    for n, key in enumerate(chosen):
        c, px, py, xbuf, ybuf = make_case(key)
        p = os.path.join(a.out, 'case%04d.txt' % n)
        write_case(p, c['N'], c['M'], c['D'], c['K'], c['ign'], c, px, py, xbuf, ybuf)
        total += os.path.getsize(p)
        t = case_tags(c, px, py)
        tag = tag_string(c, px, py)
        idx_rows.append('\t'.join([
            str(n), tag, str(c['N']), str(c['M']), str(c['D']), str(c['K']),
            str(c['ign']), str(c['dt']), float(c['r']).hex(),
            str(c['bx']), str(c['by']),
            str(t['kge64']), str(t['align8']), str(t['emptyb']), str(t['sat']),
            DT_LABEL[c['dt']], str(t['ign']), str(t['bxneby']), str(t['r2zero']),
        ]))
        mat_rows.append('\t'.join([str(n), tag] + [str(v) for v in key]))
    with open(os.path.join(a.out, 'index.tsv'), 'w', encoding='utf-8',
              newline='\n') as f:
        f.write('\n'.join(idx_rows) + '\n')
    with open(os.path.join(a.out, 'matrix.tsv'), 'w', encoding='utf-8',
              newline='\n') as f:
        f.write('# idx\ttag\t' + '\t'.join(AXN) + '\n')
        f.write('\n'.join(mat_rows) + '\n')

    # ---- 汇总 ----
    keys = chosen
    print('== 写出 %d 条 -> %s（%.1f MB）==' % (len(chosen), a.out, total / 1e6))
    agg = collections.OrderedDict()
    for name, i in zip(AXN, range(NCH)):
        agg[name] = collections.Counter(AXV[name][k[i]] for k in keys)
    lab = collections.OrderedDict()
    for name in ('kge64', 'align8', 'emptyb', 'sat'):
        lab[name] = collections.Counter()
    dtc = collections.Counter()
    igc = collections.Counter()
    for k in keys:
        c = vals(k)
        t = case_tags(c)
        for name in lab:
            lab[name][t[name]] += 1
        dtc[t['dtype']] += 1
        igc[t['ign']] += 1

    print('== 各轴取值分布 ==')
    for name, vs in AXES:
        line = '  %-5s ' % name
        for v in vs:
            line += '%s:%d ' % (v, agg[name][v])
        print(line)
    print('== 6 个标签的交叉分布 ==')
    print('  K>=64 %s | align8(M*K%%8==0) %s | 有空批 %s | 饱和 %s'
          % (dict(lab['kge64']), dict(lab['align8']),
             dict(lab['emptyb']), dict(lab['sat'])))
    print('  dtype %s | ignSame %s' % (dict(dtc), dict(igc)))
    for combo in [(1, 1), (1, 0), (0, 1), (0, 0)]:
        n = 0
        for k in keys:
            c = vals(k)
            t = case_tags(c)
            if (t['kge64'], t['align8']) == combo:
                n += 1
        print('  K>=64=%d × align8=%d : %d 条' % (combo[0], combo[1], n))

    # ---- 与旧 519 对比 ----
    st = old_matrix_stats(a.compare_old)
    if st:
        print('== 与旧 %d 条对比：哪些边界值"以前一条都没有" ==' % st['n'])
        for name in ('N', 'M', 'D', 'K', 'dt', 'ign', 'bx', 'by'):
            oldset = set(int(x) for x in st[name])
            newv = [str(v) for v in AXV[name] if int(v) not in oldset]
            print('  %-4s 旧集取值 %-28s 新增边界 %s'
                  % (name, sorted(oldset)[:8], newv or '-'))
        oldr = set(float.fromhex(x) for x in st['r'])
        newr = [float(v).hex() for v in AXV['r'] if float(v) not in oldr]
        print('  r    旧集取值(共 %d 种) %-22s 新增边界 %s'
              % (len(oldr), sorted(oldr)[:4], newr))
        print('  bx!=by: 旧 %d 条 / %d 条 ; 新 %d 条 / %d 条'
              % (st['bx_ne_by'], st['n'],
                 sum(1 for k in keys if vals(k)['bx'] != vals(k)['by']), len(keys)))
        k64old = sum(v for k, v in st['K'].items() if int(k) >= 64)
        print('  K>=64 的用例数: 旧 %d ; 新 %d'
              % (k64old, sum(1 for k in keys if vals(k)['K'] >= 64)))
        print('  K 的旧最大值: %d ; 新最大值: %d'
              % (max(int(v) for v in st['K']), max(vals(k)['K'] for k in keys)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
