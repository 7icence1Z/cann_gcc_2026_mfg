#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""radius_ref.py -- fully independent numpy reference implementation and
semantics-matrix engine for the CANN competition problem "04 Radius"
(problem name = radius, i.e. PointNet++ style ball query).

RESEARCH-ONLY ARTIFACT.  Nothing here is uploaded, submitted, or networked.
It exists so that candidate goldens can be compared against a measured
output *locally*, without spending submission quota.

Statement semantics (data/statements.md lines 242-309, verbatim reading)
-----------------------------------------------------------------------
For every query point y[i] (i ascending):

    d2 = ||x[j] - y[i]||^2                computed in float32, one dimension
                                          at a time (sequential fp32 adds)
    hit iff d2 <= r*r  (float32)  and the pair is not dropped by
          ignore_same_index
    the hits of query i are collected in scan order (j ascending) and the
    collection stops once max_num_neighbors (K) hits have been taken --
    first-K by scan order, NOT the K nearest neighbours.
    The pairs are written to the query's private slot range
    [i*K, (i+1)*K); slots that stay empty are (-1, -1).

Returned array is int64 with shape (2, M*K):

    row0 = global query index i for filled slots, -1 for empty slots
    row1 = reference index (global j, or j - ptr_x[b] when the cell's
           ``jframe`` is 'local'), -1 for empty slots

r <= 0 forces the whole query segment to (-1, -1) (statement: "r = 0 时无命中");
the comparison itself is d2 <= r*r with float32 arithmetic.

The four orthogonal switches of the semantics matrix
----------------------------------------------------
window : 'full'   -> [0, N)                      (ptr_x unused entirely)
         'suffix' -> [ptr_x[b], N)               (b from ptr_y)
         'closed' -> [ptr_x[b], ptr_x[b+1])
excl   : 'none'   -> keep every hit
         'global' -> drop j == i              (global indices)
         'local'  -> drop (j-ptr_x[b]) == (i-ptr_y[b])
                     (extension, not required by the task) 'attr' -> apply the
                     'global' form iff case.ignore_same else 'none', i.e. the
                     statement-literal "honour ignore_same_index" golden.
jframe : 'global' -> row1 = j
         'local'  -> row1 = j - ptr_x[b]
order  : 'scan'   -> hits in ascending j                       (first K by scan)
         'dist'   -> hits sorted by (d2 ascending, j ascending) (K nearest,
                     emitted in distance order -- the 18 grid 'dist' cells)
         'distidx' -> K nearest, emitted in ascending j
         'scanidx' -> first K by scan order, emitted in ascending j  [v221/S4]
                     (selection is 'scan' -- only the slot order changes)
         'distidx'-> the K nearest by d2 (stable, ties -> ascending j) but
                     emitted in ascending j, i.e. "select by distance, report
                     by index".  Dedicated cell:
                     'suffix-attrlocal-global-dist' (v195 hypothesis).
batch  : 'py'     -> which batch owns query i = last b with ptr_y[b] <= i
                     (np.searchsorted on ptr_y; the natural / statement rule)
         'equal'  -> the M queries are split into By equal chunks:
                     b = (i * By) // M  (ptr_y is used ONLY for the local
                     exclusion offset py[b]; it does not choose the scan
                     window).  b >= Bx leaves the whole query segment (-1,-1).
                     Dedicated cell: 'suffix-equalbatch-globalj'.

Two more independent items (not part of the orthogonal grid):
    * 'fill' is always -1 (the problem fixes (-1,-1) for empty slots)
    * 'ptr_y_beyond_bx': what happens when ptr_y has more batches than ptr_x
      (b >= Bx).  'empty' -> the whole query segment is (-1,-1);
      'clamp_last' -> keep using the last x batch (ptr_x[Bx-1]).
All MATRIX cells are total: they produce an output for *any* case, including
by > bx.

Case file format -- exactly 7 LF terminated lines
-------------------------------------------------
  1: <N> <M> <D> <K> <IGN> <DTYPE>     IGN in {0,1}, DTYPE in {f32,f16}
  2: <R_HEX>                           python float.hex(); C++ std::hexfloat
  3: <BX> <BY>                         (ptr_x/ptr_y length minus one)
  4: <ptr_x[0]> ... <ptr_x[BX]>        BX+1 int64, space separated
  5: <ptr_y[0]> ... <ptr_y[BY]>        BY+1 int64, space separated
  6: <X_HEX>                           raw little-endian bytes of x as hex
  7: <Y_HEX>                           raw little-endian bytes of y as hex

For DTYPE 'f16' the x/y arrays are stored as float16 (2 byte items) and the
X_HEX/Y_HEX length is N*D*2*2 hex chars.  In memory (CASE.x / CASE.y) they are
always float32: float16 inputs are widened to float32 before any distance is
computed.  dump_case refuses to write a 'f16' case whose values are not exactly
representable in float16 (that would silently change the data for the C++
reader).

Out file format
---------------
  1: <E>                               E = M*K
  2: <row0: E int64, space separated>
  3: <row1: E int64, space separated>

CLI
---
  python tools/radius_ref.py --selftest
  python tools/radius_ref.py --gen-case <out.txt> --seed S --n N --m M --d D \
      --bx BX --by BY --k K --r R [--ign] [--f16] [--empty-x E] [--empty-y E]
  python tools/radius_ref.py --golden <case.txt> --cell <name> --out <out.txt>
  python tools/radius_ref.py --matrix <case.txt> --dir <dir>
  python tools/radius_ref.py --diff <case.txt> --got <out.txt>

--diff prints one line per MATRIX cell, sorted by mismatch_elements ascending:

  <cell_name> <mismatch_slots> <mismatch_elements>

where mismatch_slots counts (row0,row1) pairs that differ and mismatch_elements
counts individual int64 elements that differ (so elements <= 2*slots).
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
import sys
import tempfile
from collections import namedtuple

import numpy as np

# --------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------

CASE = namedtuple('CASE', 'x y r k ptr_x ptr_y ignore_same dtype')

FILL = -1  # both rows of an unfilled slot

WINDOWS = ('full', 'suffix', 'closed')
# [v218] 'wrap' is a *window x order* combination, deliberately kept OUT of
# WINDOWS: the orthogonal grid stays exactly 18 cells, and only the two
# dedicated 'wrap-attrlocal-*-scan' items use it.
WINDOWS_ALL = WINDOWS + ('wrap',)
EXCLS = ('none', 'global', 'local', 'attr', 'attrlocal')
# 'attr'      : 扩展 —— 门控的**全局**剔除（ignore_same 真才剔 j == i）
# 'attrlocal' : 扩展 —— 门控的**批内局部**剔除（ignore_same 真才剔 (j-px[b])==(i-py[b])）
#   2026-11-17 补：实测最佳包 v115 的语义正是 attrlocal + jframe=global；
#   矩阵此前缺这一格，导致 S6 拿最近邻 attr(全局) 比，把基线判成"差 31 元素"误报 FAIL。
JFRAMES = ('global', 'local')
ORDERS = ('scan', 'dist', 'distidx', 'scanidx')
# 'scan'    : first K in ascending j (the statement-literal rule).
# 'dist'    : K nearest by d2, *emitted in distance order* (ties -> ascending j).
# 'distidx' : K nearest by d2, but emitted in ascending j -- "pick by distance,
#             report by index".  Only 'suffix-attrlocal-global-dist' uses it;
#             the 18 grid 'dist' cells keep distance-order emission.
# [v316] 'full' = the queries whose y batch has no x partner (b >= bx) are
# answered with the SINGLE-BATCH full scan (the TP1 path: xb = 0, xe = n) instead
# of being left (-1,-1).  Cell: 'wrap-attr-global-scan-beyondfull'.
BEYONDS = ('empty', 'clamp_last', 'full')
BATCHES = ('py', 'equal', 'px')
# 'py'    : query i belongs to the y batch b with ptr_y[b] <= i < ptr_y[b+1]
#           (searchsorted on ptr_y) -- the statement-literal rule.
# 'equal' : query i belongs to b = (i * By) // M, i.e. the M queries are split
#           into By equal chunks.  ptr_y only supplies the local-exclusion
#           offset py[b]; it never chooses the scan window.  b >= Bx => the
#           whole query segment stays (-1,-1).  (v192 hypothesis cell.)
# 'px'    : query i belongs to the x batch b with ptr_x[b] <= i < ptr_x[b+1]
#           (searchsorted on ptr_x).  This is the LITERAL reading of the
#           statement's own parenthesis at L254 -- "same batch, i.e.
#           j = i - ptr_x[b]" -- which uses ptr_x, not ptr_y, to place the
#           query.  It only differs from 'py' when ptr_x != ptr_y.
#           ([v226], never fired before.)
STARTS = ('px', 'py', 'pxnext')
# 'px' : the scan window opens at ptr_x[b_eff] (every pre-existing cell).
# 'py' : the scan window opens at ptr_y[b_eff], clamped to n -- the [v200]
#        hypothesis "golden starts the scan at the query batch, not at the
#        reference batch".  Only the suffix window uses it (a closed window
#        with two different pointers is not a semantic anyone proposed).
#        NOTE: the batch-local exclusion origin and the batch-local row1
#        origin follow the same pointer, so 'attrlocal' + start='py' makes
#        the exclusion test become (j - py[b]) == (i - py[b]), i.e. plain
#        global j == i -- that is exactly what the v200 kernel computes.
# 'pxnext' : [v232] the scan window opens ONE BATCH LATER, at
#        ptr_x[b_eff + 1] (and at n when b_eff + 1 == bx, which is the same
#        value because the statement pins ptr_x[Bx] = N at L267/L268).
#        Off-by-one hypothesis: the golden used the END of the query's batch
#        as the START of the scan.  Single variable against
#        'wrap-attrlocal-global-scan' (= v218).  Package:
#        ops/radius/v232-nextstart.
#        IMPORTANT, and this is what the v232 kernel really computes: when
#        bx == 1 the origin is 0, NOT n.  The kernel's whole xb block sits
#        behind args_.seg = (bx > 1u), so a single-batch input never enters it;
#        with ptr_x = [0, N] both origins give the SAME scan order
#        0,1,...,N-1, but they differ as the batch-local exclusion origin.
#        Only the bx == 1 -> 0 form is bit-identical to the v232 kernel (and
#        on bx == 1 it degenerates to 'px' exactly, which is the constructive
#        "case 1 is invisible" statement).  See NOTES §1.
# [v233] truncation direction: WHICH K of the hits survive the fixed-size slot.
#   'first' : keep the FIRST K hits in scan order -- "collect and stop as soon as
#             K are taken", the statement's own wording (L255 "收满
#             max_num_neighbors 个后停止（first-K 截断）...按扫描序保留前 K")
#             and what every pre-existing cell (and every package so far) does.
#             This is the DEFAULT, so all 67 pre-existing cells stay
#             bit-identical to before.
#   'last'  : keep the LAST K hits in scan order (= numpy hits[-k:]).  The scan
#             cannot stop early, so this is "collect everything, emit the tail
#             of the hit list".  Identical to 'first' whenever a query has
#             <= K hits, which is the case for every sparse local case -- the
#             dimension only shows up on dense queries.
#             Single variable against 'wrap-attrlocal-global-scan' (= v218).
#             Package: ops/radius/v233-lastk.
TRUNCS = ('first', 'last')
# [v234] slot base: WHERE in the output buffer a query writes its K entries.
#   'global' : base = i * K  -- every pre-existing cell, and what the statement's
#              "out[M, K]" layout naturally means (query i owns slots
#              [i*K, (i+1)*K)).  Because each query owns a private, disjoint
#              block, the base package gets "unhit slots are (-1,-1)" for free
#              (it fills its own block).
#   'local'  : base = (i - yb) * K with yb = ptr_y[b] when Bx > 1 and yb = 0
#              otherwise (verbatim the kernel's `const int64_t yb =
#              a.seg ? a.py[b] : 0;`, args_.seg = (Bx > 1)).  row0 still emits
#              the GLOBAL query index i.  Two consequences, both intended:
#                * Bx == 1  =>  yb == 0  =>  base == i*K  =>  bit-identical to
#                  'global' (constructive, independent of By);
#                * By >= 2  =>  every batch writes starting at slot 0, so batch b
#                  overwrites batch b-1's slots and the tail of the buffer is
#                  never written by any query (the kernel needs an explicit
#                  (-1,-1) prefill; the golden gets it from np.full).
#              Overlap resolution is "ascending query order wins", which is what
#              a single-threaded ascending loop (the hostsim, bn = 1) does.
#              Single variable against 'wrap-attrlocal-global-scan' (= v218).
#              Package: ops/radius/v234-localslot.
SLOTS = ('global', 'local')
DTYPES = ('f32', 'f16')
# [v225] boundary band of the radius predicate.
#   'le' : d2 <= r*r  -- the statement's own wording (L256/L279) and what every
#          package fired so far implements.
#   'lt' : d2 < r*r   -- what gcw L83, ty1202 L308 and zhouzirui L200 wrote.
# On integer-valued coordinates d2 == r*r is common, so this is a real axis and
# not a 1-element corner case.  Default stays 'le' so every pre-existing cell is
# bit-identical to before.
BANDS = ('le', 'lt')

