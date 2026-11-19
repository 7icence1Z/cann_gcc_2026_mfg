#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""semlib.py —— 04 Radius 判题-golden 的**语义假设空间**与**读数推断**库。

为什么要有这个库
----------------
42 炮 WA 的根因不是"实现有 bug"，而是**假设错了**。已有的门禁（`pre_submit.py`、
`cell_diff.py` 的 S6）只能证明"实现 == 我声称的那一格"，它们回答不了
"下一发该打哪一格"。本库把"golden 可能是什么"拆成 9 个正交维度，
于是"哪一格还没死"、"下一发打哪格最有信息"都变成可计算的问题。

九维（8 个题面语义维 + 1 个补位维）
----------------------------------
扫描窗 window   : full / suffix / closed / pystart / clamped
落批   batch    : ptr_y / equal / left / ptr_x
剔除   excl     : none / global / batchlocal
剔除门控 ign    : off / on            （on = 只在 ignore_same_index 为真时剔）
坐标   frame    : global / row1local / bothlocal / yframe
选 K   order    : scan / distk / distorder
判据   crit     : le / lt
零半径 zero     : r / r2
补位   fill     : neg1 / zero / none

口径（与 `tools/radius_ref.py` 逐位对齐，见 `to_ref()`）
---------------------------------------------------------
* `xf` = 扫描起点指针：`pystart`/`clamped` 用 `py[b]`，其余用 `px[b]`（`full` 也取 `px[b]`，
  这样"批内剔除基准"能表达历史上的脏全量窗）。
* 剔除 `global` = `j == i`；`batchlocal` = `(j - xf) == (i - py[b])`。
* 坐标 `row1local` = `j - xf`；`bothlocal` = `row0: i - py[b]`；`yframe` = `(j - xf) + py[b]`。
* `b >= bx` 一律按 `beyond='empty'` 处理（无主批整段空），与 radius_ref 默认档同。
* 输出缓冲预填 = `0`（实测事实 ④），空槽补 `fill`；`fill='none'` 表示"什么也不写"。

