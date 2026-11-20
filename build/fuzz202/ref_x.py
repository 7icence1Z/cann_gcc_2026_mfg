# -*- coding: utf-8 -*-
"""build/fuzz202/ref_x.py -- independent numpy golden for `04 Radius`.

Base: build/stmtfresh/fresh_ref.py (a numpy reconstruction written only from
data/statements.md L242-L310, 12/12 self-test PASS, and NOT derived from
tools/radius_ref.py).  This file is that reference *extended*, in my own
directory; fresh_ref.py itself is left untouched.

What is new here (X1..X4), and why
---------------------------------
X1  bx != by is an explicit, documented parameter instead of an IndexError.
    The statement never asserts Bx == By.  "query i -> y-batch b ->
    x-batch b's window [ptr_x[b], ptr_x[b+1])" is the literal reading, and it
    is total only while b < Bx.  When a query lands in a y-batch b >= Bx:
        beyond='empty'  -> that query's whole slot range is (-1, -1)
                           (there is no x batch b, so nothing can be scanned)
        beyond='clamp'  -> scan the last existing x batch [ptr_x[Bx-1], ptr_x[Bx])
    fresh_ref just raises IndexError there (ptr_x[b+1] out of range), and the
    judge's own numpy golden would raise too, so an input with b >= Bx can
    only exist if the judge's golden clamps.  Both readings are kept so the
    kernel can be measured against each one separately.

X2  r <= 0 means "no hits at all", per statement L271 ("r = 0 时无命中，该查询
    槽位全为 (-1,-1)") and the contract card.  fresh_ref follows only L254
    (d2 <= r*r) and therefore *does* emit coincident points at r = 0; that is
    the known T8 conflict.  Here it is a parameter (r_zero_no_hit) so the
    conflict can be quantified instead of silently producing fake diffs.

X3  A second, independent implementation (`golden_vec`, vectorised over j)
    that has to agree with the loop implementation on every single case.
    Any disagreement would be a bug in my own golden, and the driver asserts
    it before using either.

X4  `hit_counts` / `first_hits` helpers: the un-truncated hit list of a query
    in scan order, used by the driver's "hits == k" / "hits == k+1" family and
    by the minimal-reproduction hand calculation.

Numerics: d2 is accumulated in float32 in exactly the kernel's association
order ((0 + a0*a0) + a1*a1 [+ a2*a2], and a0*a0 + a1*a1 for D == 2 -- the two
associations are bit-identical because 0 + x == x for x >= +0).
"""
import numpy as np

FILL = -1


# ---------------------------------------------------------------- batch map
def batch_of(i, py, by):
    """y-batch index of query i: max{b : py[b] <= i}, clamped to [0, by-1].

    For a monotone py this equals searchsorted(py, i, 'right') - 1, which is
    also what the kernel's "binary search on q0 + monotone ramp" produces,
    including the duplicate-entry (empty batch) cases.
    """
    b = int(np.searchsorted(py, i, side='right')) - 1
    if b < 0:
        b = 0
    if b > by - 1:
        b = by - 1
    return b


def window_of(b, px, bx, beyond):
    """(start, stop) of the x scan window for x-batch b, half-open."""
    if b < bx:
        return int(px[b]), int(px[b + 1])
    if beyond == 'clamp' and bx > 0:
        return int(px[bx - 1]), int(px[bx])
    if beyond == 'empty':
        return 0, 0
    raise ValueError('unknown beyond=%r' % (beyond,))


# ------------------------------------------------------- distance, float32
def d2_of(xf, yf, j, i, dim):
    """||x[j] - y[i]||^2 in float32, same association order as the kernel."""
    d2 = np.float32(0.0)
    for dd in range(dim):
        t = np.float32(xf[j, dd] - yf[i, dd])
        d2 = np.float32(d2 + np.float32(t * t))
    return d2


