# -*- coding: utf-8 -*-
"""Radius operator -- independent, literal numpy reference.

SOLE source of semantics: ``data/statements.md`` section
``## 04 点云计算：Radius`` (L242-L311).  Every decision cites the line it comes
from.  The 14 decision points (11 where the text is silent or admits two
readings, plus A5/A8/A9 contract or degenerate-edge choices) are tagged with
``AMBIGUOUS`` A1...A14 and enumerated in ``FINDINGS.md`` §3/§8; the defaults are
the plain-text reading.

Literal reading in one paragraph
--------------------------------
A query ``i`` belongs to the y-batch ``b`` with ``ptr_y[b] <= i < ptr_y[b+1]``.
Its candidates are exactly ``x[ptr_x[b] : ptr_x[b+1]]`` (same batch: L253 says
the scan starts at the batch start, L308/L310 forbid cross-batch pairs).
Candidates are visited with ascending global ``j``; a candidate qualifies when
``d2 <= r*r`` (``d2`` in float32) and, if ``ignore_same_index``, ``j != i``;
the first ``k`` qualifying ``j`` in scan order are written to the query's own
slot range ``[i*k, (i+1)*k)`` as ``(i, j)``; every other slot is ``(-1, -1)``.

The keyword-only switches (``scan_stop`` / ``row_coord`` / ``exclude_coord`` /
``rank`` / ``threshold_mode``) exist only so that each textual ambiguity can be
*measured* instead of guessed.  Every non-default branch is labelled
NON-LITERAL because it contradicts a stated prohibition.

This is an oracle, not a kernel: O(M*N) time, one query at a time.
"""

from __future__ import annotations

import numpy as np

__all__ = ["radius_ref", "radius_ref_flat", "flatten_slots"]


# ---------------------------------------------------------------------------
# input handling
# ---------------------------------------------------------------------------

def _to_float32(a, name):
    """L291: 'float32 / float16 原生支持'; L253: '...（float32 计算）'.

    # AMBIGUOUS A1: the spec only defines float32 and float16 inputs (L265/L266).
    # A float64 array is outside the spec.  Reading 1: reject it.  Reading 2
    # (chosen): narrow it to float32, i.e. treat the caller's values as already
    # rounded, so the oracle can also be fed float64 test data.
    """
    arr = np.asarray(a)
    if arr.ndim != 2:
        raise ValueError("%s must be 2-D (rows, D), got shape %r" % (name, arr.shape))
    if not np.issubdtype(arr.dtype, np.floating):
        raise TypeError("%s must be a float array, got dtype %r" % (name, arr.dtype))
    return arr.astype(np.float32, copy=False)


def _check_ptr(p, length, name):
    """L267/L268: 'ptr_x | (Rx) | int64 | x 的 batch 边界，Rx = Bx+1，单调不减且
    ptr_x[Bx] = N'; L271: 'ptr_x/ptr_y 为必选输入，允许空 batch（ptr 相邻元素相等）'.

    # AMBIGUOUS A2: the section never states ptr[0] == 0.  Reading 1: a CSR-style
    # pointer implies it, so require it.  Reading 2 (chosen): enforce only what is
    # written (integer, length >= 2, non-decreasing, last == rows) and let the
    # intervals speak for themselves; a leading gap would simply leave a prefix
    # of the tensor unowned rather than being an error.
    """
    arr = np.asarray(p)
    if arr.ndim != 1:
        raise ValueError("%s must be 1-D, got shape %r" % (name, arr.shape))
    if arr.size < 2:
        raise ValueError("%s needs at least 2 entries (Rx = Bx+1), got %d" % (name, arr.size))
    if not np.issubdtype(arr.dtype, np.integer):
        raise TypeError("%s must be an integer array, got dtype %r" % (name, arr.dtype))
    arr = arr.astype(np.int64, copy=False)
    if int(arr[-1]) != int(length):
        raise ValueError("%s[-1] must equal the row count %d, got %d"
                         % (name, length, int(arr[-1])))
    if np.any(np.diff(arr) < 0):
        raise ValueError("%s must be non-decreasing (L267/L268)" % name)
    return arr


