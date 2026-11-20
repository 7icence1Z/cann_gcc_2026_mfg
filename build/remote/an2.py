"""CPU UT 结果第二轮分析：真 kernel 的输出 vs tools/radius_ref.py 的每一个语义格。

用法: python an2.py
读 build/remote/ut_out/*.in.txt + *.out.txt
"""
import io
import os
import re
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_ref as R  # noqa: E402

OUT = os.path.join(HERE, 'ut_out')


def parse_in(path):
    hdr = {}
    arrays = {}
    with io.open(path, 'r', encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip().lstrip('\ufeff')
            if not ln:
                continue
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


def parse_out(path):
    hdr = {}
    slots = []
    with io.open(path, 'r', encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip().lstrip('\ufeff')
            if not ln:
                continue
            if ln.startswith('CASE '):
                hdr = dict(re.findall(r'(\w+)=(\S+)', ln))
            elif ln.startswith('SLOT '):
                _, s, a, b = ln.split()
                slots.append((int(a), int(b)))
    return hdr, slots


def build_case(hdr, arrays):
    n = int(hdr['n'])
    m = int(hdr['m'])
    d = int(hdr['d'])
    x = np.array(arrays['X'], dtype=np.float32).reshape(n, d)
    y = np.array(arrays['Y'], dtype=np.float32).reshape(m, d)
    c = types.SimpleNamespace()
    c.x = x
    c.y = y
    c.k = int(hdr['k'])
    c.r = float(hdr['r'])
    c.ptr_x = np.array([int(v) for v in arrays['PX']], dtype=np.int64)
    c.ptr_y = np.array([int(v) for v in arrays['PY']], dtype=np.int64)
    c.ignore_same = bool(int(hdr.get('ign', '0')))
    c.dtype = 'f32'
    c.dim = d
    return c


def main():
    names = list(R._CELL_BY_NAME.keys())
    print('cells: %d' % len(names))
    tags = sorted(os.path.basename(p)[:-len('.in.txt')]
                  for p in os.listdir(OUT) if p.endswith('.in.txt'))
    print('cases with .in.txt: %s' % tags)

    for tag in tags:
        hdr, arrays = parse_in(os.path.join(OUT, tag + '.in.txt'))
        case = build_case(hdr, arrays)
        ohdr, slots = parse_out(os.path.join(OUT, tag + '.out.txt'))
        E = len(slots)
        got = np.array([[a for a, b in slots], [b for a, b in slots]], dtype=np.int64)
        print()
        print('=' * 78)
        print('case %s  E=%d  bx=%s by=%s r=%s k=%s ign=%s'
              % (tag, E, hdr['bx'], hdr['by'], hdr['r'], hdr['k'], hdr.get('ign', '0')))
        print('  真 kernel 输出（前 12 槽）: %s' % ' '.join('(%d,%d)' % (a, b) for a, b in slots[:12]))
        scores = []
        for nm in names:
            try:
                ref = R.golden(case, nm)
            except Exception as e:  # noqa: BLE001
                scores.append((nm, -1, str(e)))
                continue
            if ref.shape != got.shape:
                scores.append((nm, -2, 'shape %s' % (ref.shape,)))
                continue
            nd = int((ref != got).sum())
            scores.append((nm, nd, ''))
        scores.sort(key=lambda t: (t[1] if t[1] >= 0 else 10 ** 9))
        print('  vs 每个参考格（diff = 不同的元素个数，2E=%d）:' % (2 * E))
        for nm, nd, err in scores[:6]:
            print('    %-42s diff=%-5s %s' % (nm, nd, err))
        eq = [x for x in scores if x[1] == 0]
        print('  ==> 完全相同的格: %s' % (', '.join(nm for nm, _, _ in eq) if eq else '（无）'))


if __name__ == '__main__':
    main()