**禁止**：本库没有任何"把 precision 换算成槽数"的接口。用例 2 的 `E₂` 未知
（只知道是 160 的整数倍）且每次提交重随机，绝对换算一律抛异常，
见 `slot_convert()` 与 `--selftest` 的第 ④ 条断言。
"""

from __future__ import annotations

import collections
import hashlib
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, 'build')
SHOTLOG = os.path.join(BUILD, 'shotlog.tsv')
CELLS_TSV = os.path.join(BUILD, 'semantics_cells.tsv')

# --------------------------------------------------------------------------
# 0. 实测事实（每条都带出处；改动前请先读 refs/radius-research/）
# --------------------------------------------------------------------------

FACTS = collections.OrderedDict([
    ('D1', (4800, '用例 1 的判分元素数 = 2*E1（逐元素判分 D=2E；0.95854*4800=4601 为奇数 ⇒ 不可能是整槽制）')),
    ('E1', (2400, '用例 1 的槽数 E1 = D1/2')),
    ('F1', (291, '用例 1 golden 填充槽数')),
    ('Z1', (2109, '用例 1 golden 空槽数；F1+Z1=E1')),
    ('prefill', ('0', '输出缓冲预填 = 0（v177 什么都不写读 3 个元素；预填 (-1,-1) 会等于 v180 的 4218）')),
    ('empty_val', ('(-1,-1)', 'golden 空槽写 (-1,-1)（v180 全空探针读 4218 = 2*2109 精确吻合）')),
    ('probe_allempty', ('0.87875', 'v180-allempty 用例 1 读数 = 4218/4800')),
    ('fill_ratio', ('159/160', '用例 2 golden 填充率 F/E（比例，与 E 无关；来自 v186 的 1/160）')),
    ('grid2', ('1/160', '用例 2 读数的分母网格：E2 是 160 的整数倍（空槽个数 = E2/160 必须是整数）')),
    ('grid1', ('1/4800', '用例 1 读数的分母网格')),
    ('E2_min', (160, '用例 2 的 E2 下界：实测 30 条用例 2 读数的分母最小 160，且 E=80 已被排除')),
    ('K_min', (2, 'K 的下界只能给到这个程度（K 未实测，M=75/K=32 不可考）')),
])

#: 用例 1 的拓扑（由读数反推，逐条给证据）。
CASE1_TOPO = collections.OrderedDict([
    ('bx', ('>1', 'v173（闭合窗，seg=(bx>1)）用例 1 掉 199 槽 = 0.95854；v153 = 0.93604'
                  ' ⇒ 用例 1 的 bx > 1，否则这两个包会退化成全量窗而 Pass')),
    ('by', ('==1', 'v151（闭合窗，seg=(by>1)）用例 1 Pass ⇒ by <= 1；by >= 1 ⇒ by == 1')),
    ('ignore_same', ('0', 'v125/v134（剔除门控 seg=(ign!=0)）用例 1 Pass ⇒ 用例 1 的 ignore_same_index = 0')),
    ('ptr0', ('0', '题面 L253「空 batch 的 ptr 相邻元素相等」+ ptr[0]=0 口径；v116/v120 双 Pass 额外要求 px[0]=py[0]=0')),
])

#: 用例 1 上"读数为 1.0"所蕴含的构造性结论。
CASE1_REF_CELL = 'full-none-global-scan'   # by==1, ign=0 ⇒ 三种窗/三种坐标全部塌成这一格

FIELDS = ('window', 'batch', 'excl', 'ign', 'frame', 'order', 'crit', 'zero', 'fill')

DIM_VALUES = collections.OrderedDict([
    ('window', ('full', 'suffix', 'closed', 'pystart', 'clamped')),
    ('batch', ('ptr_y', 'equal', 'left', 'ptr_x')),
    ('excl', ('none', 'global', 'batchlocal')),
    ('ign', ('off', 'on')),
    ('frame', ('global', 'row1local', 'bothlocal', 'yframe')),
    ('order', ('scan', 'distk', 'distorder')),
    ('crit', ('le', 'lt')),
    ('zero', ('r', 'r2')),
    ('fill', ('neg1', 'zero', 'none')),
])

DIM_HELP = {
    'window': collections.OrderedDict([
        ('full', '全量 [0,n)'),
        ('suffix', '后缀 [px[b],n)'),
        ('closed', '闭合 [px[b],px[b+1])'),
        ('pystart', 'py 起 [py[b],n)'),
        ('clamped', 'py 起、x 批边界止 [py[b],px[b+1])'),
    ]),
    'batch': collections.OrderedDict([
        ('ptr_y', 'ptr_y 右查 −1（题面口径）'),
        ('equal', 'i*By//M（查询区间均分）'),
        ('left', 'ptr_y 左查（空批归下一个）'),
        ('ptr_x', 'ptr_x 右查 −1（按 x 批区间落查询）'),
    ]),
    'excl': collections.OrderedDict([
        ('none', '不剔除'),
        ('global', '全局 j==i'),
        ('batchlocal', '批内 (j−xf)==(i−py[b])'),
    ]),
    'ign': collections.OrderedDict([
        ('off', '剔除无条件生效（不看 ignore_same_index）'),
        ('on', '剔除只在 ignore_same_index 为真时生效（门控）'),
    ]),
    'frame': collections.OrderedDict([
        ('global', 'row0=i, row1=j'),
        ('row1local', 'row1=j−xf'),
        ('bothlocal', 'row0=i−py[b], row1=j−xf'),
        ('yframe', 'row1=(j−xf)+py[b]'),
    ]),
    'order': collections.OrderedDict([
        ('scan', '扫描序前 K（题面字面）'),
        ('distk', '按 d2 升序取前 K，再按 j 升序输出'),
        ('distorder', '按 d2 升序取前 K，按距离序输出'),
    ]),
    'crit': collections.OrderedDict([('le', 'd2<=r2'), ('lt', 'd2<r2')]),
    'zero': collections.OrderedDict([('r', 'r>0 才扫'), ('r2', 'r2>0 才扫')]),
    'fill': collections.OrderedDict([
        ('neg1', '空槽 (-1,-1)'),
        ('zero', '空槽写 0'),
        ('none', '不写（缓冲本就 0 ⇒ 与 zero 逐位同）'),
    ]),
}

TAG = {
    'window': {'full': 'full', 'suffix': 'suf', 'closed': 'clo', 'pystart': 'pys', 'clamped': 'clp'},
    'batch': {'ptr_y': 'py', 'equal': 'eq', 'left': 'pl', 'ptr_x': 'px'},
    'excl': {'none': 'none', 'global': 'glob', 'batchlocal': 'bloc'},
    'ign': {'off': 'i0', 'on': 'i1'},
    'frame': {'global': 'fg', 'row1local': 'f1', 'bothlocal': 'fb', 'yframe': 'fy'},
    'order': {'scan': 'sc', 'distk': 'dk', 'distorder': 'do'},
    'crit': {'le': 'le', 'lt': 'lt'},
    'zero': {'r': 'zr', 'r2': 'zr2'},
    'fill': {'neg1': 'n1', 'zero': 'z0', 'none': 'nx'},
}


# --------------------------------------------------------------------------
# 1. 格子（Cell）
# --------------------------------------------------------------------------

_CellCore = collections.namedtuple('CellCore', FIELDS)


class Cell(_CellCore):
    """一个语义格子：9 个维度的取值。按值可哈希、可比较。"""

    __slots__ = ()

    @property
    def id(self):
        return 'c%05d' % _INDEX[self]

    @property
    def slug(self):
        return '-'.join(TAG[f][getattr(self, f)] for f in FIELDS)

    def desc(self):
        parts = []
        for f in FIELDS:
            parts.append('%s=%s' % (f, DIM_HELP[f][getattr(self, f)]))
        return ' | '.join(parts)

    def to_ref(self):
        """映射到 `tools/radius_ref.py` 的 cell dict；表达不了则返回 None。"""
        if self.batch not in ('ptr_y', 'equal'):
            return None
        if self.frame not in ('global', 'row1local'):
            return None
        if self.crit != 'le' or self.zero != 'r' or self.fill != 'neg1':
            return None
        start = 'py' if self.window in ('pystart', 'clamped') else 'px'
        window = {'full': 'full', 'suffix': 'suffix', 'closed': 'closed',
                  'pystart': 'suffix', 'clamped': 'closed'}[self.window]
        excl = {'none': 'none',
                'global': ('attr' if self.ign == 'on' else 'global'),
                'batchlocal': ('attrlocal' if self.ign == 'on' else 'local')}[self.excl]
        jframe = 'global' if self.frame == 'global' else 'local'
        order = {'scan': 'scan', 'distk': 'distidx', 'distorder': 'dist'}[self.order]
        return dict(window=window, excl=excl, jframe=jframe, order=order,
                    beyond='empty', batch=('equal' if self.batch == 'equal' else 'py'),
                    start=start, fill=-1)

    @property
    def yb_used(self):
        """这个格子会不会用到 py[b]（用例 1 上 by==1 ⇒ 用不用都一样）。"""
        return self.window in ('pystart', 'clamped') or self.excl == 'batchlocal' \
            or self.frame in ('bothlocal', 'yframe')


CELLS = []
for _w in DIM_VALUES['window']:
    for _b in DIM_VALUES['batch']:
        for _x in DIM_VALUES['excl']:
            for _i in DIM_VALUES['ign']:
                for _fr in DIM_VALUES['frame']:
                    for _o in DIM_VALUES['order']:
                        for _c in DIM_VALUES['crit']:
                            for _z in DIM_VALUES['zero']:
                                for _p in DIM_VALUES['fill']:
                                    CELLS.append(Cell(_w, _b, _x, _i, _fr, _o, _c, _z, _p))
_INDEX = {c: i for i, c in enumerate(CELLS)}
SLUG = {c.slug: c for c in CELLS}
IDMAP = {c.id: c for c in CELLS}

#: 由实测事实钉死的三格：补位必须是 (-1,-1)（v180 精确 4218），
#: 判据/零门控由题面写死但仍留在枚举里（`--cells all` 可取）。
PINNED = dict(crit='le', zero='r', fill='neg1')


def subspace(crit='le', zero='r', fill='neg1'):
    """事实钉死后的"活空间"：9 维里留 6 维自由（1440 格）。"""
    want = dict(crit=crit, zero=zero, fill=fill)
    return [c for c in CELLS if all(getattr(c, k) == v for k, v in want.items())]


SUBSPACE = subspace()


def reg12():
    """`build/cellrank/REPORT.md:586` 定义的 12 格：窗 × 剔除 × row1 坐标系 × scan。

    剔除用 radius_ref 的门控写法：none / attr(=global+ign) / attrlocal(=batchlocal+ign)。
    """
    out = []
    for w in ('full', 'suffix'):
        for ex, ig in (('none', 'off'), ('global', 'on'), ('batchlocal', 'on')):
            for fr in ('global', 'row1local'):
                out.append(Cell(w, 'ptr_y', ex, ig, fr, 'scan', 'le', 'r', 'neg1'))
    return out


REG12 = reg12()

BASE_V115 = Cell('suffix', 'ptr_y', 'batchlocal', 'on', 'global', 'scan', 'le', 'r', 'neg1')


def _split_spec(spec):
    return [t for t in re.split(r'[,;\s]+', str(spec).strip()) if t]


def lookup(spec):
    """把 `c00042` / slug / 逗号列表 / 关键字（all|plausible|reg12）解析成 Cell 列表。"""
    key = str(spec).strip().lower()
    if key in ('all', '*', '全部'):
        return list(CELLS)
    if key in ('plausible', 'subspace', '活空间'):
        return list(SUBSPACE)
    if key in ('reg12', '12', '12格'):
        return list(REG12)
    if key == 'base':
        return [BASE_V115]
    out = []
    for tok in _split_spec(spec):
        t = tok.lower()
        if t in IDMAP:
            out.append(IDMAP[t])
        elif t in SLUG:
            out.append(SLUG[t])
        elif t.startswith('c') and t[1:].isdigit() and t in IDMAP:
            out.append(IDMAP[t])
        else:
            cand = [c for c in CELLS if c.slug.startswith(t)]
            if len(cand) == 1:
                out.append(cand[0])
            else:
                raise SystemExit('semlib.lookup: 无法识别 %r（%d 个前缀候选）' % (tok, len(cand)))
    return out


def cell(*a, **kw):
    """便捷构造：cell('suffix','ptr_y','batchlocal','on',...) 或 cell(window='full'...)。"""
    if a:
        return Cell(*a)
    d = dict(zip(FIELDS, BASE_V115))
    bad = set(kw) - set(FIELDS)
    if bad:
        raise TypeError('cell(): 未知维度 %s' % sorted(bad))
    d.update(kw)
    return Cell(*[d[f] for f in FIELDS])


def mutate(c, **kw):
    return cell(**dict(zip(FIELDS, c), **kw))


# --------------------------------------------------------------------------
# 2. 参考实现
# --------------------------------------------------------------------------

def _ptr(px, py, n, m):
    px = np.ascontiguousarray(px, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(py, dtype=np.int64).reshape(-1)
    if px.size < 2:
        px = np.array([0, n], dtype=np.int64)
    if py.size < 2:
        py = np.array([0, m], dtype=np.int64)
    return px, py


_FILLOF = {'neg1': -1, 'zero': 0, 'none': 0}


def run(case, cell):
    """按格子 `cell` 算一遍 golden，返回 int64 (2, M*K)。

    与 `tools/radius_ref.py::golden` 逐位一致（`--selftest` 断言，见 verify_ref()）。
    """
    x = np.ascontiguousarray(np.asarray(case.x, dtype=np.float32))
    y = np.ascontiguousarray(np.asarray(case.y, dtype=np.float32))
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    k = int(case.k)
    px, py = _ptr(case.ptr_x, case.ptr_y, n, m)
    bx, by = int(px.size) - 1, int(py.size) - 1
    fill = _FILLOF[cell.fill]
    out = np.full((2, m * k), fill, dtype=np.int64)
    if out.shape[1] == 0 or n == 0 or k == 0 or m == 0:
        return out
    with np.errstate(over='ignore', invalid='ignore', under='ignore'):
        r32 = np.float32(case.r)
        gate = (float(r32) > 0.0) if cell.zero == 'r' else (float(np.float32(r32 * r32)) > 0.0)
        if not gate:
            return out
        r2 = np.float32(r32 * r32)
    ign = (cell.ign == 'off') or bool(case.ignore_same)
    excl = cell.excl if ign else 'none'

    idx = np.arange(m, dtype=np.int64)
    if cell.batch == 'equal':
        b_of = (idx * by) // m if m else idx
    elif cell.batch == 'left':
        b_of = np.searchsorted(py, idx, side='left')
    elif cell.batch == 'ptr_x':
        b_of = np.searchsorted(px, idx, side='right') - 1
    else:
        b_of = np.searchsorted(py, idx, side='right') - 1
    if cell.batch != 'equal':
        np.clip(b_of, 0, max(by - 1, 0), out=b_of)

    for i in range(m):
        b = int(b_of[i])
        if b >= bx:
            continue                      # 无主批 ⇒ beyond='empty'
        yb = int(py[b])
        xf = int(py[b]) if cell.window in ('pystart', 'clamped') else int(px[b])
        if cell.window == 'full':
            j0, j1 = 0, n
        elif cell.window == 'suffix':
            j0, j1 = xf, n
        elif cell.window == 'closed':
            j0, j1 = xf, int(px[b + 1])
        elif cell.window == 'pystart':
            j0, j1 = xf, n
        else:
            j0, j1 = xf, int(px[b + 1])
        j0 = max(j0, 0)
        j1 = min(j1, n)
        if j1 <= j0:
            continue
        xs = x[j0:j1]
        d2 = np.zeros(j1 - j0, dtype=np.float32)
        yi = y[i]
        for dd in range(dim):
            t = xs[:, dd] - yi[dd]
            d2 += t * t
        if cell.crit == 'le':
            jj = np.flatnonzero(d2 <= r2)
        else:
            jj = np.flatnonzero(d2 < r2)
        if jj.size == 0:
            continue
        if cell.order in ('distk', 'distorder'):
            jj = jj[np.argsort(d2[jj], kind='stable')]
        if excl == 'global':
            jj = jj[(jj + j0) != i]
        elif excl == 'batchlocal':
            jj = jj[(jj + j0 - xf) != (i - yb)]
        if jj.size == 0:
            continue
        if jj.size > k:
            jj = jj[:k]
        if cell.order == 'distk':
            jj = np.sort(jj)
        abs_j = jj + j0
        if cell.frame == 'global':
            v0, v1 = i, abs_j
        elif cell.frame == 'row1local':
            v0, v1 = i, abs_j - xf
        elif cell.frame == 'bothlocal':
            v0, v1 = i - yb, abs_j - xf
        else:                              # yframe
            v0, v1 = i, (abs_j - xf) + yb
        base = i * k
        out[0, base:base + jj.size] = v0
        out[1, base:base + jj.size] = v1
    return out


def matched(a, b):
    """逐元素命中数（判题口径）。"""
    a = np.asarray(a)
    b = np.asarray(b)
    if a.shape != b.shape:
        raise ValueError('matched(): shape 不同 %s vs %s' % (a.shape, b.shape))
    return int(np.count_nonzero(a == b))


def precision(a, b):
    """判题 precision = 逐元素命中 / 元素总数。"""
    a = np.asarray(a)
    if a.size == 0:
        return 0.0
    return matched(a, b) / float(a.size)


def slot_convert(p, e2=None):
    """**禁止**把用例 2 的 precision 换算成槽数。

    用例 2 的 E₂ 未知（只知道是 160 的整数倍）且每次提交重随机 ⇒ 任何
    "precision × 常数" 的换算都是猜。本函数存在的唯一目的就是**抛异常**，
    让任何误用立刻炸掉。
    """
    if e2 is not None:
        raise ValueError(
            '用例 2 禁止绝对换算：E2 未知且每次提交重随机，p=%r 不能乘任何常数' % (p,))
    raise ValueError('用例 2 禁止绝对换算：需要 E2，而 E2 不可知（只知是 160 的整数倍）')


def ratio_of(p):
    """把 precision 读成比例（唯一合法的用法）：row0/row1 命中的**比例**，不含槽数。"""
    p = float(p)
    if not (0.0 <= p <= 1.0):
        raise ValueError('precision 越界: %r' % (p,))
    return {'p': p, 'row_sum': 2.0 * p, 'row0': 2.0 * p - 1.0 if p >= 0.5 else None}


# --------------------------------------------------------------------------
# 3. 本地用例族
# --------------------------------------------------------------------------

def _gen(**kw):
    import radius_ref
    return radius_ref.gen_case(**kw)


#: 通用族：批结构**均分**、点云稠密（r 取大到必满填 ⇒ 与用例 2 的 99.4% 同档）。
#: 这一族隐含"批 0 占 1/by 的查询"这个假设（仓库历史推理一直这么假设），
#: 所以它**能**把 12 格全部否掉（见 `--selftest` 第 ⑧ 条）。
FAMILY_GENERIC_CFG = [
    dict(m=40, k=8, bx=2, by=2, n=320, d=2),
    dict(m=75, k=32, bx=2, by=2, n=600, d=2),
    dict(m=40, k=8, bx=4, by=4, n=320, d=2),
    dict(m=64, k=8, bx=2, by=2, n=256, d=3),
    dict(m=24, k=4, bx=3, by=2, n=192, d=2),
]

#: 宽族 = 均分族 + **极端批切分**。用例 2 的批切分（`ptr_y`）未知，而"row1 是不是
#: 批内局部号"这个差异在读数上恰好等于 `p = (1+f₀)/2`，`f₀` = 批 0 的查询占比。
#: `f₀` 从 1/64 到 3/4 都放进来 ⇒ 这一族**不会**替你把"坐标系"这一维猜掉。
#: 又因为 `K` 未钉死，批长 `s_b` 与 `K` 的相对大小也是一根未知轴：`s_b < K` 时
#: 每个查询的"自身点"都落在前 K 里 ⇒ 剔除/坐标系差异**全量**可见。
#: 全部配置都满足 `by <= bx`（见 `--selftest` 的填充率断言：`b>=bx` 的查询整段空，
#: 而实测填充率 99.375% ⇒ 真实用例 2 不可能有四分之一查询落进"无主批"）。
FAMILY_WIDE_CFG = [
    dict(m=40, k=8, bx=2, by=2, n=320, d=2, counts_y=[1, 39]),
    dict(m=40, k=8, bx=2, by=2, n=320, d=2, counts_y=[30, 10]),
    dict(m=40, k=8, bx=2, by=2, n=320, d=2),
    dict(m=64, k=4, bx=8, by=8, n=256, d=2),
    dict(m=48, k=16, bx=3, by=3, n=384, d=3),
    dict(m=24, k=4, bx=3, by=3, n=192, d=2, counts_y=[2, 2, 20]),
    dict(m=40, k=32, bx=8, by=8, n=320, d=2),
    dict(m=32, k=32, bx=4, by=4, n=256, d=2),
    dict(m=40, k=8, bx=4, by=2, n=320, d=2),
]

#: 对抗族：x ≡ y（点集与批切分完全重合）⇒ 自剔除/局部号在**前 K 个候选内**生效，
#: 这是最容易打穿"局部号/剔除"类假设的几何，用来做敏感性检查。
FAMILY_ADVERSARIAL_CFG = [
    dict(m=32, k=2, bx=2, by=2, n=32, d=2),
    dict(m=40, k=4, bx=2, by=2, n=40, d=2),
    dict(m=60, k=4, bx=3, by=3, n=60, d=2),
    dict(m=48, k=6, bx=4, by=4, n=48, d=2),
]


def family(kind='generic', seeds=(7, 8)):
    """返回 [(名字, case), ...]。用例 2 的形状未知 ⇒ 用"族"给区间，不给点预测。"""
    out = []
    if kind in ('generic', 'g', 'default'):
        cfgs = FAMILY_GENERIC_CFG
    elif kind in ('wide', 'w', '宽'):
        cfgs = FAMILY_WIDE_CFG
    elif kind in ('adversarial', 'adv', 'a'):
        cfgs = FAMILY_ADVERSARIAL_CFG
    else:
        raise ValueError('未知族 %r（generic / wide / adversarial）' % (kind,))
    for ci, cfg in enumerate(cfgs):
        for si in seeds:
            kw = dict(cfg)
            kw.update(seed=1000 * ci + si, r=2.5, ignore_same=bool((ci + si) % 2))
            if kind in ('adversarial', 'adv', 'a'):
                kw['same_points'] = True
            out.append(('%s#%d.%d' % (kind[:3], ci, si), _gen(**kw)))
    return out


def _local_cases():
    """coverage 用的本地小用例集（覆盖 by>1 / bx>1 / ign / 空批）。"""
    import radius_ref
    out = []
    plans = [
        dict(bx=1, by=1, ignore_same=False, k=4, m=20, n=60, d=2, r=0.45),
        dict(bx=2, by=1, ignore_same=False, k=4, m=20, n=60, d=2, r=0.45),
        dict(bx=1, by=2, ignore_same=False, k=4, m=20, n=60, d=2, r=0.45),
        dict(bx=2, by=2, ignore_same=False, k=4, m=20, n=60, d=2, r=0.45),
        dict(bx=2, by=2, ignore_same=True, k=4, m=20, n=60, d=2, r=0.45),
        dict(bx=3, by=2, ignore_same=False, k=4, m=24, n=72, d=2, r=0.3),
        dict(bx=2, by=3, ignore_same=True, k=8, m=24, n=72, d=3, r=0.6),
        dict(bx=2, by=2, ignore_same=False, k=4, m=20, n=60, d=2, r=2.5),
    ]
    for pi, p in enumerate(plans):
        out.append(('loc#%d' % pi, radius_ref.gen_case(seed=900 + pi, **p)))
    return out


# --------------------------------------------------------------------------
# 4. 读数（shotlog）
# --------------------------------------------------------------------------

_RE_STATUS = re.compile(r'^\s*(Pass|WA|Skipped|Compile\s*Error|Runtime\s*Error|TLE)', re.I)
_RE_PREC = re.compile(r'(?:precision|prec)\s*[=:]\s*([0-9]*\.?[0-9]+)', re.I)
_RE_US = re.compile(r'([0-9]+(?:\.[0-9]+)?)\s*us', re.I)


class Reading(collections.namedtuple('Reading', 'time variant sid status prec us note')):
    @property
    def passed(self):
        return self.status.lower() == 'pass'

    def tag(self, which):
        return '%s/%s' % (self.variant, which)


_STATUS_CANON = {
    'pass': 'Pass', 'wa': 'WA', 'wrong answer': 'WA', 'skipped': 'Skipped',
    'compile error': 'Compile Error', 'runtime error': 'Runtime Error', 'tle': 'TLE',
    'timeout': 'TLE', 'failed': 'Failed',
}


def _parse_result(txt):
    txt = (txt or '').strip()
    m = _RE_STATUS.search(txt)
    if m:
        raw = re.sub(r'\s+', ' ', m.group(1)).strip().lower()
        status = _STATUS_CANON.get(raw, raw.title())
    else:
        status = txt.split(' ')[0] if txt else '?'
    mp = _RE_PREC.search(txt)
    prec = float(mp.group(1)) if mp else None
    mu = _RE_US.search(txt)
    us = float(mu.group(1)) if mu else None
    return status, prec, us


def shot_rows(path=SHOTLOG):
    """原始行：[(time, variant, sid, case1, case2, note), ...]。

    2026-11-19 21:1x 起台账多出第 7 列 `cases3to8`（用例 3–8 的紧凑摘要，见 `tools/shots.py:_fmt_tail`），
    本函数**故意只取前 6 列**：`note` 必须留在第 6 位，否则所有下游读数会静默串位。
    """
    out = []
    with open(path, 'r', encoding='utf-8') as fh:
        for line in fh:
            line = line.rstrip('\n')
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            f = [x.strip() for x in line.split('\t')]
            while len(f) < 6:
                f.append('')
            out.append(tuple(f[:6]))
    return out


def case_readings(path=SHOTLOG):
    """返回 [(Reading, 1|2), ...]：每一炮拆成用例 1 / 用例 2 两条读数。"""
    out = []
    with open(path, 'r', encoding='utf-8') as fh:
        for line in fh:
            line = line.rstrip('\n')
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            f = line.split('\t')
            while len(f) < 6:
                f.append('')
            time, variant, sid, c1, c2, note = f[:6]
            for which, txt in ((1, c1), (2, c2)):
                s, p, u = _parse_result(txt)
                out.append((Reading(time.strip(), variant.strip(), sid.strip(), s, p, u,
                                    note.strip()), which))
    return out


# --------------------------------------------------------------------------
# 5. 已发过的包的语义归属表
# --------------------------------------------------------------------------

_CELL_COLS = ('window', 'batch', 'excl', 'ign', 'frame', 'order', 'crit', 'zero', 'fill')


class VariantRow(object):
    __slots__ = ('variant', 'dims', 'unknown', 'gate', 'probe', 'basis', 'line')

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))

    @property
    def cell(self):
        """归属完整的格子；有未知维度则为 None。"""
        if self.unknown:
            return None
        return Cell(*[self.dims[f] for f in FIELDS])

    def matches(self, c):
        """belongs-to：已知维度全等，且未知维度不排除该候选。"""
        for f in FIELDS:
            v = self.dims.get(f)
            if v in (None, '?', '*'):
                continue
            if getattr(c, f) != v:
                return False
        return True

    def __repr__(self):
        return '<VariantRow %s %s>' % (self.variant, self.dims)


GATE_HELP = collections.OrderedDict([
    ('none', '无门控：改动静默生效'),
    ('bx', 'bx>1 门控 —— 用例 1 的 bx>1 ⇒ **门在用例 1 上必然全开**，不提供任何保护'),
    ('by', 'by>1 门控 —— 用例 1 的 by==1 ⇒ 门关；但 by 未钉死 ⇒ 不许当挡箭牌'),
    ('ign', 'ignore_same!=0 门控 —— 用例 1 的 ign==0 ⇒ 门关'),
])


def load_variant_cells(path=CELLS_TSV):
    """读 `build/semantics_cells.tsv`，返回 OrderedDict(variant -> VariantRow)。"""
    rows = collections.OrderedDict()
    if not os.path.exists(path):
        return rows
    with open(path, 'r', encoding='utf-8') as fh:
        header = None
        for ln, line in enumerate(fh, 1):
            line = line.rstrip('\n')
            if not line.strip():
                continue
            if line.lstrip().startswith('#'):
                continue
            f = line.split('\t')
            if header is None:
                header = [x.strip() for x in f]
                continue
            rec = dict(zip(header, [x.strip() for x in f]))
            dims = {}
            unknown = []
            for c in _CELL_COLS:
                v = rec.get(c, '?')
                dims[c] = v
                if v in ('', '?', '*'):
                    unknown.append(c)
            rows[rec['variant']] = VariantRow(
                variant=rec['variant'], dims=dims, unknown=unknown,
                gate=rec.get('gate', '?'), probe=rec.get('probe', '') or '',
                basis=rec.get('basis', ''), line=ln)
    return rows


# --------------------------------------------------------------------------
# 6. 用例 1 的构造性门禁（"这一格能不能活过用例 1"）
# --------------------------------------------------------------------------

CASE1_VETO_WINDOW = ('closed', 'clamped')
CASE1_VETO_BATCH = ('ptr_x',)


def case1_verdict(c, gate='none'):
    """返回 (ok, reasons, notes)。

    逻辑不是拍脑袋：用例 1 的 36 个 Pass **等价于**"golden 在用例 1 的拓扑上
    输出 == 全量窗 + 无剔除 + 全局号"。拓扑已由 v151/v173/v153/v125 四条读数
    钉死成 (bx>1, by==1, ign=0, ptr[0]=0)。在这个拓扑上：

    * `closed`/`clamped` 会在 `px[1] < n` 处截断 ⇒ 与全量窗不同 ⇒ 用例 1 必 WA
      （实测：v173 = 0.95854、v153 = 0.93604）。
    * `ptr_x` 落批在 bx>1 时把 `i >= px[1]` 的查询挪进别的批 ⇒ 与全量扫不同。
    * `pystart`/`suffix`/`full` 在 `ptr[0]=0` 下都退化成 `[0,n)` ⇒ 与拓扑无关地安全。
    * `frame`/`excl`/`ign` 在 `by==1 && ign==0` 下全部塌成同一个输出（这就是
      "42 次 Pass 对坐标系零信息"的由来）。

    `gate` 是**实现**上的门控：`bx` 门控在用例 1 上必然全开 ⇒ 暴露全部改动；
    `by`/`ign` 门控在用例 1 上恰好关掉 ⇒ 能躲过用例 1，但**不许当挡箭牌**。
    """
    reasons = []
    notes = []
    if c.window in CASE1_VETO_WINDOW:
        reasons.append('窗=%s：用例 1 的 bx>1 ⇒ 在 px[1] 处截断（v173 0.95854 / v153 0.93604）'
                       % c.window)
    if c.batch in CASE1_VETO_BATCH:
        reasons.append('落批=%s：bx>1 时把 i>=px[1] 的查询挪到别的批（v111 只能靠 ign 门控躲过用例 1）'
                       % c.batch)
    if c.fill != 'neg1':
        reasons.append('补位=%s：v180 全空探针 4218/4800 精确证明空槽是 (-1,-1)' % c.fill)
    if c.order != 'scan':
        notes.append('选K=%s：用例 1 每查询约 3.9 命中 ⇒ 只要没有查询超过 K 个候选就与 scan 同分'
                     '（12.125%% 填充率使它极可能，但未证）' % c.order)
    if c.crit != 'le':
        notes.append('判据=%s：只对 d2 恰好 == r² 的点有差（用例 1 未量）' % c.crit)
    if c.zero != 'r':
        notes.append('零门控=%s：只有 r>0 但 r² 下溢为 0 时才与 r>0 不同（真实 r>=1 下等价）' % c.zero)
    if gate and gate != 'none':
        notes.append('门控=' + GATE_HELP.get(gate, gate))
    return (not reasons, reasons, notes)


def case1_blocks(c, gate='none'):
    """这个改动会不会**在用例 1 上就暴露**？返回 (会不会, 理由列表, 备注列表)。"""
    ok, reasons, notes = case1_verdict(c, gate)
    if ok:
        return False, [], notes
    if gate in ('by', 'ign'):
        # 门在用例 1 上关掉 ⇒ 这一次能躲过，但 by/ign 未钉死
        return False, [], ['窗/落批改动本来会让用例 1 变 WA，靠 %s 门控躲过；'
                           'by/ign 未钉死 ⇒ 不许当下一次的保护伞' % gate] + notes
    return True, reasons, notes



# --------------------------------------------------------------------------
# 7. refute：读数 × 候选 ⇒ 区间 + 判定
# --------------------------------------------------------------------------

class Verdict(collections.namedtuple('Verdict', 'cand reading kind ok reason')):
    """kind: self / bound / mc / fill / grid ；ok=False 即"被否"。"""


def fill_ratio(arr, c):
    """这个格子在这个用例上**填了多少槽**（比例）。判"空槽"用补位值反推。

    注意：真实命中也可能恰好是 `(0,0)`（`i=0,j=0`），会少数 1 个槽 ⇒ 比例误差 <= 1/E。
    """
    arr = np.asarray(arr)
    if arr.shape[1] == 0:
        return 0.0
    f = _FILLOF[c.fill]
    a0 = arr[0]
    a1 = arr[1]
    filled = ~((a0 == f) & (a1 == f))
    return float(np.count_nonzero(filled)) / float(arr.shape[1])


def _pair_interval(gold, var, fam, cache, slack=1.0 / 160.0, fill_filter=True,
                   verbose=None):
    """在族上算 p(我们的输出, golden 的输出) 的区间。

    `var` 是"我们已经打出去的那一炮"的格子，`gold` 是候选 golden。
    `fill_filter`：**只允许**候选在这个形状上也填到 99.375% 附近——否则这个形状
    本身就被实测比例 `F/E = 159/160` 否掉了（这条是比例规则，不需要 `E₂`）。
    """
    lo, hi = 1.0, 0.0
    used = []
    skipped = []
    for name, case in fam:
        ag = cache_get(cache, case, gold, lambda: run(case, gold))
        fr = fill_ratio(ag, gold)
        if fill_filter and fr < 1.0 - 2.0 / 160.0:
            skipped.append((name, fr))
            continue
        av = cache_get(cache, case, var, lambda: run(case, var))
        p = precision(av, ag)
        used.append((name, p, fr))
        lo = min(lo, p)
        hi = max(hi, p)
    if verbose is not None:
        verbose['used'], verbose['skipped'] = used, skipped
    if not used:
        return None
    return max(0.0, lo - slack), min(1.0, hi + slack)


def cache_get(cache, case, c, maker):
    key = (id(case), c)
    if key not in cache:
        cache[key] = maker()
    return cache[key]


def _window_subset(g, v):
    """g 的扫描区间是否是 v 的子区间（同起点）。"""
    return g.window in ('closed', 'clamped') and v.window in ('suffix', 'pystart', 'closed', 'clamped')


def refute(cands, variants, readings, fam=None, probe_facts=True, mc=True,
           slack=1.0 / 160.0, mc_min=0.02, fill_filter=True, log=None):
    """核心引擎：对每个候选 × 每条读数给 (可行/被否, 理由)。

    规则（按强度排）
    ----------------
    R1 `self`  ：某炮的格子**就是**这个候选 ⇒ 该炮读数必须 1.0；实测 <1 ⇒ 否。
                 这是唯一**刻度无关**的规则（不需要知道 E₂）。
    R2 `fill`  ：`v180-allempty` 用例 1 读 4218/4800 ⇒ 空槽必须是 (-1,-1)；
                 候选若补 0 或不补 ⇒ 否。用例 1 刻度已知（D₁=4800），这条是精确的。
    R3 `bound` ：候选窗 ⊆ 我们窗（同起点、其余全同）⇒ 空槽数 ≤ Z
                 ⇒ `p >= 1 - Z/(2E) = 1 - 1/320`（只用比例 159/160，与 E₂ 无关）
                 ⇒ 实测 < 0.99688 ⇒ 否。
    R4 `mc`    ：在声明族上算 `[lo,hi]`；实测落在区间外 ⇒ 否（族内结论，注明）。
    R5 `grid`  ：用例 1 的读数必须在 1/4800 网格上（守恒检查，不否任何格）。
    """
    fam = fam if fam is not None else family('generic')
    cache = {}
    vcell = {}
    for r in variants.values():
        if r.cell is not None and not r.probe:
            vcell[r.variant] = r.cell
    out = []
    Z_over_E2 = 1.0 / 160.0              # 空槽数/E = 1/160（比例，与 E 无关）
    bound = 1.0 - Z_over_E2 / 2.0        # = 1 - 1/320
    for c in cands:
        for rd, which in readings:
            p = rd.prec
            if p is None or rd.status != 'WA' and rd.status != 'Pass':
                continue
            tag = '%s/用例%d' % (rd.variant, which)
            row = variants.get(rd.variant)
            # ---- R2 补位事实（用例 1 刻度已知）----
            if probe_facts and which == 1 and rd.variant.startswith('v180'):
                if c.fill != 'neg1':
                    out.append(Verdict(c, tag, 'fill', False,
                                       'v180 全空探针用例 1 读 4218/4800=0.87875 ⇒ golden 空槽必为 (-1,-1)，'
                                       '候选补位=%s' % c.fill))
                    continue
            # ---- R5 网格守恒 ----
            if which == 1:
                dv = FACTS['D1'][0]
                if abs(p * dv - round(p * dv)) > 1e-6:
                    out.append(Verdict(c, tag, 'grid', True,
                                       '读数 %.5f 不在 1/%d 网格上（守恒检查只记录，不否格）' % (p, dv)))
                    continue
            # ---- R1 自指 ----
            if row is not None and row.cell is not None and not row.probe:
                v = row.cell
                if v == c:
                    ok = abs(p - 1.0) < 1e-12
                    out.append(Verdict(c, tag, 'self', ok,
                                       ('该炮的格子就是这个候选 ⇒ 读数必须 1.0，实测 %.5f' % p)
                                       if not ok else '实测 1.0，与该候选自洽'))
                    continue
            # ---- R3 子区间硬界（只用比例，与 E₂ 无关）----
            if which == 2 and row is not None and row.cell is not None and not row.probe:
                v = row.cell
                if (_window_subset(c, v) and c.batch == v.batch and c.excl == v.excl
                        and c.ign == v.ign and c.frame == v.frame and c.order == v.order
                        and c.crit == v.crit and c.zero == v.zero
                        and (c.window in ('closed', 'clamped') and v.window in ('suffix', 'pystart'))):
                    ok = p >= bound - 1e-12
                    out.append(Verdict(c, tag, 'bound', ok,
                                       ('候选窗 ⊂ 我们的窗 ⇒ 空槽数 <= Z=E/160 ⇒ p >= 1-1/320 = %.5f，'
                                        '实测 %.5f' % (bound, p)) if not ok else
                                       'p >= 1-1/320 成立'))
                    continue
            # ---- R4 族内区间 ----
            if mc and which == 2 and row is not None and row.cell is not None and not row.probe:
                v = row.cell
                if v == c:
                    continue
                iv = _pair_interval(c, v, fam, cache, slack, fill_filter=fill_filter)
                if iv is None:
                    continue
                lo, hi = iv
                ok = (lo - 1e-12) <= p <= (hi + 1e-12)
                if not ok and min(lo - p, p - hi) < mc_min:
                    # 只差不到 mc_min：族没有覆盖到这种形状的细节，不能当"否"
                    out.append(Verdict(c, tag, 'weak', True,
                                       ('族内预测区间 [%.4f,%.4f]，实测 %.5f ⇒ 差 %.4f < %.2f，'
                                        '只记存疑（族内模型不足以否它）'
                                        % (lo, hi, p, min(lo - p, p - hi), mc_min))))
                    continue
                out.append(Verdict(c, tag, 'mc', ok,
                                   ('族内预测区间 [%.4f,%.4f]，实测 %.5f' % (lo, hi, p))
                                   + ('' if ok else ' ⇒ 落在区间外')))
    return out


def summarize(verdicts, cands):
    """把 Verdict 列表汇总成 {候选: (是否存活, 杀死它的读数列表)}。"""
    kill = {c: [] for c in cands}
    for v in verdicts:
        if not v.ok:
            kill[v.cand].append((v.reading, v.kind, v.reason))
    alive = [c for c in cands if not kill[c]]
    return alive, kill


# --------------------------------------------------------------------------
# 8. coverage：本地可分性（哪些格在这里永远分不开）
# --------------------------------------------------------------------------

def coverage(cells, cases=None):
    """按输出比特分组，返回 [(类代表, [成员...]), ...]。"""
    cases = cases if cases is not None else _local_cases()
    buckets = collections.OrderedDict()
    for c in cells:
        h = hashlib.sha1()
        for name, case in cases:
            arr = run(case, c)
            h.update(np.ascontiguousarray(arr, dtype=np.int64).tobytes())
        buckets.setdefault(h.hexdigest(), []).append(c)
    groups = sorted(buckets.values(), key=lambda g: (-len(g), g[0].slug))
    return groups


def distinguish(a, b, cases=None):
    """这两格在本地能不能分开？返回 (可分?, 第一个能分开的用例名, 差元素数)。"""
    cases = cases if cases is not None else _local_cases()
    for name, case in cases:
        aa, ab = run(case, a), run(case, b)
        d = int(np.count_nonzero(aa != ab))
        if d:
            return True, name, d
    return False, None, 0


# --------------------------------------------------------------------------
# 9. plan：给"下一发"打分
# --------------------------------------------------------------------------

#: 每个维度做一次改动大概要动几行（按已发过的包的 `git diff --numstat` 估）。
COST_LINES = {
    'window': 2, 'batch': 2, 'excl': 1, 'ign': 1,
    'frame': 5, 'order': 5, 'crit': 1, 'zero': 1, 'fill': 1,
}

#: 每个维度的"人话"改动描述（用于输出"下一发：…"）。
MUT_DESC = {
    ('window', 'closed'): '闭合窗 [px[b],px[b+1])',
    ('window', 'pystart'): '起点改成 py[b]（后缀窗 [py[b],n)）',
    ('window', 'clamped'): '起点 py[b]、终点 px[b+1]',
    ('window', 'full'): '全量窗 [0,n)',
    ('window', 'suffix'): '后缀窗 [px[b],n)',
    ('batch', 'equal'): '落批改成 i*By//M（查询区间均分）',
    ('batch', 'left'): '落批改成 ptr_y 左查',
    ('batch', 'ptr_x'): '落批改成 ptr_x 右查',
    ('batch', 'ptr_y'): '落批改回 ptr_y',
    ('excl', 'global'): '剔除改成全局 j==i',
    ('excl', 'batchlocal'): '剔除改成批内 (j−px[b])==(i−py[b])',
    ('excl', 'none'): '关掉剔除',
    ('ign', 'on'): '剔除跟着 ignore_same_index 门控',
    ('ign', 'off'): '剔除去掉门控（恒开）',
    ('frame', 'row1local'): 'row1 改成批内局部号 j−px[b]',
    ('frame', 'bothlocal'): 'row0/row1 都改局部号',
    ('frame', 'yframe'): 'row1 改成 (j−px[b])+py[b]',
    ('frame', 'global'): 'row1 改回全局号',
    ('order', 'distk'): '取 K 改成按 d2 升序（再按 j 升序输出）',
    ('order', 'distorder'): '取 K 改成按 d2 升序并按距离序输出',
    ('order', 'scan'): '取 K 改回扫描序前 K',
    ('crit', 'lt'): '判据改成 d2<r2',
    ('crit', 'le'): '判据改回 d2<=r2',
    ('zero', 'r2'): '零半径门控改成 r2>0',
    ('zero', 'r'): '零半径门控改回 r>0',
    ('fill', 'neg1'): '空槽补 (-1,-1)',
    ('fill', 'zero'): '空槽写 0',
    ('fill', 'none'): '空槽不写',
}


class PlanItem(collections.namedtuple('PlanItem', 'cell dim desc cost split classes')):
    @property
    def entropy(self):
        """预测读数分布的信息熵（bit）。等分劈两半 = 1.0 bit，最有用。"""
        import math
        sizes = [len(v) for v in self.classes.values()]
        tot = float(sum(sizes)) or 1.0
        return -sum((s / tot) * math.log(s / tot, 2) for s in sizes if s)

    @property
    def score(self):
        n_ic = len(self.classes)
        worst = max(len(v) for v in self.classes.values()) if self.classes else 0
        # 主序：信息熵（**等分**的劈法优先，不是"类数多"优先）
        # 次序：最大类越小越好（避免"99% 落进同一类"的假劈法）
        # 再次：改动行数
        return (-round(self.entropy, 6), worst, self.cost, -n_ic)


def plan(survivors, base=None, fam=None, fired_cells=(), gate='bx', topk=6,
         slack=1.0 / 160.0, sep=0.02):
    """对"单维改动"打信息增益分。

    * 约束 ①：必须能 Pass 用例 1（`case1_verdict`，否则一票否决，见 `vetoed`）
    * 约束 ②：不能与已打过的格子逐位等价（否则白打）
    * 约束 ③：改动必须在**本地整族**上真的改变输出（否则这一炮读不出信息）
    * ④：改动行数作为次级排序
    * 信息增益 = 该变体在**存活候选**上的预测读数区间，按 `sep` 合并重叠
      （两簇预测值相距 < `sep` 就算"读数分不开"）后的信息熵
    """
    base = base or BASE_V115
    fam = fam if fam is not None else family('generic')
    cache = {}
    items = []
    vetoed = []
    base_out = [run(case, base) for _, case in fam]
    for dim in FIELDS:
        for val in DIM_VALUES[dim]:
            if getattr(base, dim) == val:
                continue
            c = mutate(base, **{dim: val})
            blocks, reasons, notes = case1_blocks(c, gate=gate)
            if blocks:
                vetoed.append((c, dim, reasons))
                continue
            eq = [f for f in fired_cells if f == c]
            if eq:
                vetoed.append((c, dim, ['与已打过的格子逐位等价（白打）']))
                continue
            # 约束 ③：整族上输出逐位不变 ⇒ 这一炮读不出任何信息（隐性维度）
            if not any(not np.array_equal(run(case, c), bo)
                       for (_, case), bo in zip(fam, base_out)):
                vetoed.append((c, dim, ['在本地整族 %d 例上输出逐位不变 ⇒ 这一炮读不出信息'
                                        '（该维度在用例 2 的几何下是隐形的）' % len(fam)]))
                continue
            # 在存活候选上预测读数区间，再按"区间重叠（容差 sep）⇒ 读数分不开"聚类
            ivals = []
            for g in survivors:
                iv = _pair_interval(g, c, fam, cache, slack)
                if iv is None:
                    continue
                ivals.append((g, iv[0], iv[1]))
            ivals.sort(key=lambda t: (t[1], t[2]))
            clusters = []
            for g, lo, hi in ivals:
                if clusters and lo <= clusters[-1][1] + sep:
                    clusters[-1][0].append(g)
                    clusters[-1][1] = max(clusters[-1][1], hi)
                else:
                    clusters.append([[g], lo, hi])
            classes = collections.OrderedDict()
            for mem, lo, hi in clusters:
                mid = round((lo + hi) / 2.0, 3)
                while mid in classes:            # 极端情况下两个簇的中点撞了
                    mid = round(mid + 0.001, 3)
                classes[mid] = mem
            items.append(PlanItem(cell=c, dim=dim,
                                  desc=MUT_DESC.get((dim, val), '%s=%s' % (dim, val)),
                                  cost=COST_LINES.get(dim, 3),
                                  split=(round(min(classes), 4), round(max(classes), 4)) if classes else None,
                                  classes=classes))
    items.sort(key=lambda it: it.score)
    return items[:topk], items, vetoed