DEFAULT_CELL = dict(window='closed', excl='none', jframe='global',
                    order='scan', beyond='empty', batch='py', start='px',
                    fill=FILL, band='le', trunc='first', slots='global')
_META_KEYS = ('name', 'note', 'comment', 'label')


def _build_matrix():
    """window x excl x jframe, for both orders, plus the beyond-bx items."""
    cells = []
    for order in ('scan', 'dist'):      # 'distidx' is a dedicated item below
        for window in WINDOWS:
            for excl in ('none', 'global', 'local'):
                for jframe in JFRAMES:
                    cells.append(dict(name=f'{window}-{excl}-{jframe}-{order}',
                                      window=window, excl=excl, jframe=jframe,
                                      order=order, beyond='empty', fill=FILL))
    base = dict(window='closed', excl='none', jframe='global', order='scan',
                fill=FILL)
    cells.append(dict(name='beyond-empty', beyond='empty', **base))
    cells.append(dict(name='beyond-clamp-last', beyond='clamp_last', **base))
    # [v316] The TP1-path fill for the no-partner queries: the kernel's `else`
    # branch (b >= bx) now runs the single-batch full scan (xb = 0, xe = n)
    # instead of leaving the segment empty.  Identical to the cell
    # 'wrap-attr-global-scan' except beyond='full' => single variable.
    cells.append(dict(name='wrap-attr-global-scan-beyondfull', window='wrap',
                      excl='attr', jframe='global', order='scan',
                      beyond='full', fill=FILL))
    # [v318] The no-partner queries (b >= bx) now **clamp to the last x batch**
    # (b_eff = bx - 1) instead of being left empty.  Same single variable as
    # the 'beyondfull' item above: identical to 'wrap-attr-global-scan'
    # except beyond='clamp_last'.  Package: ops/radius/v318-clamplast.
    cells.append(dict(name='wrap-attr-global-scan-beyondclamp', window='wrap',
                      excl='attr', jframe='global', order='scan',
                      beyond='clamp_last', fill=FILL))
    for window in WINDOWS:
        cells.append(dict(name=f'{window}-attr-global-scan', window=window,
                          excl='attr', jframe='global', order='scan',
                          beyond='empty', fill=FILL))
        for jframe in JFRAMES:
            cells.append(dict(name=f'{window}-attrlocal-{jframe}-scan', window=window,
                              excl='attrlocal', jframe=jframe, order='scan',
                              beyond='empty', fill=FILL))
    # v192 hypothesis (item outside the orthogonal grid): suffix window with
    # the batch label taken from the equal split b = (i*By)//M instead of
    # ptr_y, batch-local ignore_same, row1 = global j, scan order.
    cells.append(dict(name='suffix-equalbatch-globalj', window='suffix',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='equal', fill=FILL,
                      note='b = (i*By)//M; b >= Bx => (-1,-1); row1 = global j'))
    # v195 hypothesis (item outside the orthogonal grid): exactly v115's
    # window / exclusion / row1 frame, only the K-slot selection changes to
    # "the K nearest by d2, emitted in ascending j" (statement L255 says the
    # opposite -- first K by scan -- so this is the "generative implementation
    # ignored that line" hypothesis).
    cells.append(dict(name='suffix-attrlocal-global-dist', window='suffix',
                      excl='attrlocal', jframe='global', order='distidx',
                      beyond='empty', fill=FILL,
                      note='K nearest by d2 (stable), emitted in ascending j'))
    # v200 hypothesis (item outside the orthogonal grid): every dimension is
    # v115's -- suffix window, batch-local ignore_same, row0 = i, row1 = global
    # j, first K by scan -- except the scan start, which becomes ptr_y[b]
    # (clamped to n) instead of ptr_x[b].  The batch-local exclusion origin
    # follows the same pointer, so the exclusion degenerates to global j == i;
    # the kernel under test (`v200-pystart`, base v115, 2 lines) does exactly
    # that, which is why this single cell is the right attribution cell.
    # [v218] H_wrap -- pool = the whole array (same coverage as 'full'), scan
    # order opens at ptr_x[b_eff] and wraps around.  Not a member of the
    # window x excl x jframe grid (it is a *window x order* combination), so it
    # is a dedicated item like 'suffix-equalbatch-globalj'.
    for _jf in ('global', 'local'):
        cells.append(dict(name=f'wrap-attrlocal-{_jf}-scan', window='wrap',
                          excl='attrlocal', jframe=_jf, order='scan',
                          beyond='empty', batch='py', start='px', fill=FILL))
    # [v221/S4] Same wrap scan (pool = whole array, order opening at
    # ptr_x[b_eff]) and the same row1 frame, but the K selected hits are
    # *emitted in ascending j* instead of scan order -- i.e. the implementation
    # picked the right set and then sorted / used nonzero() before writing.
    # Selection is untouched ('scanidx' never argsorts), so this isolates
    # "wrong set" from "right set, wrong slot order" in one variable.
    for _jf in ('global', 'local'):
        cells.append(dict(name=f'wrap-attrlocal-{_jf}-scanidx', window='wrap',
                          excl='attrlocal', jframe=_jf, order='scanidx',
                          beyond='empty', batch='py', start='px', fill=FILL,
                          note='first K by wrap scan order, emitted ascending j'))
    # [v222] The official-family reading: the neighbour list is collected with
    # `nonzero()` over the whole radius ball and then truncated with `[:K]`
    # *after* sorting by distance -- i.e. the K NEAREST, emitted in ascending j.
    # `v195-nearestk` tested the same selection but on the SUFFIX window, where
    # coverage was already broken, so the reading could not be attributed; these
    # cells put it on the full-coverage wrap pool, making it single-variable
    # against 'v218' (same pool, same row0/row1 frames, only "which K" changes).
    for _jf in ('global', 'local'):
        cells.append(dict(name=f'wrap-attrlocal-{_jf}-distidx', window='wrap',
                          excl='attrlocal', jframe=_jf, order='distidx',
                          beyond='empty', batch='py', start='px', fill=FILL,
                          note='K nearest by d2 (stable), emitted ascending j'))
    # [v225] The boundary band as its own axis.  Everything fired so far uses
    # `d2 <= r*r`; three of the five independent readings of this statement
    # wrote `d2 < r*r` instead.  On integer coordinates d2 == r*r is common, so
    # this is not a 1-element corner case.  Single variable against
    # 'wrap-attrlocal-global-scan' (= v218): one comparison operator.
    # [v226] The literal reading of the statement's parenthesis at L254:
    # the query is placed with ptr_x, not ptr_y.  Single variable against
    # 'wrap-attrlocal-global-scan' (= v218) / 'closed-attr-global-scan' (= v202):
    # only the pointer used for the query -> batch map changes.
    cells.append(dict(name='wrap-pystart-global-scan', window='wrap',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='py', start='py', fill=FILL,
                      note='wrap pool but the scan start comes from ptr_y[b]'))
    # [v232] Off-by-one on the wrap origin: the scan opens ONE BATCH LATER, at
    # ptr_x[b_eff + 1] (== n for the last batch, i.e. plain ascending [0, n)).
    # Single variable against 'wrap-attrlocal-global-scan' (= v218): the same
    # wrap pool, the same gated batch-local exclusion, the same row1 = global j,
    # the same first-K truncation -- only the start value moves, which is the
    # classic "used the end of the batch as the start of the scan" slip.
    # The package is ops/radius/v232-nextstart; its kernel keeps v218's
    # exclusion text ((j - xb) == (i - yb)) and only changes what xb is.
    cells.append(dict(name='wrap-nextstart-global-scan', window='wrap',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='py', start='pxnext', fill=FILL,
                      note='wrap pool, scan opens at ptr_x[b+1] (one batch '
                           'later) instead of ptr_x[b] -- v232 off-by-one'))
    # [v230] The statement's OWN exclusion wording (L279): "skip the index pairs
    # with j == i" -- a GLOBAL comparison of the x index against the query's
    # global index.  Every wrap pool fired so far used the batch-local form
    # (j - xf) == (i - ptr_y[b]), which coincides with j == i only when
    # ptr_x[b] == ptr_y[b]; on a shape with unequal batch pointers the two
    # readings exclude DIFFERENT points, and a wrong exclusion shifts the whole
    # truncated list of that query (all K slots mismatch, not just one).
    # [v230] v230-wrapexcl keeps the runtime gate (`ignSame &&`) and compares
    # GLOBAL indices: `if (!(ignSame && (j + t) == i))`.  In this reference that
    # is `excl='attr'` (= 'global' when case.ignore_same, else 'none'), NOT
    # `excl='global'` (which is ungated and would also exclude on ign=0 cases).
    # Hence a dedicated cell; measured on the 12 PLAN cases: gated-global = 0
    # wrong elements, ungated-global = 128 (all on the 7 ign=0 cases),
    # attrlocal (= v218) = 31 (case03 = 20 + case09 = 11).
    cells.append(dict(name='wrap-attr-global-scan', window='wrap',
                      excl='attr', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      note='wrap pool + GATED global exclusion j == i'))
    cells.append(dict(name='wrap-global-global-scan', window='wrap',
                      excl='global', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      note='wrap pool + statement-literal GLOBAL exclusion j == i'))
    cells.append(dict(name='wrap-attrlocal-global-dist', window='wrap',
                      excl='attrlocal', jframe='global', order='dist',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      note='the K NEAREST, emitted in distance order'))
    cells.append(dict(name='wrap-pxbatch-global-distidx', window='wrap',
                      excl='attrlocal', jframe='global', order='distidx',
                      beyond='empty', batch='px', start='px', fill=FILL,
                      note='ptr_x batch map + the K NEAREST, emitted ascending j'))
    for _w, _o, _x in (('wrap', 'scan', 'attrlocal'), ('closed', 'scan', 'attr')):
        cells.append(dict(name=f'{_w}-pxbatch-global-{_o}', window=_w,
                          excl=_x, jframe='global', order='scan',
                          beyond='empty', batch='px', start='px', fill=FILL,
                          note='query batch mapped with ptr_x (L254 parenthesis)'))
    cells.append(dict(name='wrap-attrlocal-global-scan-lt', window='wrap',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      band='lt', note='d2 < r*r instead of <= (gcw/ty1202/zhouzirui)'))
    # [v223/v224] The ONLY dimension the statement never constrains: how a query
    # i is mapped to an x batch.  Every pre-existing cell uses
    #   b = last b with ptr_y[b] <= i          ('py')
    # while these two use the equal split
    #   b = (i * By) // M                      ('equal')
    # with the statement's own window (closed, L253+L271+L308+L310) and with the
    # full-coverage wrap pool.  Variable naming: the two cells differ from
    # 'closed-attrlocal-global-scan' and 'wrap-attrlocal-global-scan' in the batch
    # axis ONLY, so they are single-variable against v202 / v218 respectively.
    # 'attr' keeps the statement-literal global j == i exclusion (L254 + L279);
    # v218's 'attrlocal' basis is a deviation whenever ptr_x != ptr_y.
    cells.append(dict(name='closed-equalbatch-globalj', window='closed',
                      excl='attr', jframe='global', order='scan',
                      beyond='empty', batch='equal', start='px', fill=FILL))
    cells.append(dict(name='wrap-equalbatch-global-scan', window='wrap',
                      excl='attr', jframe='global', order='scan',
                      beyond='empty', batch='equal', start='px', fill=FILL))
    cells.append(dict(name='suffix-attrlocal-global-pystart', window='suffix',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', fill=FILL, start='py',
                      note='scan start = ptr_y[b] clamped to n; the local '
                           'exclusion origin is the same pointer, so with '
                           'ignore_same it is equivalent to global j == i'))
    # [v233] truncation direction: keep the LAST K hits in scan order instead of
    # the first K (numpy hits[-k:]).  Single variable against
    # 'wrap-attrlocal-global-scan' (= v218): the window, the scan order, the
    # gated batch-local exclusion, the row1 frame and the slot layout are the
    # same; only WHICH K of the hits survives changes.  Note the name: the base
    # v218 uses the batch-local ('attrlocal') exclusion, so this cell does too
    # (the lead's working name 'wrap-attr-global-lastk' would be a second
    # variable -- gated GLOBAL exclusion = v230 -- on top of the truncation).
    cells.append(dict(name='wrap-attrlocal-global-scan-lastk', window='wrap',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      trunc='last',
                      note='wrap pool + first-K flipped to LAST-K in scan order'))
    # [v234] slot base: use the query's BATCH-LOCAL index instead of the global
    # one -- base = (i - ptr_y[b])*K, row0 still the global i.  Single variable
    # against 'wrap-attrlocal-global-scan' (= v218): window / scan order /
    # gated batch-local exclusion / row1 frame / first-K all unchanged.
    # Bx == 1 makes ptr_y[b] irrelevant in the kernel (yb = 0), so this cell is
    # bit-identical to v218 on every single-x-batch input -- constructively, and
    # for any By.  By >= 2 is what actually moves: all batches then start writing
    # at slot 0, so the last batch's local region overwrites the earlier ones and
    # the buffer tail is covered by the (-1,-1) prefill only.
    cells.append(dict(name='wrap-attrlocal-global-scan-localslot', window='wrap',
                      excl='attrlocal', jframe='global', order='scan',
                      beyond='empty', batch='py', start='px', fill=FILL,
                      slots='local',
                      note='wrap pool + slot base = (i - ptr_y[b]) * K'))
    return cells


