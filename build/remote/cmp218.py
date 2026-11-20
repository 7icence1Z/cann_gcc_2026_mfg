# -*- coding: utf-8 -*-
"""把 CPU UT 的 <tag>.in.txt / <tag>.out.txt 与 tools/radius_ref.py 的 MATRIX 逐格对拍。

纪律：
  1) 用 main.cpp 的 LCG 独立重算 X/Y，必须与 .in.txt 逐位相等（否则"我读错了输入"）；
  2) 对拍器自带分辨力自检：把参考输出改坏一个元素，计数器必须变；
  3) 只报"哪个格 0 差"，不猜 golden 是谁。
"""
import io
import sys

import numpy as np

sys.path.insert(0, 'tools')
import radius_ref as R  # noqa: E402

MASK = (1 << 64) - 1


def lcg_points(seed, count):
    g = (seed * 0x9E3779B97F4A7C15 + 1) & MASK
    out = []
    for _ in range(count):
        g = (g * 6364136223846793005 + 1442695040888963407) & MASK
        out.append((g >> 33) & 0xFFFFFFFF)
    return [v % 16 for v in out]


def share(total, parts, idx):
    return total // parts + (1 if idx < total % parts else 0)


def parse_in(path):
    lines = io.open(path, 'r', encoding='utf-8-sig', newline='').read().splitlines()
    head = {}
    for tok in lines[0].split()[1:]:
        if '=' in tok:
            k, v = tok.split('=', 1)
            head[k] = v
    toks = ' '.join(lines[1:]).split()
    ix = toks.index('X')
    iy = toks.index('Y')
    ip = toks.index('PX')
    iq = toks.index('PY')
    xs = [int(float(t)) for t in toks[ix + 1:iy]]
    ys = [int(float(t)) for t in toks[iy + 1:ip]]
    px = [int(t) for t in toks[ip + 1:iq]]
    py = [int(t) for t in toks[iq + 1:]]
    return head, xs, ys, px, py


def parse_out(path):
    lines = io.open(path, 'r', encoding='utf-8-sig', newline='').read().splitlines()
    e = None
    r0 = []
    r1 = []
    for ln in lines:
        f = ln.split()
        if not f:
            continue
        if f[0] == 'CASE':
            for tok in f[1:]:
                if tok.startswith('E='):
                    e = int(tok.split('=')[1])
            continue
        if f[0] == 'SLOT':
            s, a, b = int(f[1]), int(f[2]), int(f[3])
            if s != len(r0):
                raise SystemExit('OUT 槽号不连续: %d != %d' % (s, len(r0)))
            r0.append(a)
            r1.append(b)
    if e is not None and (len(r0) != e or len(r1) != e):
        raise SystemExit('OUT 槽数 %d != E %d' % (len(r0), e))
    return np.vstack([np.array(r0, dtype=np.int64), np.array(r1, dtype=np.int64)])


def build_case(head, xs, ys, px, py):
    n = int(head['n'])
    m = int(head['m'])
    d = int(head['d'])
    k = int(head['k'])
    x = np.asarray(xs, dtype=np.float32).reshape(n, d)
    y = np.asarray(ys, dtype=np.float32).reshape(m, d)
    case = R.CASE(x=x, y=y, r=float(head['r']), k=k,
                  ptr_x=np.asarray(px, dtype=np.int64),
                  ptr_y=np.asarray(py, dtype=np.int64),
                  ignore_same=bool(int(head['ign'])), dtype='f32')
    return case


def score(case, got):
    rows = []
    for c in R.MATRIX:
        try:
            want = R.golden(case, c)
        except Exception as exc:  # noqa: BLE001
            rows.append((c['name'], -1, -1, str(exc)[:60]))
            continue
        if want.shape != got.shape:
            rows.append((c['name'], -1, -1, 'shape %s' % (want.shape,)))
            continue
        bad = want != got
        rows.append((c['name'], int(np.count_nonzero(np.any(bad, axis=0))),
                     int(np.count_nonzero(bad)), ''))
    rows.sort(key=lambda t: (t[2] < 0, t[2]))
    return rows


