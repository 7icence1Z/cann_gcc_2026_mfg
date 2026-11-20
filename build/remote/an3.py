"""an3：`row0` 值域普查 —— 参考矩阵的 69 格有没有一格能让 `row0 ∉ {i, -1, i-py[b]}`？

动机（2026-11-18 23:4x）：真机 50 炮把残量压成一句话
  「`0.325E` 个槽里 golden 的 `row0` 既不是 `i` 也不是 `-1`（也不是预填 `0`）」。
如果参考矩阵里**任何一格**都写不出这种 `row0`，那残量就落在**矩阵之外**，
  唯一还没被覆盖的轴是「槽位布局 / 输出顺序」（`slot(i,c)` 到底是 `i*K+c` 还是别的），
  而不是池/顺序/坐标系。这条结论直接决定下一发往哪打。

用法: python an3.py
"""
import io
import os
import re
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import radius_ref as R  # noqa: E402

OUT = os.path.join(HERE, 'ut_out')


def parse_in(path):
    hdr, arrays = {}, {}
    with io.open(path, 'r', encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip().lstrip('\ufeff')
            if ln.startswith('CASE '):
                hdr = dict(re.findall(r'(\w+)=(\S+)', ln))
            elif ln.startswith('PX '):
                arrays['PX'] = [float(v) for v in ln[3:].split()]
            elif ln.startswith('PY '):
                arrays['PY'] = [float(v) for v in ln[3:].split()]
            elif ln.startswith('X '):
                arrays['X'] = [float(v) for v in ln[2:].split()]
            elif ln.startswith('Y '):
                arrays['Y'] = [float(v) for v in ln[2:].split()]
    return hdr, arrays


def build_case(hdr, arrays):
    n, m, d = int(hdr['n']), int(hdr['m']), int(hdr['d'])
    c = types.SimpleNamespace()
    c.x = np.array(arrays['X'], dtype=np.float32).reshape(n, d)
    c.y = np.array(arrays['Y'], dtype=np.float32).reshape(m, d)
    c.k = int(hdr['k'])
    c.r = float(hdr['r'])
    c.ptr_x = np.array([int(v) for v in arrays['PX']], dtype=np.int64)
    c.ptr_y = np.array([int(v) for v in arrays['PY']], dtype=np.int64)
    c.ignore_same = bool(int(hdr.get('ign', '0')))
    c.dtype = 'f32'
    c.dim = d
    return c


def qidx(E, k, py, use_local):
    """每个槽对应的查询号（全局 i 或批内 i-py[b]）"""
    i = np.arange(E) // k
    if not use_local:
        return i
    loc = i.copy()
    b = np.searchsorted(py, i, side='right') - 1
    return i - py[b]


def main():
    tags = [p[:-len('.in.txt')] for p in sorted(os.listdir(OUT)) if p.endswith('.in.txt')]
    print('参考矩阵 %d 格；检查每一格的 row0 值域是否只有 {i, -1, i-py[b]}' % len(R._CELL_BY_NAME))
    print('（若全矩阵都写不出别的值 ⇒ 残量在矩阵之外，属"槽位布局"轴）')
    print()
    bad = []
    for nm in R._CELL_BY_NAME:
        pats = set()
        for tag in tags:
            hdr, arrays = parse_in(os.path.join(OUT, tag + '.in.txt'))
            case = build_case(hdr, arrays)
            k = case.k
            ref = R.golden(case, nm)
            r0 = ref[0]
            E = r0.size
            py = case.ptr_y
            i = qidx(E, k, py, False)
            iloc = qidx(E, k, py, True)
            for name, cand in (('i', i), ('loc', iloc)):
                mask = (r0 != cand) & (r0 != -1)
                if mask.any():
                    pats.add(name)
        # 只要出现过某槽 row0 既非该候选也非 -1，就说明这一格依赖别的坐标系
        if len(pats) == 2:
            bad.append(nm)
    if bad:
        print('!! 存在既非全局号也非批内号的格（%d 个）：' % len(bad))
        for nm in bad:
            print('   ', nm)
    else:
        print('==> 69 格里**没有一格**写出 `row0 ∉ {i, -1, i-py[b]}`。')
        print('    ⇒ 真机那个 `0.325E` 残量不可能由本语义矩阵的任何一格解释，')
        print('      它只能来自矩阵外的轴（槽位布局 / 输出顺序 / 形状）。')


if __name__ == '__main__':
    main()