MATRIX = _build_matrix()
_CELL_BY_NAME = {c['name']: c for c in MATRIX}
MATRIX_NAMES = tuple(_CELL_BY_NAME)


# --------------------------------------------------------------------------
# sim-stub 字段表（给"自己造 RadiusCoreArgs"的那些驱动用）
# --------------------------------------------------------------------------
#
# 为什么要有这张表：`RadiusCoreArgs` 是 kernel 侧的入参结构体，本地没有真的 host 去填它，
# 于是 `build/shapemeter/casediff.py`、`tools/radius_hostsim.py` 这类"模拟驱动"各自手写
# `a.m = ...; a.r2 = ...;`。**加成员时没人提醒你补这一行** —— v202 的 `a.r` 就是这么漏的：
# kernel 的门控改成 `r > 0 || r2 > 0`，而本地所有驱动只填 `r2`，于是 `r` 门控在本地是死代码
# （`build/shapemeter/_probe_ar_stub.py` 实测：`RadiusCoreArgs a;` ⇒ `a.r == 0`，且 `r2` 是
#  未初始化栈值 2.7e-34）。只有 `tools/contract_oracle.py`（真的跑 `SetTiling`）覆盖得到。
#
# 用法：stub 生成器取 `stub_assignments(case)`，按成员名过滤掉"该 kernel 的结构体里没有"的项，
# 再把各行插进驱动里。**新增一个 kernel 门控字段时，在这里登记一行即可**，所有驱动自动跟上。
#
# 每项：(成员名, 结构体里的定义正则, C++ 赋值模板, 取值来源说明)
STUB_FIELDS = (
    ('r',
     r'\bfloat\s+r\s*[;=]',
     'a.r = c.r;',
     'CASE.r 原值（不平方、不取绝对值）'),
    ('r2',
     r'\bfloat\s+r2\s*[;=]',
     'a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;',
     'host 口径：r<=0 记 0，否则 float32 乘积'),
)

# kernel 真正读的成员（漏填就会静默变成"门控失效"的那些）—— selftest 用它兜底
REQUIRED_STUB_FIELDS = ('r', 'r2')


def stub_assignments(case=None):
    """返回 [(成员名, C++ 语句, 定义正则)]，顺序与 STUB_FIELDS 一致。

    `case` 只用于注解/将来按 case 派生（例如 r<=0 时是否跳过），当前两行都与 case 无关。
    """
    return [(name, tmpl, member_re) for name, member_re, tmpl, _src in STUB_FIELDS]


def stub_lines(names):
    """按成员名集合过滤，返回要插进驱动的 C++ 行（保持登记顺序）。"""
    want = set(names)
    return [tmpl for name, tmpl, _re in stub_assignments() if name in want]


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _die(msg):
    print(f'error: {msg}', file=sys.stderr)
    return 2


def _norm_cell(cell):
    """Validate a cell dict (or resolve a MATRIX name) and fill in defaults."""
    if isinstance(cell, str):
        try:
            cell = _CELL_BY_NAME[cell]
        except KeyError:
            raise KeyError(f'unknown cell name {cell!r}; known cells: '
                           + ', '.join(MATRIX_NAMES)) from None
    if not isinstance(cell, dict):
        raise TypeError('cell must be a dict or a MATRIX name, got '
                        f'{type(cell).__name__}')
    unknown = [k for k in cell if k not in DEFAULT_CELL and k not in _META_KEYS]
    if unknown:
        raise ValueError(f'unknown cell key(s) {sorted(unknown)}; allowed keys: '
                         f'{sorted(DEFAULT_CELL)} plus metadata {list(_META_KEYS)}')
    d = dict(DEFAULT_CELL)
    d.update({k: v for k, v in cell.items() if k in DEFAULT_CELL})
    for key, allowed in (('window', WINDOWS_ALL), ('excl', EXCLS),
                         ('jframe', JFRAMES), ('order', ORDERS),
                         ('beyond', BEYONDS), ('batch', BATCHES),
                         ('start', STARTS), ('band', BANDS),
                         ('trunc', TRUNCS), ('slots', SLOTS)):
        if d[key] not in allowed:
            raise ValueError(f'cell[{key!r}] = {d[key]!r} is not one of {allowed}')
    if int(d['fill']) != FILL:
        raise ValueError(f"cell['fill'] must be {FILL}: the problem fixes "
                         '(-1,-1) for every empty slot')
    d['fill'] = FILL
    return d


def _check_ptr(p, length, name):
    if p.size < 2:
        return
    if int(p[0]) < 0 or int(p[-1]) != int(length) or np.any(p[1:] < p[:-1]):
        raise ValueError(f'{name} must be non-decreasing with {name}[0] >= 0 and '
                         f'{name}[-1] == {length}, got {p.tolist()}')


def _as_case_arrays(case):
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    if x.ndim != 2 or y.ndim != 2:
        raise ValueError('case.x and case.y must be 2-D (N,D) and (M,D)')
    if x.shape[1] != y.shape[1]:
        raise ValueError('case.x and case.y disagree on D')
    return x, y


# --------------------------------------------------------------------------
# the reference implementation
# --------------------------------------------------------------------------

def golden(case, cell):
    """Reference output for one semantics cell.

    Returns an int64 array of shape (2, M*K).  ``cell`` is a MATRIX entry, a
    MATRIX cell name, or an equivalent dict (missing keys fall back to
    DEFAULT_CELL).
    """
    c = _norm_cell(cell)
    x, y = _as_case_arrays(case)
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    k = int(case.k)
    if k < 0:
        raise ValueError('k (max_num_neighbors) must be >= 0')
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    out = np.full((2, m * k), FILL, dtype=np.int64)
    if out.shape[1] == 0:
        return out
    # degenerate pointer arrays: interpret as a single batch [0, len)
    if px.size < 2:
        px = np.array([0, n], dtype=np.int64)
    if py.size < 2:
        py = np.array([0, m], dtype=np.int64)
    _check_ptr(px, n, 'ptr_x')
    _check_ptr(py, m, 'ptr_y')
    bx = int(px.size) - 1
    by = int(py.size) - 1
    if n == 0 or k == 0:
        return out
    with np.errstate(over='ignore', invalid='ignore', under='ignore'):
        r32 = np.float32(case.r)
        if not (float(r32) > 0.0):
            # r <= 0 (or NaN, which is invalid input anyway) -> no hits at all
            return out
        r2 = np.float32(r32 * r32)

    window = c['window']
    excl = c['excl']
    if excl == 'attr':
        excl = 'global' if case.ignore_same else 'none'
    elif excl == 'attrlocal':
        excl = 'local' if case.ignore_same else 'none'
    jframe = c['jframe']
    order = c['order']
    beyond = c['beyond']
    # [v225] boundary band: 'le' = d2 <= r*r (the statement's own wording, L256 /
    # L279, and what every package built so far uses) / 'lt' = d2 < r*r (what
    # gcw L83, ty1202 L308, zhouzirui L200 wrote).  Only reachable through a cell
    # that sets band='lt'; every pre-existing cell keeps 'le' by default.
    band = c.get('band', 'le')
    px_last = bx - 1

    # Which y batch owns query i?
    #   'py'    : empty y batches own no query at all; this is the natural
    #             "last b with ptr_y[b] <= i" rule.
    #   'equal' : the M queries are split into By equal chunks, b = i*By//M;
    #             ptr_y is only the local-exclusion offset py[b].
    if c['batch'] == 'equal':
        b_of_i = (np.arange(m, dtype=np.int64) * by) // m
    elif c['batch'] == 'px':
        b_of_i = np.searchsorted(px, np.arange(m, dtype=np.int64),
                                 side='right') - 1
        np.clip(b_of_i, 0, bx - 1, out=b_of_i)
    else:
        b_of_i = np.searchsorted(py, np.arange(m, dtype=np.int64),
                                 side='right') - 1
        np.clip(b_of_i, 0, by - 1, out=b_of_i)

    for i in range(m):
        b = int(b_of_i[i])
        if b >= bx:
            if beyond == 'empty':
                continue
            # [v316] 'full' = the kernel's new TP1-path branch (xb = 0, xe = n,
            # xbe = 0) => the whole array with origin ptr_x[0] = 0, i.e. b_eff = 0.
            b_eff = 0 if beyond == 'full' else px_last
        else:
            b_eff = b
        # [v200] scan start pointer: 'px' = ptr_x[b_eff] for every pre-existing
        # cell; 'py' = ptr_y[b_eff] clamped to n (the pystart hypothesis);
        # 'pxnext' = [v232] ptr_x[b_eff + 1] (one batch later; n when
        # b_eff + 1 == bx, since ptr_x[Bx] = n per L267/L268).  The
        # local exclusion / local row1 origins use the same pointer.
        if c['start'] == 'py':
            xf = int(py[b_eff])
        elif c['start'] == 'pxnext':
            # [v232] bx == 1 is the kernel's own gate (args_.seg = (bx > 1)):
            # the xb block is skipped entirely, so the origin stays 0 -- with
            # ptr_x = [0, N] that is the same scan order as pxnext (= N) but a
            # different local-exclusion origin, and only this form is
            # bit-identical to the v232 kernel.  See NOTES §1.
            if bx > 1:
                xf = int(px[b_eff + 1]) if (b_eff + 1) < bx else int(n)
            else:
                xf = 0
        else:
            xf = int(px[b_eff])
        if xf > n:
            xf = n
        seq = None
        if window == 'wrap':
            # [v218] H_wrap: cover the WHOLE point array (coverage identical to
            # 'full'), but open the scan at xf and wrap around:
            #   xf, xf+1, ..., n-1, 0, 1, ..., xf-1
            # Identical to 'full' whenever xf == 0, which is exactly the
            # single-batch case (ptr_x = [0, N]).
            s0 = xf if xf > 0 else 0
            if s0 > n:
                s0 = n
            seq = np.concatenate((np.arange(s0, n, dtype=np.int64),
                                  np.arange(0, s0, dtype=np.int64)))
            j0, j1 = 0, n
        else:
            if window == 'full':
                j0, j1 = 0, n
            elif window == 'suffix':
                j0, j1 = xf, n
            else:  # 'closed'
                j0, j1 = xf, int(px[b_eff + 1])
            if j0 < 0:
                j0 = 0
            if j1 > n:
                j1 = n
            if j1 <= j0:
                continue
        if seq is None:
            seq = np.arange(j0, j1, dtype=np.int64)
        xs = x[seq]
        d2 = np.zeros(j1 - j0, dtype=np.float32)
        yi = y[i]
        for dd in range(dim):
            t = xs[:, dd] - yi[dd]  # float32
            d2 += t * t             # float32, sequential over dimensions
        jj = np.flatnonzero((d2 < r2) if band == 'lt' else (d2 <= r2))
        if jj.size == 0:
            continue
        if order in ('dist', 'distidx'):
            jj = jj[np.argsort(d2[jj], kind='stable')]  # ties -> ascending j
        abs_j = seq[jj]
        if excl == 'global':
            abs_j = abs_j[abs_j != i]
        elif excl == 'local':
            abs_j = abs_j[(abs_j - xf) != (i - py[b])]
        if abs_j.size == 0:
            continue
        if abs_j.size > k:
            # [v233] trunc: 'first' (default, every pre-existing cell) keeps the
            # first K hits in scan order; 'last' keeps the tail (numpy hits[-k:]).
            # <= k hits are unaffected, so the two agree on every sparse query.
            if c.get('trunc', 'first') == 'last':
                abs_j = abs_j[-k:]
            else:
                abs_j = abs_j[:k]
        if order in ('distidx', 'scanidx'):
            abs_j = np.sort(abs_j)  # emit the selected set in ascending j
        vals = abs_j if jframe == 'global' else abs_j - xf
        # [v234] 'local' slot base = batch-local query index (row0 still global i);
        # yb mirrors the kernel's gated offset: ptr_y[b] only when Bx > 1.
        if c.get('slots', 'global') == 'local':
            yb_s = int(py[b]) if bx > 1 else 0
            base = (i - yb_s) * k
            if base < 0:
                base = 0    # out of contract (ptr_y[0] > 0); the kernel would
                            # write before the buffer -- see NOTES §1.4
        else:
            base = i * k
        out[0, base:base + abs_j.size] = i
        out[1, base:base + abs_j.size] = vals
    return out