def _query_batch(i, ptr_y):
    """L252: '对每个查询点 y[i]（按 i 升序）'; L268: ptr_y are the y batch bounds.

    Empty batches (ptr_y[b] == ptr_y[b+1]) own no query, so side='right'
    automatically returns the batch that actually contains i.

    # AMBIGUOUS A3: when Bx != By the text does not say how y-batches map to
    # x-batches (L271 only says cross-batch pairing is forbidden).  Reading 1:
    # pair by ordinal b (chosen).  Reading 2: clamp b to the last x-batch.
    # Reading 3: match by coordinates/keys.  Under reading 1 a query whose
    # ordinal has no x-batch has no candidates and stays (-1,-1).
    """
    b = int(np.searchsorted(ptr_y, i, side="right")) - 1
    if b < 0 or b + 1 > ptr_y.size - 1:
        return -1
    return b


def _threshold(r, mode):
    """L253: 'd2 <= r*r'.  L277: r is a float attribute.

    # AMBIGUOUS A4: where is r*r rounded?  Reading 1 'float32' (chosen): round r
    # once to float32 and square in float32 -- the whole predicate is float32.
    # Reading 2 'float64': compare the real r*r against the float32 d2 value
    # (d2 promoted to float64).  Reading 2b: write `d2 <= r*r` with a Python
    # float r; numpy 2 keeps r*r in float64 and only then narrows the scalar for
    # the float32 comparison, i.e. the threshold is float32(real r*r), which can
    # differ from reading 1 by one ulp (r=0.1 is such a case).  All three are
    # within ~1 float32 ulp of each other; the difference is visible only when a
    # d2 lands in that sliver, never when r*r is exactly representable.
    """
    if mode == "float32":
        r32 = np.float32(r)
        return r32 * r32
    if mode == "float64":
        return float(r) * float(r)
    raise ValueError("threshold_mode must be 'float32' or 'float64'")


# ---------------------------------------------------------------------------
# main reference
# ---------------------------------------------------------------------------