def main():
    tag = sys.argv[1]
    ind = sys.argv[2]
    outd = sys.argv[3]
    other = sys.argv[4] if len(sys.argv) > 4 else None

    head, xs, ys, px, py = parse_in(ind)
    n, m, d, k = int(head['n']), int(head['m']), int(head['d']), int(head['k'])
    bx, by, seed = int(head['bx']), int(head['by']), int(head['seed'])
    print('== %s  n=%d m=%d d=%d k=%d bx=%d by=%d r=%s ign=%s seed=%d' %
          (tag, n, m, d, k, bx, by, head['r'], head['ign'], seed))

    # ---- 1) 独立重算输入 ----
    exp_px = [0]
    for b in range(bx):
        exp_px.append(exp_px[-1] + share(n, bx, b))
    exp_py = [0]
    for b in range(by):
        exp_py.append(exp_py[-1] + share(m, by, b))
    exp_x = lcg_points(seed, n * d)
    exp_y = lcg_points_after(seed, n * d, m * d)
    checks = [
        ('ptr_x', px, exp_px),
        ('ptr_y', py, exp_py),
        ('X', xs, exp_x),
        ('Y', ys, exp_y),
    ]
    ok = True
    for name, got, exp in checks:
        same = (got == exp)
        if not same:
            ok = False
            bad = next(i for i in range(min(len(got), len(exp))) if got[i] != exp[i])
            print('  IN-MISMATCH %s len %d/%d  first diff @%d  got=%r exp=%r' %
                  (name, len(got), len(exp), bad, got[bad], exp[bad]))
    print('  INPUT-REPRO %s  (X=%d Y=%d PX=%s PY=%s)' %
          ('PASS' if ok else 'FAIL', len(xs), len(ys), px, py))
    if not ok:
        raise SystemExit(2)

    case = build_case(head, xs, ys, px, py)
    got = parse_out(outd)
    print('  OUT shape %s  filled_slots(row0>=0)=%d  sentinel_unwritten=%d' %
          (got.shape, int(np.count_nonzero(got[0] >= 0)),
           int(np.count_nonzero(got[0] == 7777) + np.count_nonzero(got[1] == 7777))))

    # ---- 2) 逐格对拍 ----
    rows = score(case, got)
    best = None
    zeros = [r for r in rows if r[2] == 0]
    nonzero = [r for r in rows if r[2] != 0]
    print('  ZERO-DIFF CELLS %d/%d:' % (len(zeros), len(rows)))
    for name, slots, elems, note in zeros:
        print('    = %-38s' % name)
    print('  NEAREST NON-ZERO:')
    for name, slots, elems, note in nonzero[:6]:
        print('    ~ %-38s slots=%-4d elems=%-4d %s' % (name, slots, elems, note))
    if rows and rows[0][2] == 0:
        best = rows[0][0]
        print('  ==> EXACT MATCH cell = %s' % best)
    elif rows:
        print('  ==> NO EXACT CELL; best = %s (%d elems)' % (rows[0][0], rows[0][2]))

    # ---- 3) 分辨力自检 ----
    if best is not None:
        want = R.golden(case, next(c for c in R.MATRIX if c['name'] == best))
        corrupt = got.copy()
        corrupt[0, 0] = corrupt[0, 0] + 1
        s, e = int(np.count_nonzero(np.any(want != corrupt, axis=0))), int(np.count_nonzero(want != corrupt))
        print('  SELF-TEST corrupt one elem -> slots=%d elems=%d  %s' %
              (s, e, 'OK' if (s, e) == (1, 1) else 'FAIL'))
        assert (s, e) == (1, 1), 'comparator has no resolving power'

    # ---- 4) 与另一核数的输出逐槽比（并行自洽） ----
    if other:
        g2 = parse_out(other)
        ne = int(np.count_nonzero(got != g2))
        cols = int(np.count_nonzero(np.any(got != g2, axis=0)))
        print('  PARALLEL opponent %s : elems_diff=%d slots_diff=%d  %s' %
              (other.split('/')[-1], ne, cols, 'SAME' if ne == 0 else 'DIFFER'))
        if ne:
            for c in range(min(cols, 6)):
                j = int(np.nonzero(np.any(got != g2, axis=0))[0][c])
                print('    slot %d  A=(%d,%d)  B=(%d,%d)' %
                      (j, got[0, j], got[1, j], g2[0, j], g2[1, j]))
    return 0


def lcg_points_after(seed, skip, count):
    g = (seed * 0x9E3779B97F4A7C15 + 1) & MASK
    for _ in range(skip):
        g = (g * 6364136223846793005 + 1442695040888963407) & MASK
    out = []
    for _ in range(count):
        g = (g * 6364136223846793005 + 1442695040888963407) & MASK
        out.append(((g >> 33) & 0xFFFFFFFF) % 16)
    return out


if __name__ == '__main__':
    sys.exit(main())