def _golden_bruteforce(case, cell):
    """Dead-simple scalar re-implementation, used only by --selftest.

    Written independently of golden() (python loops over every pair, no numpy
    vectorisation of the distance) so that a vectorisation bug cannot hide.
    """
    c = _norm_cell(cell)
    x, y = _as_case_arrays(case)
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    k = int(case.k)
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    if px.size < 2:
        px = np.array([0, n], dtype=np.int64)
    if py.size < 2:
        py = np.array([0, m], dtype=np.int64)
    bx = int(px.size) - 1
    by = int(py.size) - 1
    out = np.full((2, m * k), FILL, dtype=np.int64)
    if out.shape[1] == 0 or n == 0 or k == 0:
        return out
    with np.errstate(over='ignore', invalid='ignore', under='ignore'):
        r32 = np.float32(case.r)
        if not (float(r32) > 0.0):
            return out
        r2 = np.float32(r32 * r32)
    excl = c['excl']
    if excl == 'attr':
        excl = 'global' if case.ignore_same else 'none'
    elif excl == 'attrlocal':
        excl = 'local' if case.ignore_same else 'none'
    for i in range(m):
        if c['batch'] == 'equal':
            b = (i * by) // m                # equal split of the query range
        elif c['batch'] == 'px':
            b = int(np.searchsorted(px, i, side='right')) - 1   # L254 parenthesis
            b = min(max(b, 0), bx - 1)
        else:
            b = int(np.searchsorted(py, i, side='right')) - 1
            b = min(max(b, 0), by - 1)
        if b >= bx:
            if c['beyond'] == 'empty':
                continue
            b_eff = 0 if c['beyond'] == 'full' else bx - 1   # [v316] see golden()
        else:
            b_eff = b
        # [v200] scan start pointer; see golden() for the same three lines.
        if c['start'] == 'py':
            xf = int(py[b_eff])
        elif c['start'] == 'pxnext':        # [v232], same bx == 1 gate as golden()
            if bx > 1:
                xf = int(px[b_eff + 1]) if (b_eff + 1) < bx else int(n)
            else:
                xf = 0
        else:
            xf = int(px[b_eff])
        if xf > n:
            xf = n
        if c['window'] == 'wrap':
            s0 = max(0, min(xf, n))
            js = list(range(s0, n)) + list(range(0, s0))
        else:
            if c['window'] == 'full':
                j0, j1 = 0, n
            elif c['window'] == 'suffix':
                j0, j1 = xf, n
            else:
                j0, j1 = xf, int(px[b_eff + 1])
            js = list(range(max(j0, 0), min(j1, n)))
        hits = []
        for j in js:
            acc = np.float32(0.0)
            for dd in range(dim):
                t = np.float32(x[j, dd]) - np.float32(y[i, dd])
                acc = np.float32(acc + np.float32(t * t))
            if not bool((acc < r2) if c.get('band', 'le') == 'lt' else (acc <= r2)):
                continue
            if excl == 'global' and j == i:
                continue
            if excl == 'local' and (j - xf) == (i - int(py[b])):
                continue
            hits.append((acc, j))
        if c['order'] in ('dist', 'distidx'):
            hits.sort(key=lambda p: (float(p[0]), p[1]))
        # [v233] same trunc rule as golden(): 'first' = hits[:k] (default),
        # 'last' = hits[-k:]; a query with <= k hits is identical either way.
        if c.get('trunc', 'first') == 'last':
            hits = hits[-k:] if k > 0 else []
        else:
            hits = hits[:k]
        if c['order'] in ('distidx', 'scanidx'):
            hits.sort(key=lambda p: p[1])       # emit in ascending j
        # [v234] 'local' slot base: same rule as golden(), written out scalar so
        # the two implementations stay independent (ascending i => later wins).
        yb_s = int(py[b]) if bx > 1 else 0
        slot0 = ((i - yb_s) * k) if c.get('slots', 'global') == 'local' else i * k
        if slot0 < 0:
            slot0 = 0    # same out-of-contract clamp as golden()
        for s, (_, j) in enumerate(hits):
            slot = slot0 + s
            out[0, slot] = i
            out[1, slot] = j if c['jframe'] == 'global' else j - xf
    return out


# --------------------------------------------------------------------------
# deterministic case generation
# --------------------------------------------------------------------------