def radius_ref(x, y, ptr_x, ptr_y, r, k, ignore_same_index=False, *,
               scan_stop="batch", row_coord="global", exclude_coord="global",
               rank="scan", threshold_mode="float32", check_inputs=True):
    """Literal Radius reference.

    Parameters
    ----------
    x : (N, D) float array       -- reference points                 (L265)
    y : (M, D) float array       -- query points                     (L266)
    ptr_x : (Bx+1,) int array    -- x batch boundaries               (L267)
    ptr_y : (By+1,) int array    -- y batch boundaries               (L268)
    r : float                    -- radius, r >= 0                   (L271, L277)
    k : int                      -- max_num_neighbors                (L278)
    ignore_same_index : bool     -- drop j == i                       (L279)

    Returns
    -------
    out : (2, M, k) int64
        out[0, i, s] = query index, out[1, i, s] = reference x index,
        unfilled = (-1, -1).                                          (L257)
        # AMBIGUOUS A5: L269 writes the output as (2, E) with E = M*k.  The task
        # contract asks for (2, M, k).  Both are the same buffer because slots
        # are per-query contiguous (L256); flatten_slots() returns (2, E).

    Keyword-only (non-literal switches; defaults = the literal reading)
    ------------------------------------------------------------------
    scan_stop : "batch" (literal) | "suffix" | "all"
        "batch"  : scan j in [ptr_x[b], ptr_x[b+1])                  (L253+L310)
        "suffix" : scan j in [ptr_x[b], N)      -- NON-LITERAL, pairs across
                   batch boundaries, forbidden by L308/L310
        "all"    : scan j in [0, N)             -- NON-LITERAL, same reason
        # AMBIGUOUS A12: L253 says where the scan STARTS ('按 j = x 批内起始
        # 序号升序扫描') but never says where it STOPS.  Reading 1 (chosen):
        # stop at the end of the same x batch, forced by '禁止跨 batch 配对'
        # (L308/L310).  Reading 2: start at the batch start and run to N.
        # Reading 3: scan all of x.  Readings 2/3 are only distinguishable on
        # multi-batch input; on one batch all three are identical.
    row_coord : "global" (literal) | "local"
        "global": row0 = i, row1 = j                                  (L257/L269)
        "local" : row0 = i - ptr_y[b], row1 = j - ptr_x[b]
                  # AMBIGUOUS A6: L257/L269 say 'query index' / 'reference x
                  # index' (global by L254's '全局序号'), but L254's parenthesis
                  # '同一 batch 内即 j = i - ptr_x[b]' is written in batch-local
                  # coordinates, so a batch-local output is a real second
                  # reading.  Mixed conventions (row0 global, row1 local) are
                  # NOT a reading of one sentence; obtain them from two calls.
    exclude_coord : "global" (literal) | "local"
        "global": drop j == i                                         (L254)
        "local" : drop (j - ptr_x[b]) == (i - ptr_y[b])
        # AMBIGUOUS A11: same parenthesis; the two differ only when the batch
        # bases differ (ptr_x[b] != ptr_y[b]).
    rank : "scan" (literal) | "distance"
        "scan"    : keep the first k in ascending j                   (L253/L255)
        "distance": sort candidates by d2 then keep k -- NON-LITERAL,
                    explicitly forbidden by L255/L310
        # AMBIGUOUS A13: it is only a difference in which k are kept, and it
        # is unobservable when a query has <= k candidates.
    threshold_mode : "float32" (default) | "float64"   -- see _threshold()
    check_inputs : bool
        validate D in {2,3} (L271) and the pointer contract (L267/L268).

    Float32 arithmetic detail
    -------------------------
    # AMBIGUOUS A7: L253 fixes float32 for d2 but not the accumulation order of
    # the squared terms.  We accumulate left to right, ((d0^2 + d1^2) + d2^2),
    # which is the order the formula is written in.  For D in {2,3} an FMA or a
    # dot-product kernel could differ by <1 ulp, which can only matter exactly
    # at the radius boundary.
    """
    X = _to_float32(x, "x")
    Y = _to_float32(y, "y")
    n, d = X.shape
    m = Y.shape[0]
    if X.shape[1] != Y.shape[1]:
        raise ValueError("x and y must have the same D, got %d vs %d"
                         % (X.shape[1], Y.shape[1]))
    if check_inputs and d not in (2, 3):
        # L271: 'D ∈ {2, 3}'
        raise ValueError("D must be 2 or 3 (L271), got %d" % d)

    px = _check_ptr(ptr_x, n, "ptr_x")
    py = _check_ptr(ptr_y, m, "ptr_y")

    k = int(k)
    if k < 0:
        raise ValueError("max_num_neighbors must be >= 0, got %d" % k)
    # L271: 'r >= 0（r = 0 时无命中，该查询槽位全为 (-1,-1)）'
    r = float(r)
    if r < 0 or not np.isfinite(r):
        raise ValueError("r must be finite and >= 0 (L271), got %r" % r)

    # L257: '未命中槽位填充 (-1, -1)'; L310 forbids any other fill value.
    # AMBIGUOUS A8: row 0 of an unfilled slot is also -1, not i.  The sentence
    # says the slot pair is (-1,-1) and L310 forbids 0; this is the only reading
    # satisfying both, but it does mean row 0 is not 'the query index' there.
    out = np.full((2, m, k), -1, dtype=np.int64)

    if k == 0:
        # L271 gives no bound on max_num_neighbors; E = M*k = 0 is degenerate.
        # AMBIGUOUS A9: not specified; an empty (2, M, 0) output is the only
        # shape consistent with the per-query slot range.
        return out

    r2 = _threshold(r, threshold_mode)
    zero_radius = (r == 0.0)
    # L279: 'ignore_same_index | bool | False | 跳过 j == i 的索引对';
    # L271: 'ignore_same_index 用于 x 与 y 为同一点集时剔除自身配对'.
    # AMBIGUOUS A14: reading 1 (chosen): apply '跳过 j == i' whenever the flag
    # is set, since the text never defines how to detect '同一点集'.  Reading 2:
    # only apply it if x and y are the same point set (undefined; would need a
    # value comparison that the spec does not describe).  Reading 1 is the only
    # implementable one without inventing a same-set test.
    ignore = bool(ignore_same_index)

    for i in range(m):
        # L271: r = 0 means 'no hit at all', which overrides the <= test: with
        # r = 0 a coincident point has d2 == 0 <= 0 and would otherwise hit.
        # AMBIGUOUS A10: honouring both L253 ('d2 <= r*r') and L271 ('r = 0 时
        # 无命中') needs this short-circuit.  Alternatives: (a) strict '<', then
        # r=0 is empty for free but L253's '<=' is false; (b) '<=' with no
        # override, then L271 is false.  Chosen: (i) '<= plus override', the
        # only reading consistent with both sentences.
        if zero_radius:
            continue

        b = _query_batch(i, py)
        if b < 0 or b + 1 >= px.size:
            continue

        xb = int(px[b])
        xe = int(px[b + 1])
        if scan_stop == "suffix":       # NON-LITERAL diagnostic branch
            xe = n
        elif scan_stop == "all":        # NON-LITERAL diagnostic branch
            xb, xe = 0, n
        elif scan_stop != "batch":
            raise ValueError("scan_stop must be 'batch', 'suffix' or 'all'")
        if xe <= xb:
            # L271: empty batch -> the queries that own it have no candidate.
            continue

        # L253: d2 = ||x[j] - y[i]||^2 in float32.
        diff = X[xb:xe] - Y[i]                      # float32 (both operands)
        d2 = diff[:, 0] * diff[:, 0]
        for t in range(1, d):
            d2 = d2 + diff[:, t] * diff[:, t]       # left-to-right, float32

        # L253: '若 d2 <= r*r 且未被 ignore_same_index 剔除，收集 (i, j)'.
        hit = d2 <= r2
        # L254: '剔除条件 = x 的全局序号等于查询全局序号 i'.
        if ignore:
            gidx = np.arange(xb, xe, dtype=np.int64)
            if exclude_coord == "global":
                hit &= (gidx != i)
            elif exclude_coord == "local":
                hit &= ((gidx - xb) != (i - int(py[b])))
            else:
                raise ValueError("exclude_coord must be 'global' or 'local'")

        js = np.flatnonzero(hit)                     # ascending global j (L253)
        if rank == "distance":                       # NON-LITERAL diagnostic
            # Stable sort keeps ascending j among equal d2.  L255/L310 forbid
            # this ordering for the real operator.
            js = js[np.argsort(d2[js], kind="stable")]
        elif rank != "scan":
            raise ValueError("rank must be 'scan' or 'distance'")

        # L255: '收满 max_num_neighbors 个后停止（first-K 截断 ...）'
        js = js[:k]
        c = int(js.size)
        if c == 0:
            continue

        # L256: query i owns slots [i*k, (i+1)*k); L257: out[0,s] = i,
        # out[1,s] = j, in scan order.
        j_global = js + xb
        if row_coord == "global":
            out[0, i, :c] = i
            out[1, i, :c] = j_global
        elif row_coord == "local":
            out[0, i, :c] = i - int(py[b])
            out[1, i, :c] = js
        else:
            raise ValueError("row_coord must be 'global' or 'local'")

    return out