# ------------------------------------------------------------------ golden
def golden_loop(x, y, ptr_x, ptr_y, r, k, ignore_same=False,
                beyond='empty', r_zero_no_hit=True):
    """Literal per-query scan.  Returns (2, M*K) int64."""
    xf = np.ascontiguousarray(x, dtype=np.float32)
    yf = np.ascontiguousarray(y, dtype=np.float32)
    n, dim = int(xf.shape[0]), int(xf.shape[1])
    m = int(yf.shape[0])
    px = np.ascontiguousarray(ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(ptr_y, dtype=np.int64).reshape(-1)
    bx, by = int(px.size) - 1, int(py.size) - 1
    _check_ptr(px, n, 'ptr_x')
    _check_ptr(py, m, 'ptr_y')
    k = int(k)
    e = m * k
    out = np.full((2, e), FILL, dtype=np.int64)
    if k <= 0 or m <= 0:
        return out
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    gate = True if not r_zero_no_hit else bool(r32 > 0.0)
    for i in range(m):
        b = batch_of(i, py, by)
        xs, xe = window_of(b, px, bx, beyond)
        cnt = 0
        if gate:
            for j in range(xs, xe):
                if cnt == k:
                    break
                if ignore_same and j == i:
                    continue
                if d2_of(xf, yf, j, i, dim) <= r2:
                    out[0, i * k + cnt] = i
                    out[1, i * k + cnt] = j
                    cnt += 1
        for c in range(cnt, k):
            out[0, i * k + c] = FILL
            out[1, i * k + c] = FILL
    return out


def golden_vec(x, y, ptr_x, ptr_y, r, k, ignore_same=False,
               beyond='empty', r_zero_no_hit=True):
    """Same semantics, vectorised over j.  Independent code path (X3)."""
    xf = np.ascontiguousarray(x, dtype=np.float32)
    yf = np.ascontiguousarray(y, dtype=np.float32)
    n, dim = int(xf.shape[0]), int(xf.shape[1])
    m = int(yf.shape[0])
    px = np.ascontiguousarray(ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(ptr_y, dtype=np.int64).reshape(-1)
    bx, by = int(px.size) - 1, int(py.size) - 1
    _check_ptr(px, n, 'ptr_x')
    _check_ptr(py, m, 'ptr_y')
    k = int(k)
    e = m * k
    out = np.full((2, e), FILL, dtype=np.int64)
    if k <= 0 or m <= 0:
        return out
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    gate = True if not r_zero_no_hit else bool(r32 > 0.0)
    for i in range(m):
        b = batch_of(i, py, by)
        xs, xe = window_of(b, px, bx, beyond)
        if not gate or xs >= xe:
            continue
        win = np.arange(xs, xe, dtype=np.int64)
        d2 = np.zeros(win.size, dtype=np.float32)
        for dd in range(dim):
            t = xf[win, dd] - np.float32(yf[i, dd])
            d2 = d2 + t * t
        sel = win[d2 <= r2]
        if ignore_same:
            sel = sel[sel != i]
        sel = sel[:k]
        if sel.size:
            out[0, i * k:i * k + sel.size] = i
            out[1, i * k:i * k + sel.size] = sel
    return out


def first_hits(x, y, ptr_x, ptr_y, r, i, ignore_same,
               beyond='empty', r_zero_no_hit=True):
    """Un-truncated hit list of query i in scan order (for hand calculations)."""
    xf = np.ascontiguousarray(x, dtype=np.float32)
    yf = np.ascontiguousarray(y, dtype=np.float32)
    n, dim = int(xf.shape[0]), int(xf.shape[1])
    px = np.ascontiguousarray(ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(ptr_y, dtype=np.int64).reshape(-1)
    bx, by = int(px.size) - 1, int(py.size) - 1
    b = batch_of(i, py, by)
    xs, xe = window_of(b, px, bx, beyond)
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    gate = True if not r_zero_no_hit else bool(r32 > 0.0)
    hits = []
    if not gate:
        return b, (xs, xe), hits
    for j in range(xs, xe):
        if ignore_same and j == i:
            continue
        if d2_of(xf, yf, j, i, dim) <= r2:
            hits.append(j)
    return b, (xs, xe), hits


def hit_counts(x, y, ptr_x, ptr_y, r, ignore_same,
               beyond='empty', r_zero_no_hit=True):
    """Per-query un-truncated hit count (int64 array of length M)."""
    xf = np.ascontiguousarray(x, dtype=np.float32)
    yf = np.ascontiguousarray(y, dtype=np.float32)
    n, dim = int(xf.shape[0]), int(xf.shape[1])
    m = int(yf.shape[0])
    px = np.ascontiguousarray(ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(ptr_y, dtype=np.int64).reshape(-1)
    bx, by = int(px.size) - 1, int(py.size) - 1
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    gate = True if not r_zero_no_hit else bool(r32 > 0.0)
    cnt = np.zeros(m, dtype=np.int64)
    if not gate:
        return cnt
    for i in range(m):
        b = batch_of(i, py, by)
        xs, xe = window_of(b, px, bx, beyond)
        if xs >= xe:
            continue
        win = np.arange(xs, xe, dtype=np.int64)
        d2 = np.zeros(win.size, dtype=np.float32)
        for dd in range(dim):
            t = xf[win, dd] - np.float32(yf[i, dd])
            d2 = d2 + t * t
        sel = win[d2 <= r2]
        if ignore_same:
            sel = sel[sel != i]
        cnt[i] = sel.size
    return cnt


# ------------------------------------------------------------------- checks
def _check_ptr(p, length, name):
    if p.size < 2:
        raise ValueError('%s needs >= 2 entries, got %d' % (name, p.size))
    if int(p[0]) != 0:
        # statement L267/L268 pin ptr[0] = 0 for the single-batch call and give
        # no other value, so a non-zero first entry is off-contract; allowed
        # here only so the driver can probe it deliberately.
        if int(p[0]) < 0:
            raise ValueError('%s[0] must be >= 0' % name)
    if int(p[-1]) != int(length):
        raise ValueError('%s[-1] == %d != %d' % (name, int(p[-1]), int(length)))
    if np.any(np.diff(p) < 0):
        raise ValueError('%s is not monotone: %s' % (name, p.tolist()))


# ---------------------------------------------------------------- selftest
def _mk(x, y, px, py, r, k, ign=False):
    return (np.asarray(x, dtype=np.float32), np.asarray(y, dtype=np.float32),
            np.asarray(px, dtype=np.int64), np.asarray(py, dtype=np.int64),
            float(r), int(k), bool(ign))


def selftest():
    fails = []

    def chk(name, cond, extra=''):
        if not cond:
            fails.append(name)
        print(('PASS ' if cond else 'FAIL ') + name + ('  ' + extra if extra else ''))

    # T1 statement's functional example (L295-L302)
    c = _mk([[0, 0], [1, 0], [5, 5]], [[0, 0]], [0, 3], [0, 1], 1.5, 2)
    g = golden_loop(*c)
    chk('T1 statement example == [[0,0],[0,1]]', g.tolist() == [[0, 0], [0, 1]],
        str(g.tolist()))

    # T2 bx != by, bx > by: y-batch 0 -> x-batch 0 only
    x2 = np.array([[0., 0.], [1., 0.], [9., 9.], [9.5, 9.5]], dtype=np.float32)
    y2 = np.array([[0., 0.], [9., 9.]], dtype=np.float32)
    g = golden_loop(x2, y2, [0, 2, 4], [0, 2], 100.0, 8)
    chk('T2 bx=2,by=1: both queries scan x-batch 0 = [0,2)',
        g[1, 0:2].tolist() == [0, 1] and g[1, 8:10].tolist() == [0, 1],
        str(g.tolist()))
    chk('T2 unfilled tail is (-1,-1)',
        g[1, 2:8].tolist() == [-1] * 6 and g[0, 2:8].tolist() == [-1] * 6)

    # T3 bx < by with b >= bx: 'empty' vs 'clamp'
    x3 = np.array([[0., 0.], [9., 9.]], dtype=np.float32)
    y3 = np.array([[0., 0.], [9., 9.]], dtype=np.float32)
    ge = golden_loop(x3, y3, [0, 2], [0, 1, 2], 100.0, 4, beyond='empty')
    gc = golden_loop(x3, y3, [0, 2], [0, 1, 2], 100.0, 4, beyond='clamp')
    chk('T3 bx=1,by=2: beyond=clamp -> full array for query 1',
        gc[1, 4:6].tolist() == [0, 1], str(gc.tolist()))
    chk('T3 bx=1,by=2: beyond=empty -> (-1,-1) for query 1',
        ge[1, 4:8].tolist() == [-1] * 4, str(ge.tolist()))

    # T4 first-K by scan order, not nearest-K (L255)
    c4 = _mk([[0.9, 0], [0.0, 0], [0.5, 0]], [[0., 0.]], [0, 3], [0, 1], 2.0, 1)
    chk('T4 first-K scan order picks j=0', golden_loop(*c4)[1].tolist() == [0],
        str(golden_loop(*c4).tolist()))

    # T5 d2 == r*r is inclusive (L254)
    c5 = _mk([[1.0, 0.0]], [[0.0, 0.0]], [0, 1], [0, 1], 1.0, 4)
    chk('T5 d2 == r*r is a HIT', golden_loop(*c5)[1, 0] == 0,
        str(golden_loop(*c5).tolist()))

    # T6 r = 0: contract reading (no hits) vs pure-L254 reading (hit)
    c6 = _mk([[0.0, 0.0]], [[0.0, 0.0]], [0, 1], [0, 1], 0.0, 4)
    g_contract = golden_loop(*c6)
    g_l254 = golden_loop(*c6, r_zero_no_hit=False)
    chk('T6 r=0 contract reading -> all (-1,-1)',
        g_contract.tolist() == [[-1] * 4, [-1] * 4], str(g_contract.tolist()))
    chk('T6 r=0 pure-L254 reading -> one hit (documented T8 conflict)',
        g_l254[1, 0] == 0, str(g_l254.tolist()))

    # T7 ignore_same compares GLOBAL indices (L254/L279)
    c7 = _mk([[0, 0], [0, 0], [0, 0]], [[0, 0], [0, 0], [0, 0]],
             [0, 3], [0, 3], 10.0, 8, True)
    g = golden_loop(*c7)
    ok = not np.any(g[0][g[0] != -1] == g[1][g[0] != -1])
    chk('T7 single batch ign: never collects j == i', ok, str(g.tolist()))

    # T8 empty x batch -> that batch's queries all (-1,-1) (L271)
    x8 = np.array([[0., 0.], [5., 5.]], dtype=np.float32)
    y8 = np.array([[0., 0.], [5., 5.]], dtype=np.float32)
    g = golden_loop(x8, y8, [0, 0, 2], [0, 1, 2], 1.0, 2)
    chk('T8 empty x-batch 0: query 0 gets all (-1,-1)',
        g[0, 0:2].tolist() == [-1, -1] and g[1, 0:2].tolist() == [-1, -1],
        str(g.tolist()))
    chk('T8 query 1 (x-batch 1) sees j=1', g[1, 2] == 1, str(g.tolist()))

    # T9 loop == vec on a random multi-batch case
    rng = np.random.default_rng(7)
    for t in range(60):
        n = int(rng.integers(1, 25))
        m = int(rng.integers(1, 12))
        dim = int(rng.choice([2, 3]))
        bx = int(rng.integers(1, 5))
        by = int(rng.integers(1, 5))
        px = np.concatenate(([0], np.sort(rng.integers(0, n + 1, bx - 1)), [n]))
        py = np.concatenate(([0], np.sort(rng.integers(0, m + 1, by - 1)), [m]))
        k = int(rng.choice([1, 2, 3, 4, 8]))
        r = float(rng.choice([0.0, 0.5, 1.0, 2.5]))
        ign = bool(rng.integers(0, 2))
        x = rng.integers(-4, 5, (n, dim)).astype(np.float32)
        yy = rng.integers(-4, 5, (m, dim)).astype(np.float32)
        a = golden_loop(x, yy, px, py, r, k, ign)
        b = golden_vec(x, yy, px, py, r, k, ign)
        if not np.array_equal(a, b):
            fails.append('T9 loop!=vec t=%d' % t)
            print('FAIL T9 loop != vec at t=%d' % t)
            break
    else:
        print('PASS T9 loop == vec on 60 random cases')

    print('---')
    print('FAILS = %d %s' % (len(fails), fails))
    return 0 if not fails else 1


if __name__ == '__main__':
    raise SystemExit(selftest())