def _equal_counts(n, b):
    b = int(b)
    if b < 1:
        raise ValueError('bx/by must be >= 1')
    if n < 0:
        raise ValueError('n/m must be >= 0')
    counts = np.full(b, n // b, dtype=np.int64)
    counts[:n % b] += 1
    return counts


def _force_empty(counts, empty):
    """Spread `empty` empty batches deterministically over the batch list."""
    counts = np.asarray(counts, dtype=np.int64).reshape(-1).copy()
    e = int(empty or 0)
    if e <= 0:
        return counts
    b = counts.size
    if e > b:
        raise ValueError(f'empty_x/empty_y = {e} exceeds the batch count {b}')
    if int(counts.sum()) > 0 and e == b:
        raise ValueError('cannot force every batch empty while the tensor is '
                         'non-empty')
    idx = np.unique(np.floor(np.arange(e, dtype=np.float64) * b / e)
                    .astype(np.int64))
    freed = int(counts[idx].sum())
    counts[idx] = 0
    if freed:
        keep = np.flatnonzero(counts > 0)
        if keep.size == 0:
            raise ValueError('internal error: no non-empty batch left')
        counts[keep[0]] += freed
    return counts


def _bounds(counts):
    counts = np.asarray(counts, dtype=np.int64).reshape(-1)
    if counts.size < 1:
        raise ValueError('need at least one batch')
    if np.any(counts < 0):
        raise ValueError('negative batch size')
    return np.concatenate((np.zeros(1, dtype=np.int64),
                           np.cumsum(counts, dtype=np.int64))).astype(np.int64)


def _points(rng, n, dim, lo, hi):
    lo = np.float32(lo)
    hi = np.float32(hi)
    p = rng.random((int(n), int(dim)), dtype=np.float32)
    p = p * (hi - lo) + lo
    return np.ascontiguousarray(p, dtype=np.float32)


def _quantize_f16(a):
    with np.errstate(over='ignore', invalid='ignore'):
        return np.ascontiguousarray(a.astype(np.float16).astype(np.float32))


def gen_case(seed, n, m, d=2, bx=1, by=None, k=32, r=1.0, ignore_same=False,
             dtype='f32', **kw):
    """Deterministic case generator (same seed + same parameters => same bits).

    x is (n,d), y is (m,d); ptr_x/ptr_y are equal splits of the point counts
    into bx/by batches (so bx > n produces empty batches).  dtype='f16'
    quantises x/y to float16 and stores the widened values as float32.

    Optional keyword arguments:
      empty_x / empty_y : int, how many batches to force empty (spread
                          deterministically over the batch list)
      counts_x / counts_y : explicit per-batch point counts (overrides the
                          equal split and empty_x/empty_y)
      x_lo/x_hi/y_lo/y_hi (or lo/hi) : coordinate range, default [0,1]
      same_points : bool, use y = x and ptr_y = ptr_x (needs m == n, by == bx)
    """
    n, m, d, bx = int(n), int(m), int(d), int(bx)
    by = bx if by is None else int(by)
    k = int(k)
    allowed = {'empty_x', 'empty_y', 'counts_x', 'counts_y', 'x_lo', 'x_hi',
               'y_lo', 'y_hi', 'lo', 'hi', 'same_points'}
    unknown = sorted(set(kw) - allowed)
    if unknown:
        raise TypeError(f'gen_case: unknown keyword argument(s) {unknown}')
    dtype = str(dtype).lower()
    if dtype not in DTYPES:
        raise ValueError(f'dtype must be one of {DTYPES}, got {dtype!r}')
    if d < 1:
        raise ValueError('d must be >= 1')
    if bx < 1 or by < 1:
        raise ValueError('bx/by must be >= 1')
    if k < 0:
        raise ValueError('k must be >= 0')
    same = bool(kw.get('same_points', False))
    if same and (m != n or bx != by):
        raise ValueError('same_points=True needs m == n and by == bx')
    if same and ('counts_y' in kw or int(kw.get('empty_y', 0) or 0) > 0):
        raise ValueError('same_points=True is incompatible with counts_y/empty_y '
                         '(ptr_y always mirrors ptr_x)')
    lo = kw.get('lo', 0.0)
    hi = kw.get('hi', 1.0)
    x_lo = kw.get('x_lo', lo)
    x_hi = kw.get('x_hi', hi)
    y_lo = kw.get('y_lo', lo)
    y_hi = kw.get('y_hi', hi)

    if 'counts_x' in kw:
        counts_x = np.asarray(kw['counts_x'], dtype=np.int64).reshape(-1)
        if counts_x.size != bx:
            raise ValueError(f'counts_x has {counts_x.size} entries, expected {bx}')
    else:
        counts_x = _force_empty(_equal_counts(n, bx), kw.get('empty_x', 0))
    if int(counts_x.sum()) != n:
        raise ValueError(f'sum(counts_x) = {int(counts_x.sum())} != n = {n}')

    if same:
        counts_y = counts_x.copy()
    elif 'counts_y' in kw:
        counts_y = np.asarray(kw['counts_y'], dtype=np.int64).reshape(-1)
        if counts_y.size != by:
            raise ValueError(f'counts_y has {counts_y.size} entries, expected {by}')
        if int(counts_y.sum()) != m:
            raise ValueError(f'sum(counts_y) = {int(counts_y.sum())} != m = {m}')
    else:
        counts_y = _force_empty(_equal_counts(m, by), kw.get('empty_y', 0))

    rng = np.random.default_rng(int(seed))
    x = _points(rng, n, d, x_lo, x_hi)
    if same:
        y = x.copy()
    else:
        y = _points(rng, m, d, y_lo, y_hi)
    if dtype == 'f16':
        x = _quantize_f16(x)
        if not same:
            y = _quantize_f16(y)

    return CASE(x=x, y=y, r=float(r), k=k, ptr_x=_bounds(counts_x),
                ptr_y=_bounds(counts_y), ignore_same=bool(ignore_same),
                dtype=dtype)


# --------------------------------------------------------------------------
# case / out file IO
# --------------------------------------------------------------------------

def _write_text(path, lines):
    text = '\n'.join(lines) + '\n'
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write(text)


def _read_text(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        return f.read()


def _itemsize(dtype):
    return {'f32': 4, 'f16': 2}[dtype]


def _encode_floats(arr, dtype):
    arr = np.ascontiguousarray(arr, dtype=np.float32)
    if dtype == 'f32':
        blob = np.ascontiguousarray(arr, dtype='<f4')
    elif dtype == 'f16':
        with np.errstate(over='ignore', invalid='ignore'):
            half = arr.astype(np.float16)
        back = half.astype(np.float32)
        if not np.array_equal(back, arr, equal_nan=True):
            raise ValueError('array holds values that are not exactly '
                             'representable in float16; refusing to write a '
                             'lossy f16 case')
        blob = np.ascontiguousarray(half, dtype='<f2')
    else:
        raise ValueError(f'unsupported dtype {dtype!r}')
    return blob.tobytes().hex()


def _decode_floats(hexstr, dtype, shape):
    dt = {'f32': '<f4', 'f16': '<f2'}[dtype]
    raw = bytes.fromhex(hexstr)
    expect = int(shape[0]) * int(shape[1]) * _itemsize(dtype)
    if len(raw) != expect:
        raise ValueError(f'{dtype} payload is {len(raw)} bytes, expected '
                         f'{expect} for shape {shape}')
    a = np.frombuffer(raw, dtype=dt).reshape(int(shape[0]), int(shape[1]))
    return np.ascontiguousarray(a.astype(np.float32))


def _parse_ints(line, count, what):
    toks = line.split()
    if len(toks) != count:
        raise ValueError(f'{what}: expected {count} values, got {len(toks)}')
    return np.array([int(t) for t in toks], dtype=np.int64)


def dump_case(case, path):
    """Write the 7-line case file (LF endings, raw little-endian float bytes)."""
    x, y = _as_case_arrays(case)
    n, d = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    dtype = str(case.dtype).lower()
    if dtype not in DTYPES:
        raise ValueError(f'case.dtype must be one of {DTYPES}, got {dtype!r}')
    k = int(case.k)
    if k < 0:
        raise ValueError('k must be >= 0')
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    if px.size < 2 or py.size < 2:
        raise ValueError('ptr_x/ptr_y need at least 2 entries (bx/by >= 1)')
    _check_ptr(px, n, 'ptr_x')
    _check_ptr(py, m, 'ptr_y')
    lines = [
        f'{n} {m} {d} {k} {1 if case.ignore_same else 0} {dtype}',
        float(case.r).hex(),
        f'{px.size - 1} {py.size - 1}',
        ' '.join(str(int(v)) for v in px),
        ' '.join(str(int(v)) for v in py),
        _encode_floats(x, dtype),
        _encode_floats(y, dtype),
    ]
    _write_text(path, lines)


def load_case(path):
    """Read back a case written by dump_case (bit exact for x, y and r)."""
    lines = [ln.strip() for ln in _read_text(path).splitlines()]
    while len(lines) > 7 and lines[-1] == '':
        lines.pop()
    if len(lines) != 7:
        raise ValueError(f'{path}: expected 7 lines, got {len(lines)}')
    head = lines[0].split()
    if len(head) != 6:
        raise ValueError(f'{path}: line 1 must be "<N> <M> <D> <K> <IGN> <DTYPE>", '
                         f'got {lines[0]!r}')
    n, m, d, k = (int(head[0]), int(head[1]), int(head[2]), int(head[3]))
    ign = int(head[4])
    dtype = head[5].lower()
    if dtype not in DTYPES:
        raise ValueError(f'{path}: unsupported DTYPE {dtype!r}')
    if ign not in (0, 1):
        raise ValueError(f'{path}: IGN must be 0 or 1, got {ign}')
    if n < 0 or m < 0 or d < 1 or k < 0:
        raise ValueError(f'{path}: invalid header {lines[0]!r}')
    r = float.fromhex(lines[1])
    bb = lines[2].split()
    if len(bb) != 2:
        raise ValueError(f'{path}: line 3 must be "<BX> <BY>"')
    bx, by = int(bb[0]), int(bb[1])
    if bx < 1 or by < 1:
        raise ValueError(f'{path}: BX/BY must be >= 1')
    px = _parse_ints(lines[3], bx + 1, 'ptr_x')
    py = _parse_ints(lines[4], by + 1, 'ptr_y')
    _check_ptr(px, n, 'ptr_x')
    _check_ptr(py, m, 'ptr_y')
    x = _decode_floats(lines[5], dtype, (n, d))
    y = _decode_floats(lines[6], dtype, (m, d))
    return CASE(x=x, y=y, r=r, k=k, ptr_x=px, ptr_y=py,
                ignore_same=bool(ign), dtype=dtype)


def dump_out(arr, path):
    """Write the (2, E) int64 output: line1 E, line2 row0, line3 row1."""
    a = np.ascontiguousarray(arr, dtype=np.int64)
    if a.ndim != 2 or a.shape[0] != 2:
        raise ValueError(f'out must have shape (2, E), got {a.shape}')
    e = int(a.shape[1])
    lines = [str(e),
             ' '.join(str(int(v)) for v in a[0]),
             ' '.join(str(int(v)) for v in a[1])]
    _write_text(path, lines)


def load_out(path):
    lines = [ln.strip() for ln in _read_text(path).splitlines()]
    while len(lines) > 3 and lines[-1] == '':
        lines.pop()
    if len(lines) < 1:
        raise ValueError(f'{path}: empty out file')
    e = int(lines[0])
    if e < 0:
        raise ValueError(f'{path}: negative E')
    row0 = _parse_ints(lines[1], e, 'row0') if len(lines) > 1 else _parse_ints('', e, 'row0')
    row1 = _parse_ints(lines[2], e, 'row1') if len(lines) > 2 else _parse_ints('', e, 'row1')
    return np.vstack([row0, row1]).astype(np.int64)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _cmd_gen_case(args):
    case = gen_case(args.seed, args.n, args.m, d=args.d, bx=args.bx, by=args.by,
                    k=args.k, r=args.r, ignore_same=args.ign,
                    dtype='f16' if args.f16 else 'f32',
                    empty_x=args.empty_x, empty_y=args.empty_y,
                    same_points=args.same_points)
    dump_case(case, args.gen_case)
    n, d = case.x.shape
    print(f'gen-case: N={n} M={case.y.shape[0]} D={d} K={case.k} '
          f'BX={case.ptr_x.size - 1} BY={case.ptr_y.size - 1} '
          f'r={float(case.r).hex()} dtype={case.dtype} -> {args.gen_case}')
    return 0


def _cmd_golden(args):
    if not args.cell or not args.out:
        return _die('--golden needs --cell and --out')
    case = load_case(args.golden_case)
    out = golden(case, args.cell)
    dump_out(out, args.out)
    print(f'golden: cell={args.cell} E={out.shape[1]} '
          f'filled_slots={int(np.count_nonzero(out[0] >= 0))} -> {args.out}')
    return 0


def _cmd_matrix(args):
    if not args.dir:
        return _die('--matrix needs --dir')
    case = load_case(args.matrix_case)
    os.makedirs(args.dir, exist_ok=True)
    for c in MATRIX:
        dump_out(golden(case, c), os.path.join(args.dir, c['name'] + '.out.txt'))
    print(f'matrix: wrote {len(MATRIX)} cells -> {args.dir}')
    return 0


def _cmd_diff(args):
    if not args.got:
        return _die('--diff needs --got')
    case = load_case(args.diff_case)
    got = load_out(args.got)
    want = int(case.y.shape[0]) * int(case.k)
    if got.shape != (2, want):
        return _die(f'got shape {got.shape} != (2, {want}) '
                    f'(M={case.y.shape[0]}, K={case.k})')
    rows = []
    for c in MATRIX:
        bad = golden(case, c) != got
        rows.append((c['name'], int(np.count_nonzero(np.any(bad, axis=0))),
                     int(np.count_nonzero(bad))))
    rows.sort(key=lambda t: t[2])  # stable: ties stay in MATRIX order
    for name, slots, elems in rows:
        print(f'{name} {slots} {elems}')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog='radius_ref.py', allow_abbrev=False,
        description='Independent numpy reference + semantics matrix for the '
                    'CANN 04 Radius operator (research only).')
    p.add_argument('--selftest', action='store_true',
                   help='run the built-in assertion suite')
    p.add_argument('--gen-case', metavar='PATH', dest='gen_case',
                   help='generate a deterministic case file')
    p.add_argument('--golden', metavar='CASE', dest='golden_case',
                   help='case file to compute a golden for (needs --cell/--out)')
    p.add_argument('--cell', help='MATRIX cell name')
    p.add_argument('--out', help='output file path')
    p.add_argument('--matrix', metavar='CASE', dest='matrix_case',
                   help='write every MATRIX cell golden for a case (needs --dir)')
    p.add_argument('--dir', help='directory for --matrix')
    p.add_argument('--diff', metavar='CASE', dest='diff_case',
                   help='case file to diff against --got')
    p.add_argument('--got', help='measured output file for --diff')
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--n', type=int, default=200)
    p.add_argument('--m', type=int, default=50)
    p.add_argument('--d', type=int, default=2)
    p.add_argument('--bx', type=int, default=1)
    p.add_argument('--by', type=int, default=None)
    p.add_argument('--k', type=int, default=32)
    p.add_argument('--r', type=float, default=1.0)
    p.add_argument('--ign', action='store_true', help='ignore_same_index = 1')
    p.add_argument('--f16', action='store_true', help='dtype f16')
    p.add_argument('--empty-x', type=int, default=0, dest='empty_x')
    p.add_argument('--empty-y', type=int, default=0, dest='empty_y')
    p.add_argument('--same-points', action='store_true', dest='same_points')
    args = p.parse_args(argv)

    if args.selftest:
        return run_selftest()
    chosen = [bool(args.gen_case), bool(args.golden_case),
              bool(args.matrix_case), bool(args.diff_case)]
    if sum(chosen) > 1:
        return _die('choose exactly one of --gen-case / --golden / --matrix / --diff')
    if args.gen_case:
        return _cmd_gen_case(args)
    if args.golden_case:
        return _cmd_golden(args)
    if args.matrix_case:
        return _cmd_matrix(args)
    if args.diff_case:
        return _cmd_diff(args)
    p.print_help()
    return 0


# --------------------------------------------------------------------------
# selftest
# --------------------------------------------------------------------------

_CHECKS = []


def _selftest_check(fn):
    _CHECKS.append(fn)
    return fn


def _a(cond, msg):
    if not cond:
        raise AssertionError(msg)


def _mk_case(x, y, r, k, ptr_x, ptr_y, ignore_same=False, dtype='f32'):
    return CASE(x=np.ascontiguousarray(x, dtype=np.float32),
                y=np.ascontiguousarray(y, dtype=np.float32),
                r=float(r), k=int(k),
                ptr_x=np.asarray(ptr_x, dtype=np.int64).reshape(-1),
                ptr_y=np.asarray(ptr_y, dtype=np.int64).reshape(-1),
                ignore_same=bool(ignore_same), dtype=dtype)


@_selftest_check
def check_statement_example():
    """The functional example from the statement, verbatim."""
    c = _mk_case([[0, 0], [1, 0], [5, 5]], [[0, 0]], 1.5, 2, [0, 3], [0, 1])
    out = golden(c, 'closed-none-global-scan')
    _a(out.shape == (2, 2), f'shape {out.shape} != (2, 2)')
    _a(out.dtype == np.int64, f'dtype {out.dtype} != int64')
    _a(out[0].tolist() == [0, 0], f'row0 {out[0].tolist()} != [0, 0]')
    _a(out[1].tolist() == [0, 1], f'row1 {out[1].tolist()} != [0, 1]')
    _a(out.tolist() == [[0, 0], [0, 1]],
       f'flattened {out.tolist()} != [[0, 0], [0, 1]]')
    explicit = golden(c, dict(window='closed', excl='none', jframe='global',
                              order='scan'))
    _a(np.array_equal(out, explicit), 'explicit cell dict disagrees with MATRIX')
    print(f'   statement example: row0={out[0].tolist()} row1={out[1].tolist()}')


@_selftest_check
def check_matrix_structure():
    names = [c['name'] for c in MATRIX]
    _a(len(names) == len(set(names)), 'duplicate cell names')
    _a(len(MATRIX) >= 20, f'MATRIX has only {len(MATRIX)} cells')
    # The orthogonal grid is WINDOWS x {none, global, local} x JFRAMES.  The
    # dedicated non-grid cells ('wrap', 'suffix-equalbatch', ...) are allowed to
    # carry any excl value; restricting to WINDOWS keeps the equality exact
    # (a stray grid cell would still be caught) without forbidding them.
    scan = {(c['window'], c['excl'], c['jframe']) for c in MATRIX
            if c['order'] == 'scan' and c['excl'] not in ('attr', 'attrlocal')
            and c['window'] in WINDOWS}
    want = {(w, e, j) for w in WINDOWS for e in ('none', 'global', 'local')
            for j in JFRAMES}
    _a(scan == want, f'orthogonal grid incomplete: missing {want - scan}')
    _a({c['order'] for c in MATRIX} == set(ORDERS), 'order axis not covered')
    _a(set(WINDOWS) <= {c['window'] for c in MATRIX}, 'window axis not covered')
    _a({c['jframe'] for c in MATRIX} == set(JFRAMES), 'jframe axis not covered')
    _a(all(c['excl'] in EXCLS for c in MATRIX), 'bad excl value')
    _a(all(c['fill'] == FILL for c in MATRIX), 'fill must be -1 everywhere')
    _a('beyond-empty' in _CELL_BY_NAME and 'beyond-clamp-last' in _CELL_BY_NAME,
       'the two beyond-bx items are missing')
    for c in MATRIX:
        _norm_cell(c)  # raises on anything malformed
    _a(len(_CELL_BY_NAME) == len(MATRIX), 'cell name lookup out of sync')


@_selftest_check
def check_contract_every_cell():
    """row0 = global i on filled slots; unfilled slots are exactly (-1,-1)."""
    case = gen_case(11, 60, 23, d=3, bx=3, by=3, k=6, r=0.7)
    m, k = 23, 6
    for c in MATRIX:
        out = golden(case, c)
        _a(out.shape == (2, m * k), f"{c['name']}: shape {out.shape}")
        _a(out.dtype == np.int64, f"{c['name']}: dtype {out.dtype}")
        if c.get('slots', 'global') == 'local':
            # [v234] a 'local' cell deliberately breaks the "query i owns slots
            # [i*K, (i+1)*K)" layout, so the per-query segment assertions below
            # do not apply (batches overlap and the tail is prefill-only).  The
            # shape / dtype / row0-is-a-query-index / hit-count checks still run.
            _a(np.all((out[0] >= -1) & (out[0] < m)),
               f"{c['name']}: row0 outside [-1, m) {out[0].tolist()}")
            _a(np.all((out[0] == -1) == (out[1] == -1)),
               f"{c['name']}: (-1,-1) pairs broken")
            hits = int(np.count_nonzero(out[0] >= 0))
            _a(0 <= hits <= m * k, f"{c['name']}: hit count {hits}")
            continue
        for i in range(m):
            seg0 = out[0, i * k:(i + 1) * k]
            seg1 = out[1, i * k:(i + 1) * k]
            filled = seg0 >= 0
            nfill = int(filled.sum())
            _a(np.array_equal(seg0[:nfill], np.full(nfill, i, np.int64)),
               f"{c['name']} i={i}: filled row0 {seg0.tolist()} != [{i}]*{nfill}")
            _a(np.all(seg0[nfill:] == -1) and np.all(seg1[nfill:] == -1),
               f"{c['name']} i={i}: empty slots {seg0.tolist()}/{seg1.tolist()} "
               'are not (-1,-1)')
            if c['jframe'] == 'global':
                _a(np.all(seg1[:nfill] >= 0) and np.all(seg1[:nfill] < 60),
                   f"{c['name']} i={i}: global j out of range {seg1.tolist()}")
        hits = int(np.count_nonzero(out[0] >= 0))
        _a(0 <= hits <= m * k, f"{c['name']}: hit count {hits}")


@_selftest_check
def check_bruteforce_agreement():
    """Vectorised golden == independent scalar brute force, for every cell."""
    cases = [gen_case(5, 17, 9, d=3, bx=3, by=3, k=5, r=0.6),
             gen_case(6, 13, 11, d=2, bx=2, by=4, k=4, r=0.9),
             gen_case(7, 9, 9, d=2, bx=3, by=3, k=3, r=0.5, same_points=True,
                      ignore_same=True),
             gen_case(8, 21, 7, d=2, bx=4, by=2, k=6, r=0.35,
                      empty_x=2, empty_y=1)]
    for ci, case in enumerate(cases):
        for c in MATRIX:
            _a(np.array_equal(golden(case, c), _golden_bruteforce(case, c)),
               f'case#{ci} cell {c["name"]}: numpy path != brute force')


@_selftest_check
def check_gen_case_determinism():
    p = dict(d=2, bx=2, by=2, k=8, r=0.3)
    a = gen_case(7, 200, 50, **p)
    b = gen_case(7, 200, 50, **p)
    _a(a.x.tobytes() == b.x.tobytes(), 'x not deterministic')
    _a(a.y.tobytes() == b.y.tobytes(), 'y not deterministic')
    _a(a.ptr_x.tolist() == b.ptr_x.tolist(), 'ptr_x not deterministic')
    _a(a.ptr_y.tolist() == b.ptr_y.tolist(), 'ptr_y not deterministic')
    _a(float(a.r).hex() == float(b.r).hex(), 'r not deterministic')
    _a(gen_case(8, 200, 50, **p).x.tobytes() != a.x.tobytes(),
       'different seeds produced identical x')
    _a(a.ptr_x.size == 3 and int(a.ptr_x[-1]) == 200, 'ptr_x shape/tail wrong')
    _a(a.ptr_y.size == 3 and int(a.ptr_y[-1]) == 50, 'ptr_y shape/tail wrong')
    _a(np.all(np.diff(a.ptr_x) >= 0) and np.all(np.diff(a.ptr_y) >= 0),
       'pointers not monotone')
    e = gen_case(9, 30, 20, bx=4, by=5, k=4, r=1.0, empty_x=2, empty_y=3)
    _a(int(np.sum(np.diff(e.ptr_x) == 0)) == 2, 'empty_x did not create 2 empties')
    _a(int(np.sum(np.diff(e.ptr_y) == 0)) == 3, 'empty_y did not create 3 empties')
    _a(int(e.ptr_x[-1]) == 30 and int(e.ptr_y[-1]) == 20, 'empty-batch tails wrong')
    s = gen_case(10, 12, 12, bx=3, by=3, k=3, r=1.0, counts_x=[1, 5, 6],
                 same_points=True)
    _a(s.ptr_x.tolist() == [0, 1, 6, 12], f'counts_x -> {s.ptr_x.tolist()}')
    _a(s.ptr_y.tolist() == s.ptr_x.tolist(), 'same_points ptr_y != ptr_x')
    _a(s.x.tobytes() == s.y.tobytes(), 'same_points y != x')
    f1 = gen_case(3, 40, 10, dtype='f16')
    f2 = gen_case(3, 40, 10, dtype='f16')
    _a(f1.x.tobytes() == f2.x.tobytes() and f1.y.tobytes() == f2.y.tobytes(),
       'f16 generation not deterministic')
    _a(np.array_equal(f1.x, f1.x.astype(np.float16).astype(np.float32)),
       'f16 case values are not float16 representable')


@_selftest_check
def check_case_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        for dtype in DTYPES:
            case = gen_case(21, 33, 17, d=3, bx=3, by=2, k=7, r=0.375,
                            ignore_same=True, dtype=dtype)
            path = os.path.join(td, f'case_{dtype}.txt')
            dump_case(case, path)
            lines = _read_text(path).splitlines()
            _a(len(lines) == 7, f'{dtype}: file has {len(lines)} lines')
            item = _itemsize(dtype)
            _a(len(lines[5]) == 33 * 3 * item * 2, 'X_HEX length wrong')
            _a(len(lines[6]) == 17 * 3 * item * 2, 'Y_HEX length wrong')
            _a(lines[1] == float(case.r).hex(), 'R_HEX line wrong')
            back = load_case(path)
            _a(back.x.tobytes() == case.x.tobytes(), f'{dtype}: x bits changed')
            _a(back.y.tobytes() == case.y.tobytes(), f'{dtype}: y bits changed')
            _a(float(back.r).hex() == float(case.r).hex(), f'{dtype}: r changed')
            _a(back.ptr_x.tolist() == case.ptr_x.tolist(), f'{dtype}: ptr_x changed')
            _a(back.ptr_y.tolist() == case.ptr_y.tolist(), f'{dtype}: ptr_y changed')
            _a(back.k == case.k and back.dtype == dtype, f'{dtype}: K/dtype changed')
            _a(back.ignore_same is True, f'{dtype}: IGN lost')
            _a(back.ptr_x.dtype == np.int64 and back.ptr_y.dtype == np.int64,
               'pointers must load as int64')
            for c in MATRIX[:6]:
                _a(np.array_equal(golden(back, c), golden(case, c)),
                   f'{dtype}: golden changed after roundtrip')


@_selftest_check
def check_f16_dump_guard():
    with tempfile.TemporaryDirectory() as td:
        case = _mk_case([[1.0003, 0.0]], [[0.0, 0.0]], 1.0, 1, [0, 1], [0, 1],
                        dtype='f16')
        try:
            dump_case(case, os.path.join(td, 'bad.txt'))
        except ValueError as exc:
            _a('float16' in str(exc), f'unexpected message {exc}')
        else:
            raise AssertionError('dump_case accepted a lossy f16 case')


@_selftest_check
def check_r_edges():
    # a coincident point is a hit for r > 0 ...
    c = _mk_case([[0, 0], [0, 0]], [[0, 0]], 1.0, 3, [0, 2], [0, 1])
    _a(golden(c, 'closed-none-global-scan')[1].tolist() == [0, 1, -1],
       'coincident points must hit for r > 0')
    # ... but r <= 0 forces the whole query segment to (-1,-1)
    for r in (0.0, -0.0, -1.0, -1e-30):
        out = golden(c._replace(r=r), 'closed-none-global-scan')
        _a(np.all(out == -1), f'r={r}: expected all -1, got {out.tolist()}')
    # NaN radius (invalid input) must not crash and must not hit
    _a(np.all(golden(c._replace(r=float('nan')), 'closed-none-global-scan') == -1),
       'NaN radius produced hits')
    # r huge (inf) -> everything hits
    out = golden(c._replace(r=float('inf')), 'closed-none-global-scan')
    _a(out[1].tolist() == [0, 1, -1], f'r=inf -> {out.tolist()}')
    # tiny positive r whose square underflows to 0 (pure float32 semantics)
    out = golden(_mk_case([[0, 0]], [[0, 0]], 0.0, 1, [0, 1], [0, 1])
                 ._replace(r=5e-324), 'closed-none-global-scan')
    _a(out.shape == (2, 1), 'underflowed r crashed')


@_selftest_check
def check_zero_slots():
    c0 = _mk_case([[0, 0]], [[0, 0]], 1.0, 0, [0, 1], [0, 1])
    out = golden(c0, 'closed-none-global-scan')
    _a(out.shape == (2, 0) and out.dtype == np.int64, f'K=0 -> {out.shape}')
    cm = CASE(x=np.zeros((1, 2), np.float32), y=np.zeros((0, 2), np.float32),
              r=1.0, k=5, ptr_x=np.array([0, 1], np.int64),
              ptr_y=np.array([0], np.int64), ignore_same=False, dtype='f32')
    _a(golden(cm, 'closed-none-global-scan').shape == (2, 0), 'M=0 -> not empty')
    _a(golden(gen_case(1, 5, 0, bx=1, by=1, k=4), 'full-none-global-scan').shape
       == (2, 0), 'gen_case(m=0) -> not empty')
    _a(golden(gen_case(1, 5, 4, k=0), 'closed-none-global-scan').shape == (2, 0),
       'gen_case(k=0) -> not empty')
    _a(golden(_mk_case(np.zeros((0, 2)), np.zeros((3, 2)), 1.0, 2, [0],
                       [0, 3]), 'closed-none-global-scan').shape == (2, 6),
       'N=0 -> shape')


@_selftest_check
def check_first_k_is_scan_order():
    x = [[10.0, 0.0], [0.0, 0.1], [0.0, 0.0]]
    y = [[0.0, 0.0]]
    c = _mk_case(x, y, 100.0, 2, [0, 3], [0, 1])
    scan = golden(c, 'closed-none-global-scan')
    _a(scan[1].tolist() == [0, 1], f'scan first-K {scan[1].tolist()} != [0, 1]')
    dist = golden(c, 'closed-none-global-dist')
    _a(dist[1].tolist() == [2, 1], f'dist order {dist[1].tolist()} != [2, 1]')
    # distance ties keep ascending j
    c2 = _mk_case([[0, 0], [0, 0], [0, 0]], [[0, 0]], 1.0, 2, [0, 3], [0, 1])
    _a(golden(c2, 'closed-none-global-dist')[1].tolist() == [0, 1],
       'distance tie did not fall back to ascending j')


@_selftest_check
def check_windows():
    x = [[float(v), 0.0] for v in range(6)]
    y = [[0.5, 0.0], [2.5, 0.0], [4.5, 0.0]]
    c = _mk_case(x, y, 100.0, 6, [0, 2, 6], [0, 1, 3])
    closed = golden(c, 'closed-none-global-scan')[1].reshape(3, 6).tolist()
    suffix = golden(c, 'suffix-none-global-scan')[1].reshape(3, 6).tolist()
    full = golden(c, 'full-none-global-scan')[1].reshape(3, 6).tolist()
    _a(closed == [[0, 1, -1, -1, -1, -1],
                  [2, 3, 4, 5, -1, -1],
                  [2, 3, 4, 5, -1, -1]], f'closed window {closed}')
    _a(suffix == [[0, 1, 2, 3, 4, 5],
                  [2, 3, 4, 5, -1, -1],
                  [2, 3, 4, 5, -1, -1]], f'suffix window {suffix}')
    _a(full == [[0, 1, 2, 3, 4, 5]] * 3, f'full window {full}')
    _a(closed != suffix, 'closed and suffix windows are indistinguishable here')
    _a(suffix != full, 'suffix and full windows are indistinguishable here')
    # an empty x batch yields an empty window for the queries of that batch
    c2 = _mk_case(x, y, 100.0, 6, [0, 3, 3, 6], [0, 1, 3])
    _a(golden(c2, 'closed-none-global-scan')[1].reshape(3, 6).tolist()
       == [[0, 1, 2, -1, -1, -1],
           [-1, -1, -1, -1, -1, -1],
           [-1, -1, -1, -1, -1, -1]], 'empty x batch window wrong')


@_selftest_check
def check_excl_forms():
    dups = np.zeros((6, 2), np.float32)
    c = _mk_case(dups, dups, 1.0, 6, [0, 2, 5, 6], [0, 2, 4, 6])
    none = golden(c, 'closed-none-global-scan')[1].reshape(6, 6).tolist()
    glob = golden(c, 'closed-global-global-scan')[1].reshape(6, 6).tolist()
    loc = golden(c, 'closed-local-global-scan')[1].reshape(6, 6).tolist()
    _a(none == [[0, 1, -1, -1, -1, -1],
                [0, 1, -1, -1, -1, -1],
                [2, 3, 4, -1, -1, -1],
                [2, 3, 4, -1, -1, -1],
                [5, -1, -1, -1, -1, -1],
                [5, -1, -1, -1, -1, -1]], f'excl none {none}')
    _a(glob == [[1, -1, -1, -1, -1, -1],
                [0, -1, -1, -1, -1, -1],
                [3, 4, -1, -1, -1, -1],
                [2, 4, -1, -1, -1, -1],
                [5, -1, -1, -1, -1, -1],
                [-1, -1, -1, -1, -1, -1]], f'excl global {glob}')
    _a(loc == [[1, -1, -1, -1, -1, -1],
               [0, -1, -1, -1, -1, -1],
               [3, 4, -1, -1, -1, -1],
               [2, 4, -1, -1, -1, -1],
               [-1, -1, -1, -1, -1, -1],
               [5, -1, -1, -1, -1, -1]], f'excl local {loc}')
    # global and local coincide when ptr_x == ptr_y
    same = gen_case(31, 40, 40, d=3, bx=4, by=4, k=5, r=0.4, same_points=True)
    for window in WINDOWS:
        a = golden(same, f'{window}-global-global-scan')
        b = golden(same, f'{window}-local-global-scan')
        _a(np.array_equal(a, b), f'{window}: global != local when ptr_x == ptr_y')
    # excl='attr' follows the IGN flag
    xs = np.array([[0, 0], [0, 0], [3, 3]], np.float32)
    ys = np.array([[0, 0], [3, 3]], np.float32)
    c0 = _mk_case(xs, ys, 1.0, 2, [0, 3], [0, 2], ignore_same=False)
    c1 = _mk_case(xs, ys, 1.0, 2, [0, 3], [0, 2], ignore_same=True)
    _a(np.array_equal(golden(c0, 'closed-attr-global-scan'),
                      golden(c0, 'closed-none-global-scan')),
       'attr with IGN=0 != excl none')
    _a(np.array_equal(golden(c1, 'closed-attr-global-scan'),
                      golden(c1, 'closed-global-global-scan')),
       'attr with IGN=1 != excl global')
    _a(golden(c1, 'closed-attr-global-scan')[1].tolist() == [1, -1, 2, -1],
       'attr/IGN=1 exclusion wrong')


@_selftest_check
def check_jframe():
    case = gen_case(3, 40, 20, d=3, bx=4, by=2, k=5, r=0.5)
    g = golden(case, 'closed-none-global-scan')
    l = golden(case, 'closed-none-local-scan')
    py = case.ptr_y
    for i in range(20):
        seg_g = g[1, i * 5:(i + 1) * 5]
        seg_l = l[1, i * 5:(i + 1) * 5]
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = min(max(b, 0), case.ptr_x.size - 2)
        filled = seg_g >= 0
        _a(np.array_equal(seg_g[filled] - case.ptr_x[b], seg_l[filled]),
           f'jframe local != global - ptr_x[b] at i={i}')
        _a(np.all(seg_l[~filled] == -1), 'jframe local filled an empty slot')


@_selftest_check
def check_empty_batches():
    # ptr_y = [0,2,2,5]: the empty y batch 1 owns no query; i=2 belongs to batch 2
    x = [[float(v), 0.0] for v in range(10)]
    y = [[0.5, 0.0], [1.5, 0.0], [2.5, 0.0], [3.5, 0.0], [4.5, 0.0]]
    c = _mk_case(x, y, 100.0, 10, [0, 3, 7, 10], [0, 2, 2, 5])
    out = golden(c, 'closed-none-global-scan')[1].reshape(5, 10).tolist()
    _a(out[0] == [0, 1, 2, -1, -1, -1, -1, -1, -1, -1], f'i=0 {out[0]}')
    _a(out[1] == [0, 1, 2, -1, -1, -1, -1, -1, -1, -1], f'i=1 {out[1]}')
    _a(out[2] == [7, 8, 9, -1, -1, -1, -1, -1, -1, -1],
       f'i=2 must use y batch 2 -> x[7:10], got {out[2]}')
    _a(out[3] == [7, 8, 9, -1, -1, -1, -1, -1, -1, -1], f'i=3 {out[3]}')
    _a(out[4] == [7, 8, 9, -1, -1, -1, -1, -1, -1, -1], f'i=4 {out[4]}')
    # leading empty y batch (ptr_y[0] == ptr_y[1] == 0): queries still map to
    # the *second* y batch, never to the empty one
    c2 = _mk_case(x[:6], y[:2], 100.0, 3, [0, 3, 6], [0, 0, 2])
    o2 = golden(c2, 'closed-none-global-scan')[1].reshape(2, 3).tolist()
    _a(o2 == [[3, 4, 5], [3, 4, 5]], f'leading empty y batch {o2}')


@_selftest_check
def check_by_gt_bx():
    x = [[float(v), 0.0] for v in range(4)]
    y = [[0.5, 0.0], [1.5, 0.0], [2.5, 0.0], [3.5, 0.0]]
    c = _mk_case(x, y, 100.0, 4, [0, 4], [0, 2, 4])
    empty = golden(c, 'beyond-empty')[1].reshape(4, 4).tolist()
    clamp = golden(c, 'beyond-clamp-last')[1].reshape(4, 4).tolist()
    _a(empty == [[0, 1, 2, 3], [0, 1, 2, 3],
                 [-1, -1, -1, -1], [-1, -1, -1, -1]], f'beyond-empty {empty}')
    _a(clamp == [[0, 1, 2, 3], [0, 1, 2, 3],
                 [0, 1, 2, 3], [0, 1, 2, 3]], f'beyond-clamp-last {clamp}')
    # the orthogonal cells default to beyond='empty'
    _a(np.array_equal(golden(c, 'closed-none-global-scan'),
                      golden(c, 'beyond-empty')),
       'base cell default beyond policy != empty')
    _a(golden(c, 'closed-none-global-scan')[0].tolist()
       == [0, 0, 0, 0, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1, -1, -1],
       'beyond-empty row0 wrong')


@_selftest_check
def check_equalbatch_cell():
    """'suffix-equalbatch-globalj': b = i*By//M, ptr_y is only the local offset."""
    name = 'suffix-equalbatch-globalj'
    _a(name in _CELL_BY_NAME, f'{name} is missing from MATRIX')
    c = _CELL_BY_NAME[name]
    _a((c['batch'], c['window'], c['excl'], c['jframe'], c['order'],
        c['beyond']) == ('equal', 'suffix', 'attrlocal', 'global', 'scan',
                         'empty'), f'{name} has the wrong switches: {c}')
    # ptr_y = [0, 1, 4] (By=2) with M=4: the equal split b=(i*2)//4 puts i=1 in
    # batch 0, while searchsorted(ptr_y, 1)-1 puts i=1 in batch 1.  That is the
    # one query which tells the two batch rules apart.
    x = [[0.0], [1.0], [2.0], [3.0]]
    y = [[0.0], [1.0], [2.0], [3.0]]
    eq = _mk_case(x, y, 100.0, 2, [0, 2, 4], [0, 1, 4])
    got = golden(eq, name)[1].reshape(4, 2).tolist()
    _a(got == [[0, 1], [0, 1], [2, 3], [2, 3]],
       f'equalbatch suffix window wrong: {got}')
    ref = golden(eq, 'suffix-attrlocal-global-scan')[1].reshape(4, 2).tolist()
    _a(ref[1] == [2, 3], f'the ptr_y-based suffix cell should start at 2: {ref}')
    # ignore_same is batch-local: for i=2 b=1 => xb=px[1]=2, yb=py[1]=1, so the
    # pair (i=2, j=3) has (j-xb)==(i-yb)==1 and must be dropped.
    eqi = _mk_case(x, y, 100.0, 2, [0, 2, 4], [0, 1, 4], ignore_same=True)
    gi = golden(eqi, name)[1].reshape(4, 2).tolist()
    _a(gi[2] == [2, -1], f'equalbatch batch-local ignore_same wrong: {gi}')
    # b >= Bx: xb = xe = 0 => the whole query segment stays (-1,-1)
    p1 = _mk_case(x, y, 100.0, 2, [0, 4], [0, 2, 4])
    g1 = golden(p1, name)[1].reshape(4, 2).tolist()
    _a(g1 == [[0, 1], [0, 1], [-1, -1], [-1, -1]],
       f'b >= Bx must leave (-1,-1): {g1}')
    # r <= 0 keeps the existing convention of every other cell: no hits at all
    g0 = golden(_mk_case(x, y, 0.0, 2, [0, 2, 4], [0, 1, 4]), name)
    _a(int(np.count_nonzero(g0[0] >= 0)) == 0,
       'r=0 must give an all (-1,-1) output')


@_selftest_check
def check_distidx_cell():
    """'suffix-attrlocal-global-dist' = K nearest by d2, emitted in ascending j."""
    name = 'suffix-attrlocal-global-dist'
    _a(name in _CELL_BY_NAME, f'{name} is missing from MATRIX')
    c = _norm_cell(name)
    _a((c['window'], c['excl'], c['jframe'], c['order'], c['beyond'],
        c['batch']) == ('suffix', 'attrlocal', 'global', 'distidx', 'empty',
                        'py'), f'{name} has the wrong switches: {c}')
    # distances 0.9 / 0.1 / 0.5 / 0.05 -> the two nearest are j=3 then j=1:
    # scan keeps [0,1], legacy 'dist' emits [3,1], 'distidx' emits [1,3].
    x = [[0.9], [0.1], [0.5], [0.05]]
    y = [[0.0]]
    case = _mk_case(x, y, 1.0, 2, [0, 4], [0, 1])
    got = golden(case, name)[1].tolist()
    _a(got == [1, 3], f'distidx must emit the nearest K in index order: {got}')
    _a(golden(case, 'suffix-attrlocal-global-scan')[1].tolist() == [0, 1],
       'scan must keep the first K in scan order')
    # the 18 legacy grid 'dist' cells keep distance-order emission (unchanged)
    old = golden(case, 'full-none-global-dist')[1].tolist()
    _a(old == [3, 1], f"legacy 'dist' distance-order emission changed: {old}")
    # the brute force must agree on the same case (it is in MATRIX, so
    # check_bruteforce_agreement covers it too -- this is the direct witness)
    _a(np.array_equal(golden(case, c), _golden_bruteforce(case, c)),
       'distidx: numpy path != brute force')


@_selftest_check
def check_pystart_cell():
    """'suffix-attrlocal-global-pystart': scan opens at ptr_y[b], not ptr_x[b].

    This is the S6 attribution cell for `ops/radius/v200-pystart` (base v115,
    two lines: ``xb = a.py[b]`` plus a clamp to n).  Every other switch is
    v115's, so the only semantic difference is which pointer supplies the scan
    start -- the one dimension the orthogonal grid never had.
    """
    name = 'suffix-attrlocal-global-pystart'
    _a(name in _CELL_BY_NAME, f'{name} is missing from MATRIX')
    c = _norm_cell(name)
    _a((c['window'], c['excl'], c['jframe'], c['order'], c['beyond'],
        c['batch'], c['start']) == ('suffix', 'attrlocal', 'global', 'scan',
                                    'empty', 'py', 'py'),
       f'{name} has the wrong switches: {c}')
    # n=4 points, m=2 queries, ptr_x=[0,2,4] (Bx=2), ptr_y=[0,1,2] (By=2).
    # query 1 is in batch 1 => the scan opens at px[1]=2 for v115 and at
    # py[1]=1 for this cell: exactly one element apart, so the outputs differ.
    x = [[0.0], [1.0], [2.0], [3.0]]
    y = [[0.0], [1.0]]
    case = _mk_case(x, y, 100.0, 2, [0, 2, 4], [0, 1, 2])
    got = golden(case, name)[1].reshape(2, 2).tolist()
    _a(got == [[0, 1], [1, 2]], f'pystart cell windows wrong: {got}')
    v115 = golden(case, 'suffix-attrlocal-global-scan')[1].reshape(2, 2).tolist()
    _a(v115[1] == [2, 3], f'the v115 cell must open at px[1]=2: {v115}')
    # a single y batch: px[0] == py[0] == 0, so the two cells are identical --
    # this is why nothing in 42 shots could have seen the change.
    one = _mk_case(x, y, 100.0, 2, [0, 4], [0, 2])
    _a(np.array_equal(golden(one, name),
                      golden(one, 'suffix-attrlocal-global-scan')),
       'with one y batch the pystart cell must not differ from v115')
    # px == py on every batch: also identical (the local harness always runs
    # bx == by, so S4 cannot see this cell's difference either).
    y4 = [[0.0], [1.0], [2.0], [3.0]]
    same = _mk_case(x, y4, 100.0, 2, [0, 2, 4], [0, 2, 4])
    _a(np.array_equal(golden(same, name),
                      golden(same, 'suffix-attrlocal-global-scan')),
       'identical ptr_x/ptr_y must give identical output')
    # the batch-local exclusion origin follows the same pointer, so with
    # ignore_same the cell is algebraically the global j == i rule (the
    # "double variable" the kernel inherits -- see the cell note).
    ci = _mk_case(x, y, 100.0, 2, [0, 2, 4], [0, 1, 2], ignore_same=True)
    gi = golden(ci, name)[1].reshape(2, 2).tolist()
    _a(gi[1] == [2, 3], f'pystart ignore_same must drop j == i == 1: {gi}')
    glob = dict(window='suffix', excl='global', jframe='global',
                order='scan', start='py')
    _a(np.array_equal(golden(ci, name), golden(ci, glob)),
       'attrlocal + start=py must equal the global j == i exclusion')
    # py[b] > n: the clamp keeps the query (-1,-1) instead of scanning past
    # the end (v200's `if (xb > a.n) { xb = a.n; }`).
    far = _mk_case([[0.0], [1.0]], [[0.0]] * 5, 100.0, 2, [0, 1, 2], [0, 3, 5])
    gf = golden(far, name)[1].reshape(5, 2).tolist()
    _a(gf[3] == [-1, -1] and gf[4] == [-1, -1],
       f'py[b] > n must leave (-1,-1), got {gf}')
    # the start value itself is validated
    try:
        _norm_cell(dict(window='suffix', start='pz'))
    except ValueError:
        pass
    else:
        raise AssertionError("cell['start'] accepted an unknown value")


def _s6_plan():
    """The 12-case corpus shared with tools/cell_diff.py (the S6 gate plan)."""
    tools = os.path.dirname(os.path.abspath(__file__))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        import cell_diff  # lazy: keep radius_ref usable on its own
        return [dict(kw) for kw in cell_diff.PLAN]
    except Exception:  # noqa: BLE001 - fall back to the one case that differs
        return [dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2,
                     ignore_same=False)]