def flatten_slots(out):
    """(2, M, k) -> (2, E) with E = M*k, the shape written at L269.

    L256 fixes the slot range of query i to [i*k, (i+1)*k), so the (2, M, k)
    array is exactly the (2, E) buffer reshaped (C order) -- no copy needed.
    """
    out = np.asarray(out)
    if out.ndim != 3 or out.shape[0] != 2:
        raise ValueError("expected (2, M, k), got %r" % (out.shape,))
    return out.reshape(2, -1)


def radius_ref_flat(*args, **kwargs):
    """radius_ref(...) returned as the (2, E) buffer of L269."""
    return flatten_slots(radius_ref(*args, **kwargs))


# ---------------------------------------------------------------------------
# statement's own functional example (L295-L302)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # L295: x = [[0,0],[1,0],[5,5]], y = [[0,0]], r = 1.5,
    #       max_num_neighbors = 2, ptr_x = [0, 3], ptr_y = [0, 1]
    # L300-L302: [[0 0] [0 1]]
    ex = radius_ref(
        x=[[0.0, 0.0], [1.0, 0.0], [5.0, 5.0]],
        y=[[0.0, 0.0]],
        ptr_x=[0, 3],
        ptr_y=[0, 1],
        r=1.5,
        k=2,
        ignore_same_index=False,
    )
    print("statement example (L295-L302):")
    print(flatten_slots(ex))
    assert np.array_equal(flatten_slots(ex), np.array([[0, 0], [0, 1]], np.int64))
    print("OK")