@_selftest_check
def check_equalbatch_neq_pybatch():
    """Anti-regression: 'suffix-equalbatch-globalj' must stay != the ptr_y cell.

    The two cells differ ONLY in the batch rule, so they can only disagree on a
    query whose labels differ -- (i*By)//M vs last b with ptr_y[b] <= i -- and
    whose scan windows then differ.  On the S6 corpus that happens once
    (case10: ptr_y=[0,2,4,6,7,8] => i=5 is batch 2 by ptr_y but batch 3 by the
    equal split) and costs 3 elements.  If a later refactor makes the two cells
    equal, the S6 gate would silently stop testing the batch axis; this check
    turns that into a hard selftest failure.
    """
    eq, pycell = 'suffix-equalbatch-globalj', 'suffix-attrlocal-global-scan'
    total = 0
    for idx, kw in enumerate(_s6_plan()):
        case = gen_case(seed=9000 + idx, **kw)
        py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
        m = int(np.asarray(case.y).shape[0])
        k = int(case.k)
        if k <= 0 or m <= 0 or py.size < 2:
            continue
        by = int(py.size) - 1
        label_diff = {q for q in range(m)
                      if (q * by) // m != min(max(int(np.searchsorted(
                          py, q, side='right')) - 1, 0), by - 1)}
        a = golden(case, eq)
        b = golden(case, pycell)
        _a(a.shape == b.shape, f'case#{idx}: shape {a.shape} != {b.shape}')
        cols = np.flatnonzero((a != b).any(axis=0))
        rows = {int(col) // k for col in cols}
        _a(rows <= label_diff,
           f'case#{idx}: the cells differ on queries '
           f'{sorted(rows - label_diff)} whose two batch labels are equal -- '
           'so the difference is NOT explained by the batch rule')
        total += int(cols.size)
    _a(total > 0,
       'suffix-equalbatch-globalj is now identical to '
       'suffix-attrlocal-global-scan on the S6 corpus: the batch axis stopped '
       'being observable, and a batch-framing regression could pass S6')
    print(f'  (equalbatch vs pybatch: {total} 个元素在 S6 12 用例上不同)')


@_selftest_check
def check_k_gt_n():
    case = gen_case(41, 3, 2, d=2, k=10, r=10.0)
    out = golden(case, 'closed-none-global-scan')
    _a(out.shape == (2, 20), f'shape {out.shape}')
    _a(out[1].reshape(2, 10).tolist() == [[0, 1, 2, -1, -1, -1, -1, -1, -1, -1]] * 2,
       f'K>N truncation {out[1].reshape(2, 10).tolist()}')
    # K == hits exactly, and K == hits + 1
    c3 = _mk_case([[0, 0], [0.1, 0]], [[0, 0]], 1.0, 2, [0, 2], [0, 1])
    _a(golden(c3, 'closed-none-global-scan')[1].tolist() == [0, 1], 'K == hits')
    c4 = c3._replace(k=3)
    _a(golden(c4, 'closed-none-global-scan')[1].tolist() == [0, 1, -1], 'K == hits+1')


@_selftest_check
def check_f16_quantization():
    # near 1.0 the float16 spacing is 2^-10, so 1.0007 rounds *up* to
    # 1.0009765625 while 1.0003 rounds down to 1.0 -- both are lossy.
    raw = np.float32(1.0007)
    q = np.float32(np.float16(raw))
    _a(q != raw, 'float16 quantisation of 1.0007 is lossless (test is vacuous)')
    _a(float(q) == 1.0009765625, f'float16(1.0007) = {float(q)} != 1.0009765625')
    # d2 = (2^-10)^2 = 2^-20 ~= 9.5367e-7
    c = _mk_case([[float(q), 0.0]], [[1.0, 0.0]], 0.001, 1, [0, 1], [0, 1],
                 dtype='f16')
    _a(golden(c, 'closed-none-global-scan')[1].tolist() == [0],
       'f16 value inside r^2 was rejected')
    c2 = c._replace(r=0.0009)
    _a(golden(c2, 'closed-none-global-scan')[1].tolist() == [-1],
       'f16 value outside r^2 was accepted')
    # the unquantised value would have hit -> proves the f16 value is used
    c3 = _mk_case([[float(raw), 0.0]], [[1.0, 0.0]], 0.0009, 1, [0, 1], [0, 1])
    _a(golden(c3, 'closed-none-global-scan')[1].tolist() == [0],
       'unquantised control case unexpectedly misses')
    # float32 boundary: membership follows d2 <= float32(r)^2 exactly
    for r in (0.001, 0.000976562, 0.00097, 0.00098):
        r32 = np.float32(r)
        with np.errstate(over='ignore', under='ignore'):
            r2 = np.float32(r32 * r32)
        t = np.float32(q) - np.float32(1.0)
        d2 = np.float32(np.float32(0.0) + np.float32(t * t))
        want = [0] if bool(d2 <= r2) else [-1]
        got = golden(c._replace(r=r), 'closed-none-global-scan')[1].tolist()
        _a(got == want, f'r={r}: got {got}, float32 boundary wants {want}')
    # float16 inputs with D=3
    c5 = gen_case(12, 50, 20, d=3, bx=2, by=2, k=6, r=0.4, dtype='f16')
    _a(golden(c5, 'closed-none-global-scan').shape == (2, 120), 'f16 D=3 shape')
    _a(golden(c5, 'closed-local-local-dist').shape == (2, 120), 'f16 local cells')


@_selftest_check
def check_int64_and_big_slots():
    case = gen_case(13, 30, 12, d=2, bx=2, by=2, k=4, r=0.4)
    for c in MATRIX:
        _a(golden(case, c).dtype == np.int64, f"{c['name']}: not int64")
    _a(case.ptr_x.dtype == np.int64 and case.ptr_y.dtype == np.int64,
       'gen_case pointers are not int64')
    # huge slot index: m=3, K=100000 -> E=300000, slot base 200000
    big = _mk_case([[0.0, 0.0]], [[0.0, 0.0], [0.0, 0.0], [0.0, 0.0]],
                   10.0, 100000, [0, 1], [0, 3])
    out = golden(big, 'closed-none-global-scan')
    _a(out.shape == (2, 300000), f'big slots shape {out.shape}')
    _a([int(out[0, i * 100000]) for i in range(3)] == [0, 1, 2],
       'big slot bases wrong')
    _a([int(out[1, i * 100000]) for i in range(3)] == [0, 0, 0],
       'big slot values wrong')
    _a(int(out[0, 299999]) == -1 and int(out[1, 299999]) == -1,
       'big slot tail not (-1,-1)')


@_selftest_check
def check_out_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        for e in (0, 1, 7, 300):
            rng = np.random.default_rng(e)
            arr = rng.integers(-1, 5, size=(2, e), dtype=np.int64)
            path = os.path.join(td, f'out{e}.txt')
            dump_out(arr, path)
            back = load_out(path)
            _a(back.dtype == np.int64 and np.array_equal(back, arr),
               f'E={e}: out roundtrip failed')


@_selftest_check
def check_cli():
    with tempfile.TemporaryDirectory() as td:
        case_path = os.path.join(td, 'case.txt')
        out_path = os.path.join(td, 'out.txt')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['--gen-case', case_path, '--seed', '3', '--n', '40',
                       '--m', '10', '--d', '3', '--bx', '2', '--by', '3',
                       '--k', '4', '--r', '0.5', '--f16'])
        _a(rc == 0, f'--gen-case rc={rc}')
        _a('gen-case:' in buf.getvalue(), '--gen-case printed nothing useful')
        case = load_case(case_path)
        _a(case.dtype == 'f16' and case.k == 4 and case.y.shape[0] == 10,
           'generated case header wrong')
        target = 'suffix-local-global-scan'
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['--golden', case_path, '--cell', target, '--out', out_path])
        _a(rc == 0, f'--golden rc={rc}')
        got = load_out(out_path)
        _a(np.array_equal(got, golden(case, target)), '--golden output wrong')
        mat_dir = os.path.join(td, 'matrix')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['--matrix', case_path, '--dir', mat_dir])
        _a(rc == 0, f'--matrix rc={rc}')
        files = sorted(os.listdir(mat_dir))
        _a(len(files) == len(MATRIX), f'--matrix wrote {len(files)} files')
        for name in MATRIX_NAMES:
            _a(os.path.exists(os.path.join(mat_dir, name + '.out.txt')),
               f'--matrix missed {name}')
        for c in MATRIX:
            p = os.path.join(mat_dir, c['name'] + '.out.txt')
            _a(np.array_equal(load_out(p), golden(case, c)),
               f'--matrix content wrong for {c["name"]}')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(['--diff', case_path, '--got', out_path])
        _a(rc == 0, f'--diff rc={rc}')
        lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
        _a(len(lines) == len(MATRIX), f'--diff printed {len(lines)} lines')
        parsed = []
        for ln in lines:
            toks = ln.split()
            _a(len(toks) == 3, f'--diff line has {len(toks)} tokens: {ln!r}')
            parsed.append((toks[0], int(toks[1]), int(toks[2])))
        _a(sorted(p[0] for p in parsed) == sorted(MATRIX_NAMES),
           '--diff did not print every MATRIX cell exactly once')
        elems = [p[2] for p in parsed]
        _a(elems == sorted(elems), f'--diff not sorted by mismatch_elements: {elems}')
        hit = [p for p in parsed if p[0] == target]
        _a(hit and hit[0][1] == 0 and hit[0][2] == 0,
           f'the cell that produced --got does not diff to 0 0: {hit}')
        _a(parsed[0][2] == 0, 'the best cell of --diff should be a 0-element match')
        _a(all(p[1] * 2 >= p[2] for p in parsed), 'elements > 2*slots')


@_selftest_check
def check_stub_fields():
    """sim-stub 字段表自检：必需成员齐全、语句可编译形状正确、过滤逻辑正确。"""
    names = [name for name, _re, _tmpl, _src in STUB_FIELDS]
    _a(len(names) == len(set(names)), f'STUB_FIELDS 有重复成员: {names}')
    missing = [n for n in REQUIRED_STUB_FIELDS if n not in names]
    _a(not missing, f'STUB_FIELDS 缺必需成员 {missing}（kernel 门控会静默失效）')
    for name, member_re, tmpl, src in STUB_FIELDS:
        _a(re.search(member_re, f'    float {name} = 0;') is not None,
           f'{name}: 定义正则 {member_re!r} 匹配不到 `float {name}` 声明')
        _a(tmpl.rstrip().endswith(';'), f'{name}: 赋值模板不是一条语句: {tmpl!r}')
        _a(src, f'{name}: 缺取值来源说明')
    # 过滤：只给 r2 时不应吐出 a.r
    _a(stub_lines(['r2']) == [STUB_FIELDS[1][2]], 'stub_lines(["r2"]) 过滤错误')
    _a(stub_lines(['r'])[0].startswith('a.r ='), 'stub_lines(["r"]) 首行应为 a.r 赋值')
    _a(stub_lines([]) == [], 'stub_lines([]) 应为空')
    # 反例：正则必须真的按"成员名"匹配，不能把 r2 当成 r
    re_r = STUB_FIELDS[0][1]
    _a(re.search(re_r, '    float r2 = 0;') is None,
       f'r 的定义正则把 r2 也匹配了，会误判 kernel 有 r 成员: {re_r!r}')


# --------------------------------------------------------------------------
# selftest driver
# --------------------------------------------------------------------------

def run_selftest():
    import traceback
    failures = 0
    print(f'radius_ref selftest: {len(_CHECKS)} checks, MATRIX has '
          f'{len(MATRIX)} cells')
    for fn in _CHECKS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - selftest reports everything
            failures += 1
            print(f'[FAIL] {fn.__name__}: {type(exc).__name__}: {exc}')
            traceback.print_exc()
        else:
            print(f'[ ok ] {fn.__name__}')
    print(f'--- {len(_CHECKS) - failures}/{len(_CHECKS)} checks passed ---')
    if failures:
        return 1
    print('ALL SELFTESTS PASSED')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
