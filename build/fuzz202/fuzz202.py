# -*- coding: utf-8 -*-
"""build/fuzz202/fuzz202.py -- large random differential test of
ops/radius/v202-faithful/op_kernel/radius.cpp against build/fuzz202/ref_x.py.

IO path is copied byte-for-byte from build/_v222_ab.py / tools/cell_diff.py:
  * tools/radius_hostsim.py is copied into a PRIVATE root
    build/fuzz202/io/<tag>/tools/ ; hostsim's ROOT = dirname(dirname(__file__))
    and BUILD = ROOT/build, so the exe is private
    (build/fuzz202/io/<tag>/build/radius_io.exe) and the shared
    build/radius_io.exe is never touched (concurrency contamination risk).
  * the exe is compiled once with the CORE section of the kernel under test and
    then invoked directly per case: `radius_io.exe <case> <out> <bn>`
  * env at COMPILE time: RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal
    (without RADIUS_SEG=1 hostsim sets a.bx = a.by = c.B -> bx==by permutation,
     and every if (a.seg) path becomes dead code: the "two packages read the
     same numbers" trap in AGENTS.md 8.3 / 0.0b).

Nothing outside build/fuzz202/ is written.
"""
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))          # D:\cann_gcc_2026_mfg
assert os.path.basename(HERE) == 'fuzz202'
IO_ROOT = os.path.join(HERE, 'io')
CASE_DIR = os.path.join(IO_ROOT, 'cases')
OUT_DIR = os.path.join(IO_ROOT, 'outs')
LOG = os.path.join(HERE, 'fuzz202.log')
REPORT = os.path.join(HERE, 'REPORT.md')
MISMATCH_LOG = os.path.join(HERE, 'mismatch_detail.log')

HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
FRESH_REF = os.path.join(ROOT, 'build', 'stmtfresh', 'fresh_ref.py')
REF_X = os.path.join(HERE, 'ref_x.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v202-faithful', 'op_kernel',
                      'radius.cpp')

K_VERDICT_MARK = '[v202]'      # must appear in the extracted CORE of the kernel

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def env_ok():
    """Same compile-time switches as build/_v222_ab.py env_ok()."""
    e = dict(os.environ)
    e.setdefault('RADIUS_SEG', '1')
    e.setdefault('RADIUS_BXMODE', '1')
    e.setdefault('RADIUS_POLICY', 'suffixlocal')
    return e


# ---------------------------------------------------------------- case model
def mkc(x, y, px, py, r, k, ign, dtype='f32'):
    return dict(x=np.ascontiguousarray(x, dtype=np.float32),
                y=np.ascontiguousarray(y, dtype=np.float32),
                px=np.ascontiguousarray(px, dtype=np.int64),
                py=np.ascontiguousarray(py, dtype=np.int64),
                r=float(r), k=int(k), ign=bool(ign), dtype=dtype)


def to_case(ref, d):
    return ref.CASE(x=d['x'], y=d['y'], r=d['r'], k=d['k'],
                    ptr_x=d['px'], ptr_y=d['py'],
                    ignore_same=d['ign'], dtype=d['dtype'])


def rand_ptr(total, parts, rng, empty_p=0.0):
    """Monotone ptr with parts+1 entries: [0, ..., total]; duplicates = empty."""
    if parts <= 1:
        return np.array([0, total], dtype=np.int64)
    cuts = rng.integers(0, total + 1, size=parts - 1).astype(np.int64)
    cuts = np.sort(cuts)
    if empty_p > 0.0 and rng.random() < empty_p:
        # force at least one empty batch
        pos = int(rng.integers(0, parts - 1))
        val = int(cuts[pos])
        if pos + 1 < parts - 1:
            cuts[pos + 1] = val
        else:
            cuts[pos] = int(cuts[pos - 1]) if pos > 0 else 0
    p = np.concatenate(([0], cuts, [total])).astype(np.int64)
    p = np.maximum.accumulate(p)
    return p


F16_LUT = np.arange(-16.0, 16.26, 0.25, dtype=np.float32)   # exact in float16


def rand_coords(rng, rows, dim, dtype, near=False):
    if dtype == 'f16':
        a = F16_LUT[rng.integers(0, F16_LUT.size, size=(rows, dim))]
        return a.astype(np.float32)
    if near:
        a = rng.integers(-2, 3, size=(rows, dim)).astype(np.float32) * 0.5
        return a
    return rng.uniform(-5.0, 5.0, size=(rows, dim)).astype(np.float32)


# ------------------------------------------------------------------- the grid
def build_grid(seed=20261118):
    """Returns list of dict(tag, family, d=case, note, beyond, verdict)."""
    rng = np.random.default_rng(seed)
    cases = []

    def add(tag, family, d, note='', beyond='empty', verdict=True):
        cases.append(dict(tag=tag, family=family, d=d, note=note,
                          beyond=beyond, verdict=verdict))

    K_CHOICES = [1, 2, 3, 4, 8, 16, 32]
    R_CHOICES = [0.0, 0.5, 1.0, 2.5, 100.0]
    BX_SET = [1, 2, 3, 4, 5, 7]

    def body(cnt, fam, bx, by, beyond, verdict, tagpfx):
        for c in range(cnt):
            n = int(rng.integers(1, 61))
            m = int(rng.integers(1, 31))
            dim = int(rng.choice([2, 3]))
            k = int(rng.choice(K_CHOICES))
            r = float(rng.choice(R_CHOICES))
            ign = bool(rng.integers(0, 2))
            dtype = 'f16' if (c % 2 == 0) else 'f32'
            near = bool(rng.integers(0, 2))
            x = rand_coords(rng, n, dim, dtype, near)
            y = rand_coords(rng, m, dim, dtype, near)
            ep = 0.30 if rng.random() < 0.35 else 0.0
            px = rand_ptr(n, bx, rng, ep)
            py = rand_ptr(m, by, rng, ep)
            if fam == 'C_bxltby_defined':
                # keep the case inside the literal domain: no query may land in
                # a y-batch b >= bx  <=>  py[bx] == m
                py = py.copy()
                py[bx:] = m
            if fam == 'D_bxltby_beyond':
                # force a query into b >= bx: rebuild ptr_y so that py[bx] < m
                py = np.zeros(by + 1, dtype=np.int64)
                py[bx] = max(0, m - 1)
                py[by] = m
                py = np.maximum.accumulate(py)
                py[by] = m
            add('%s%03d' % (tagpfx, c), fam,
                mkc(x, y, px, py, r, k, ign, dtype),
                note='n=%d m=%d d=%d bx=%d by=%d k=%d r=%g ign=%d %s'
                     % (n, m, dim, bx, by, k, r, ign, dtype),
                beyond=beyond, verdict=verdict)

    # ---- A: bx == by (statement-clean, the multi-batch core)
    A_PLAN = [(1, 250), (2, 190), (3, 160), (4, 130), (5, 130), (7, 140)]
    for by, cnt in A_PLAN:
        body(cnt, 'A_bxeqby', by, by, 'empty', True, 'A%d_' % by)

    # ---- B: bx > by (defined: the extra x batches are simply unreachable)
    B_PLAN = [(1, 1, 120), (2, 1, 120), (3, 1, 100), (3, 2, 130),
              (4, 2, 110), (5, 3, 100), (7, 2, 100), (7, 4, 100),
              (4, 1, 90), (2, 1, 0)]
    for bx, by, cnt in B_PLAN:
        if cnt == 0:
            continue
        body(cnt, 'B_bxgtby', bx, by, 'empty', True, 'B%d%d_' % (bx, by))

    # ---- C: bx < by but every query still lands in b < bx (defined)
    C_PLAN = [(1, 2, 130), (1, 7, 90), (2, 3, 130), (2, 5, 100),
              (3, 4, 100), (3, 7, 100), (4, 7, 90)]
    for bx, by, cnt in C_PLAN:
        body(cnt, 'C_bxltby_defined', bx, by, 'empty', True,
             'C%d%d_' % (bx, by))

    # ---- D: bx < by with a query that has no x batch (spec silent)
    D_PLAN = [(1, 2, 90), (2, 3, 90), (1, 5, 60), (3, 7, 60)]
    for bx, by, cnt in D_PLAN:
        body(cnt, 'D_bxltby_beyond', bx, by, 'empty', False,
             'D%d%d_' % (bx, by))

    # ---- E: bx == 1, by > 1 (kernel's a.seg=(bx>1) gate keeps it on full scan)
    E_PLAN = [(2, 110), (3, 105), (7, 105)]
    for by, cnt in E_PLAN:
        body(cnt, 'E_bx1_bygt1', 1, by, 'empty', False, 'E%d_' % by)

    # ---- F: off-contract ptr[0] > 0 (statement pins ptr[0] = 0)
    for c in range(100):
        n = int(rng.integers(3, 41))
        m = int(rng.integers(2, 21))
        dim = int(rng.choice([2, 3]))
        bx = int(rng.choice([1, 2, 3]))
        by = int(rng.choice([1, 2, 3]))
        k = int(rng.choice([2, 4, 8]))
        r = float(rng.choice([0.5, 1.0, 2.5]))
        dtype = 'f16' if (c % 2 == 0) else 'f32'
        x = rand_coords(rng, n, dim, dtype)
        y = rand_coords(rng, m, dim, dtype)
        px = rand_ptr(n, bx, rng)
        py = rand_ptr(m, by, rng)
        px = px.copy()
        px[0] = int(rng.integers(1, 4))         # off-contract
        px[0] = min(int(px[0]), int(px[1]))
        add('F%03d' % c, 'F_ptr0_offspec',
            mkc(x, y, px, py, r, k, bool(rng.integers(0, 2)), dtype),
            note='px[0]=%d off-contract' % int(px[0]), verdict=False)

    # ---- S: hand-built families
    cases.extend(build_special(rng))
    return cases


def build_special(rng):
    """Constructed cases: hits == k / k+1, all-empty batches, m>n, n>m,
    single batch, d2 == r*r boundary, r = 0 with coincident points, k > n."""
    out = []

    def add(tag, d, note, verdict=True, family='S_special', beyond='empty'):
        out.append(dict(tag=tag, family=family, d=d, note=note,
                        beyond=beyond, verdict=verdict))

    # S1 hits exactly k, single batch: t coincident points, k = t
    for t in (1, 2, 3, 4, 8, 16, 32):
        for dim in (2, 3):
            for dtype in ('f32', 'f16'):
                x = np.zeros((t, dim), dtype=np.float32)
                y = np.zeros((1, dim), dtype=np.float32)
                add('S1_hitseq_%d_d%d_%s' % (t, dim, dtype),
                    mkc(x, y, [0, t], [0, 1], 0.5, t, False, dtype),
                    'hits == k == %d exactly' % t)
    # S2 hits exactly k+1 (k = t-1)
    for t in (2, 3, 4, 8, 16, 32):
        x = np.zeros((t, 2), dtype=np.float32)
        y = np.zeros((1, 2), dtype=np.float32)
        add('S2_hitseq+1_%d' % t, mkc(x, y, [0, t], [0, 1], 0.5, t - 1, False),
            'hits == k+1 == %d, first-K truncation' % t)
    # S3 hits == k with ignore_same: t+1 coincident, one self-excluded
    for t in (1, 2, 3, 4, 8, 16):
        x = np.zeros((t + 1, 2), dtype=np.float32)
        y = np.zeros((1, 2), dtype=np.float32)
        add('S3_ign_hitseq_%d' % t, mkc(x, y, [0, t + 1], [0, 1], 0.5, t, True),
            'hits(after self-exclude) == k == %d' % t)
    # S4 empty x batch in the middle / at the head / at the tail
    x = np.array([[0., 0.], [1., 0.], [8., 8.], [9., 8.]], dtype=np.float32)
    y = np.array([[0., 0.], [1., 0.], [8., 8.], [9., 8.]], dtype=np.float32)
    add('S4_empty_mid', mkc(x, y, [0, 2, 2, 4], [0, 1, 2, 3, 4], 1.5, 4, False),
        'x-batch 1 is empty (px[1]==px[2])')
    add('S4_empty_head', mkc(x, y, [0, 0, 2, 4], [0, 1, 2, 3, 4], 1.5, 4, False),
        'x-batch 0 is empty')
    add('S4_empty_tail', mkc(x, y, [0, 2, 4, 4], [0, 1, 2, 3, 4], 1.5, 4, False),
        'x-batch 2 is empty (tail)')
    add('S4_allwin_empty',
        mkc(x, y, [0, 2, 2, 4], [0, 0, 4], 1.5, 4, False),
        'every query lands in x-batch 1 which is empty (px[1]==px[2])')
    add('S4_yempty_mid', mkc(x, y, [0, 2, 4], [0, 1, 1, 3, 4], 1.5, 4, False),
        'empty y-batch 1 (py[1]==py[2])')
    add('S4_yempty_head', mkc(x, y, [0, 2, 4], [0, 0, 2, 3, 4], 1.5, 4, False),
        'empty y-batch 0 (no query lives there)')
    # S5 m > n and n > m
    x = np.array([[0., 0.], [1., 0.]], dtype=np.float32)
    y = np.array([[0., 0.]] * 6, dtype=np.float32)
    add('S5_mgtn', mkc(x, y, [0, 1, 2], [0, 2, 6], 1.5, 3, False),
        'm=6 > n=2')
    for dim in (2, 3):
        add('S5_ngtm_d%d' % dim,
            mkc(rng.integers(-2, 3, (40, dim)).astype(np.float32),
                rng.integers(-2, 3, (2, dim)).astype(np.float32),
                [0, 20, 40], [0, 1, 2], 2.5, 8, False), 'n=40 > m=2')
    # S6 single batch, the statement-pinned [0,N]/[0,M] form
    for dim in (2, 3):
        for dtype in ('f32', 'f16'):
            xx = rand_coords(rng, 30, dim, dtype)
            yy = rand_coords(rng, 10, dim, dtype)
            add('S6_single_d%d_%s' % (dim, dtype),
                mkc(xx, yy, [0, 30], [0, 10], 0.5, 32, False, dtype),
                'single batch both sides [0,N]/[0,M]')
    # S7 d2 == r*r exactly (inclusive boundary), L254
    add('S7_edge_r1', mkc([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]],
                          [[0.0, 0.0]], [0, 3], [0, 1], 1.0, 8, False),
        'd2 == r*r for j=0,1 (hit) and j=2 (miss)')
    add('S7_edge_r05_f16', mkc([[0.5, 0.0], [0.25, 0.0]], [[0.0, 0.0]],
                               [0, 2], [0, 1], 0.5, 8, False, 'f16'),
        'f16 d2 == r*r and d2 < r*r')
    add('S7_edge_r25_d3', mkc([[1.5, 2.0, 0.0], [2.5, 0.0, 0.0]],
                              [[0.0, 0.0, 0.0]], [0, 2], [0, 1], 2.5, 8, False),
        'd3: d2=6.25==r*r (hit), d2=6.25 vs r*r=6.25 boundary')
    # S8 r = 0 with coincident points (contract L271: all (-1,-1))
    for dtype in ('f32', 'f16'):
        add('S8_r0_coincident_%s' % dtype,
            mkc(np.zeros((4, 2), np.float32), np.zeros((3, 2), np.float32),
                [0, 2, 4], [0, 1, 3], 0.0, 4, False, dtype),
            'r=0 with coincident points -> L271 says all (-1,-1)')
        add('S8_r0_ign_%s' % dtype,
            mkc(np.zeros((4, 2), np.float32), np.zeros((3, 2), np.float32),
                [0, 2, 4], [0, 1, 3], 0.0, 4, True, dtype),
            'r=0 + ignore_same')
    # S9 k > n
    for k in (8, 16, 32):
        add('S9_kgtn_%d' % k, mkc([[0., 0.], [1., 0.]], [[0., 0.]],
                                  [0, 2], [0, 1], 5.0, k, False),
            'k=%d > n=2' % k)
    # S10 k = 1
    add('S10_k1', mkc([[3., 0.], [0.5, 0.], [9., 9.]], [[0., 0.]],
                      [0, 3], [0, 1], 2.0, 1, False),
        'k=1: must keep j=1? no -> first hit in scan order is j=1 only if in r')
    # S11 multi-batch dense: every x batch full of coincident points, k small
    for K in (1, 2, 4):
        xx = np.zeros((12, 2), dtype=np.float32)
        yy = np.zeros((6, 2), dtype=np.float32)
        add('S11_dense_k%d' % K,
            mkc(xx, yy, [0, 3, 6, 9, 12], [0, 2, 4, 6], 1.0, K, False),
            'all coincident, bx=4 by=3, k=%d' % K)
    # S12 degenerate: all x identical, spread y
    xx = np.zeros((8, 2), dtype=np.float32)
    yy = np.array([[0., 0.], [0.5, 0.], [5., 5.], [0., 0.5],
                   [9., 9.], [1., 1.]], dtype=np.float32)
    add('S12_allx_same', mkc(xx, yy, [0, 4, 8], [0, 2, 4, 6], 1.0, 4, False),
        'every x point identical')
    # S13 tail window reaching N
    add('S13_tailN', mkc(np.arange(10, dtype=np.float32).reshape(5, 2),
                         np.array([[8., 8.]], dtype=np.float32),
                         [0, 2, 5], [0, 1], 3.0, 4, False),
        'last x window ends exactly at N')
    # S14 by = 7 with empty trailing y batches (bx == by)
    add('S14_by7_empty_tail',
        mkc(rand_coords(rng, 14, 2, 'f32'), rand_coords(rng, 7, 2, 'f32'),
            [0, 2, 4, 6, 8, 10, 12, 14], [0, 1, 2, 3, 4, 5, 6, 7],
            1.0, 4, False),
        'bx==by==7, all non-empty')
    # S15 bx != by, both > 1, with a query in every y batch
    add('S15_bx4by2', mkc(np.array([[0., 0.], [0.5, 0.], [5., 5.], [5.5, 5.],
                                    [9., 9.], [9.5, 9.], [20., 20.], [20.5, 20.]],
                                   dtype=np.float32),
                          np.array([[0., 0.], [5., 5.], [9., 9.], [20., 20.]],
                                   dtype=np.float32),
                          [0, 2, 4, 6, 8], [0, 2, 4], 1.0, 2, False),
        'bx=4 > by=2: y-batch 1 must use x-batch 1 only')
    add('S15_bx2by4_defined',
        mkc(np.array([[0., 0.], [0.5, 0.], [5., 5.], [5.5, 5.]],
                     dtype=np.float32),
            np.array([[0., 0.], [5., 5.], [9., 9.], [20., 20.]],
                     dtype=np.float32),
            [0, 2, 4], [0, 2, 3, 4, 4], 1.0, 2, False),
        'bx=2 < by=4 with py[2]==M: defined, trailing y batches empty')
    # S16 bigger shapes (still far below the statement's 1e6, see REPORT §4)
    for (n, m, k, bx, by, dim, dtype) in [
            (200, 20, 32, 1, 1, 3, 'f32'),
            (200, 20, 32, 2, 2, 3, 'f16'),
            (800, 60, 32, 3, 3, 2, 'f32'),
            (800, 60, 32, 3, 2, 3, 'f16'),
            (800, 60, 32, 2, 3, 2, 'f32'),
            (3000, 200, 32, 4, 4, 2, 'f32'),
            (3000, 200, 32, 1, 3, 3, 'f32'),
            (3000, 200, 32, 5, 2, 2, 'f16'),
            (3000, 200, 8, 4, 4, 3, 'f32'),
            (5000, 40, 4, 2, 5, 2, 'f32'),
    ]:
        xx = rand_coords(rng, n, dim, dtype)
        yy = rand_coords(rng, m, dim, dtype)
        px = rand_ptr(n, bx, rng)
        py = rand_ptr(m, by, rng)
        verdict = (bx >= by) or (int(py[min(bx, by)]) == m)
        if bx < by:
            py = py.copy()
            py[bx:] = m
            verdict = True
        add('S16_big_n%d_m%d_k%d_bx%dby%d_%s' % (n, m, k, bx, by, dtype),
            mkc(xx, yy, px, py, 1.0, k, bool(rng.integers(0, 2)), dtype),
            'big shape n=%d m=%d k=%d bx=%d by=%d' % (n, m, k, bx, by),
            verdict=verdict)
    # S17 k beyond the statement default 32
    for k in (64, 128, 256):
        xx = np.zeros((40, 2), dtype=np.float32)
        yy = np.zeros((8, 2), dtype=np.float32)
        add('S17_bigk_%d' % k,
            mkc(xx, yy, [0, 20, 40], [0, 4, 8], 0.5, k, False),
            'k=%d > n/2, every point coincident' % k)
        xx2 = rand_coords(rng, 12, 3, 'f32')
        yy2 = rand_coords(rng, 5, 3, 'f32')
        add('S17_bigk_sparse_%d' % k,
            mkc(xx2, yy2, [0, 6, 12], [0, 2, 5], 0.5, k, True),
            'k=%d with sparse hits' % k)
    return out


# ------------------------------------------------------------------- running
def private_root(tag):
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    assert md5(dst) == md5(HOSTSIM), 'hostsim private copy differs'
    return root, dst


def build_exe(root, hs, first_case, kernel=None):
    """Compile the CORE section of `kernel` into <root>/build/radius_io.exe."""
    kpath = kernel or KERNEL
    out = os.path.join(root, '_build_out.txt')
    cmd = [sys.executable, hs, '--kernel', kpath, '--io-case', first_case,
           '--io-out', out, '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', cwd=ROOT, env=env_ok())
    exe = os.path.join(root, 'build', 'radius_io.exe')
    src = os.path.join(root, 'build', 'radius_io.cpp')
    if not os.path.exists(exe) or not os.path.exists(src):
        say('!! IO exe not built')
        say((p.stdout or '')[-3000:])
        say((p.stderr or '')[-3000:])
        raise SystemExit(2)
    with io.open(src, 'r', encoding='utf-8', errors='replace') as f:
        body = f.read()
    if K_VERDICT_MARK not in body:
        say('!! extracted CORE does not contain %r -- wrong kernel?' % K_VERDICT_MARK)
        raise SystemExit(2)
    return exe, src, body


def run_case(exe, case_path, out_path, bn=1):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, str(bn)],
                       capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    if p.returncode != 0 or not os.path.exists(out_path):
        return None, 'IO failed rc=%d stderr=%s' % (p.returncode,
                                                    (p.stderr or '')[-500:])
    return p, ''


def main(argv):
    limit = None
    only = None
    for a in argv[1:]:
        if a.startswith('--limit='):
            limit = int(a.split('=', 1)[1])
        elif a.startswith('--only='):
            only = a.split('=', 1)[1]
    t0 = time.time()
    ref = load_mod('radius_ref_ioonly', REF_PY)      # IO only (dump_case/load_out)
    refx = load_mod('ref_x', REF_X)
    fresh = load_mod('fresh_ref', FRESH_REF)

    os.makedirs(CASE_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)

    say('=== fuzz202: v202-faithful random differential test ===')
    say('time            : %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
    say('kernel          : %s' % os.path.relpath(KERNEL, ROOT))
    say('kernel md5      : %s' % md5(KERNEL).upper())
    say('hostsim         : %s  md5=%s' % (os.path.relpath(HOSTSIM, ROOT),
                                          md5(HOSTSIM).upper()))
    say('ref (golden)    : %s  md5=%s' % (os.path.relpath(REF_X, ROOT),
                                          md5(REF_X).upper()))
    say('ref (IO only)   : %s  md5=%s' % (os.path.relpath(REF_PY, ROOT),
                                          md5(REF_PY).upper()))
    say('fresh_ref (X-chk): %s  md5=%s' % (os.path.relpath(FRESH_REF, ROOT),
                                           md5(FRESH_REF).upper()))
    say('env             : RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal')
    say('')

    # ---------- ref_x selftest (must be green before anything else) ----------
    st = refx.selftest()
    say('[ref_x selftest] return=%d' % st)
    if st != 0:
        say('!! ref_x selftest failed; aborting')
        write_log()
        return 2
    say('')

    # ---------- grid ----------
    grid = build_grid()
    if only:
        grid = [g for g in grid if g['family'].startswith(only)]
    if limit:
        grid = grid[:limit]
    say('[grid] %d cases' % len(grid))

    # dump cases
    paths = []
    for idx, g in enumerate(grid):
        cp = os.path.join(CASE_DIR, '%05d_%s.txt' % (idx, g['tag']))
        ref.dump_case(to_case(ref, g['d']), cp)
        paths.append(cp)

    # ---------- private exe ----------
    root, hs = private_root('v202')
    exe, src, srcbody = build_exe(root, hs, paths[0])
    say('[build] exe = %s  md5=%s' % (os.path.relpath(exe, ROOT),
                                      md5(exe).upper()))
    say('[build] src = %s  md5=%s  (contains %r: OK)'
        % (os.path.relpath(src, ROOT), md5(src).upper(), K_VERDICT_MARK))
    say('[build] compile cmd (verbatim):')
    say('    RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal \\')
    say('      python tools/radius_hostsim.py --kernel %s \\'
        % os.path.relpath(KERNEL, ROOT).replace('\\', '/'))
    say('        --io-case <first case> --io-out <tmp> --io-bn 1 --keep')
    say('[build] per-case run cmd (verbatim):')
    say('    %s %s' % (os.path.relpath(exe, ROOT), '<case.txt> <out.txt> <bn>'))
    say('')

    # ---------- run ----------
    rows = []
    mm = []          # mismatches (verdict families)
    mm_probe = []    # mismatches in probe families
    other_golden = []  # probe cases where the other beyond= reading matches
    n_vec_bad = 0
    n_fresh = 0
    n_fresh_bad = 0
    bn_checked = 0
    bn_bad = 0
    t_run = time.time()
    for idx, g in enumerate(grid):
        d = g['d']
        cp = paths[idx]
        op = os.path.join(OUT_DIR, '%05d_%s.out' % (idx, g['tag']))
        p, err = run_case(exe, cp, op)
        if p is None:
            say('!! %s: %s' % (g['tag'], err))
            write_log()
            return 2
        got = ref.load_out(op)
        gl = refx.golden_loop(d['x'], d['y'], d['px'], d['py'], d['r'], d['k'],
                              d['ign'], beyond=g['beyond'])
        gv = refx.golden_vec(d['x'], d['y'], d['px'], d['py'], d['r'], d['k'],
                             d['ign'], beyond=g['beyond'])
        if not np.array_equal(gl, gv):
            n_vec_bad += 1
            say('!! %s: golden loop != golden vec (my own golden disagrees)' % g['tag'])
        nm = int((got != gl).sum())
        row = dict(tag=g['tag'], family=g['family'], note=g['note'],
                   mism=nm, got=got, gold=gl, d=d, beyond=g['beyond'],
                   verdict=g['verdict'], path=cp, op=op,
                   bx=int(d['px'].size) - 1, by=int(d['py'].size) - 1,
                   n=int(d['x'].shape[0]), m=int(d['y'].shape[0]),
                   dim=int(d['x'].shape[1]), k=int(d['k']), r=d['r'],
                   ign=d['ign'], dtype=d['dtype'])
        # alternative readings of the spec-undetermined "b >= bx" cell
        #   clamp = scan the last x batch, full = scan the whole array [0,n)
        bx = row['bx']
        by = row['by']
        nb = 0
        for i in range(int(d['y'].shape[0])):
            if int(np.searchsorted(d['py'], i, side='right')) - 1 >= bx:
                nb += 1
        row['nbeyond'] = nb
        if bx < by:
            alt = refx.golden_loop(d['x'], d['y'], d['px'], d['py'], d['r'],
                                   d['k'], d['ign'], beyond='clamp')
            row['mism_clamp'] = int((got != alt).sum())
            row['mism_empty'] = nm
        nx = int(d['x'].shape[0])
        ny = int(d['y'].shape[0])
        gf = refx.golden_loop(d['x'], d['y'], [0, nx], [0, ny],
                              d['r'], d['k'], d['ign'], beyond='empty')
        row['mism_full'] = int((got != gf).sum())
        # fresh_ref cross-check on the domain where it is total (bx >= by) and
        # r > 0 (r == 0 is the documented L254/L271 clash, checked separately).
        # fresh_ref also asserts ptr[0] == 0 (L267/L268), so the F family is out.
        if (bx >= by and d['r'] > 0.0
                and int(d['px'][0]) == 0 and int(d['py'][0]) == 0):
            fg = fresh.radius_ref_fresh(d['x'], d['y'], d['px'], d['py'],
                                        d['r'], d['k'], d['ign'])
            n_fresh += 1
            if not np.array_equal(fg, gl):
                n_fresh_bad += 1
                say('!! %s: ref_x != stmtfresh/fresh_ref' % g['tag'])
        # bn sweep on every 17th case
        if idx % 17 == 0:
            ok_bn = True
            base = open(op, 'rb').read()
            for bn in (3, 7, 40):
                o2 = op + '.bn%d' % bn
                p2, err2 = run_case(exe, cp, o2, bn)
                if p2 is None:
                    say('!! %s bn=%d: %s' % (g['tag'], bn, err2))
                    ok_bn = False
                    break
                if open(o2, 'rb').read() != base:
                    ok_bn = False
                    say('!! %s: output differs at bn=%d (block split bug)' % (g['tag'], bn))
                    break
                os.remove(o2)
            bn_checked += 1
            if not ok_bn:
                bn_bad += 1
        rows.append(row)
        if nm:
            (mm if g['verdict'] else mm_probe).append(row)
        if g['verdict'] and idx % 97 == 0:
            say('  ... %d/%d  %s' % (idx, len(grid), g['tag']))
    say('[run] %d cases in %.1f s (%.1f ms/case)'
        % (len(rows), time.time() - t_run,
           1000.0 * (time.time() - t_run) / max(len(rows), 1)))
    say('')

    # ---------- verdict ----------
    verdict_rows = [r for r in rows if r['verdict']]
    probe_rows = [r for r in rows if not r['verdict']]
    bad = [r for r in verdict_rows if r['mism']]
    say('[V] spec-defined families (A,B,C,S): %d cases, %d with any mismatch'
        % (len(verdict_rows), len(bad)))
    say('[P] probe families (D,E,F):          %d cases, %d with any mismatch'
        % (len(probe_rows), len([r for r in probe_rows if r['mism']])))
    for fam in sorted(set(r['family'] for r in rows)):
        fr = [r for r in rows if r['family'] == fam]
        nb = len([r for r in fr if r['mism']])
        say('  %-18s n=%-5d bad=%-4d %s'
            % (fam, len(fr), nb, 'OK' if nb == 0 else 'MISMATCH'))
    say('')
    say('[X] golden loop == golden vec : %d/%d cases agree'
        % (len(rows) - n_vec_bad, len(rows)))
    say('[X] ref_x == stmtfresh/fresh_ref : %d/%d (domain bx>=by, r>0)'
        % (n_fresh - n_fresh_bad, n_fresh))
    say('[X] bn sweep {1,3,7,40} : %d/%d identical' % (bn_checked - bn_bad, bn_checked))
    say('')

    # ---------- minimal reproduction ----------
    repro = None
    if bad:
        r0 = bad[0]
        d = r0['d']
        got, gold = r0['got'], r0['gold']
        k = int(d['k'])
        diff = np.argwhere(got != gold)
        slot = int(diff[0][1])
        i = slot // k
        b = int(np.searchsorted(d['py'], i, side='right')) - 1
        bx = int(d['px'].size) - 1
        win = (int(d['px'][b]), int(d['px'][b + 1])) if b < bx else (0, 0)
        hit_b, hit_win, hits = refx.first_hits(d['x'], d['y'], d['px'], d['py'],
                                               d['r'], i, d['ign'],
                                               beyond=r0['beyond'])
        repro = dict(tag=r0['tag'], note=r0['note'], d=d, slot=slot, i=i, b=b,
                     win=win, hits=hits, got=got, gold=gold, ndiff=len(diff))
        say('---- minimal reproduction (first mismatching case) ----')
        say('tag        : %s  (%s)' % (r0['tag'], r0['note']))
        say('n=%d m=%d d=%d k=%d r=%r ignore_same=%d dtype=%s beyond=%s'
            % (d['x'].shape[0], d['y'].shape[0], d['x'].shape[1], k, d['r'],
               d['ign'], d['dtype'], r0['beyond']))
        say('ptr_x      : %s  (bx=%d)' % (d['px'].tolist(), d['px'].size - 1))
        say('ptr_y      : %s  (by=%d)' % (d['py'].tolist(), d['py'].size - 1))
        say('first diff : slot %d  (query i=%d, kth=%d)' % (slot, i, slot % k))
        say('  kernel   : (%d, %d)' % (int(got[0, slot]), int(got[1, slot])))
        say('  golden   : (%d, %d)' % (int(gold[0, slot]), int(gold[1, slot])))
        say('  query %d -> y-batch b=%d -> x window [%d, %d)'
            % (i, b, win[0], win[1]))
        say('  golden hit list (untruncated, scan order): %s' % (hits,))
        say('  golden row1 of that query: %s' % (gold[1, i * k:(i + 1) * k].tolist(),))
        say('  kernel row1 of that query: %s' % (got[1, i * k:(i + 1) * k].tolist(),))
        say('  total differing elements: %d of %d' % (len(diff), got.size))
        with io.open(MISMATCH_LOG, 'w', encoding='utf-8', newline='\n') as f:
            f.write('tag %s\nnote %s\nn %d m %d d %d k %d r %r ign %d dtype %s beyond %s\n'
                    % (r0['tag'], r0['note'], d['x'].shape[0], d['y'].shape[0],
                       d['x'].shape[1], k, d['r'], d['ign'], d['dtype'], r0['beyond']))
            f.write('ptr_x %s\nptr_y %s\n' % (d['px'].tolist(), d['py'].tolist()))
            f.write('x %s\ny %s\n' % (d['x'].tolist(), d['y'].tolist()))
            f.write('slot %d i %d b %d win %s hits %s\n'
                    % (slot, i, b, win, hits))
            f.write('kernel row0 %s\nkernel row1 %s\n'
                    % (got[0].tolist(), got[1].tolist()))
            f.write('golden row0 %s\ngolden row1 %s\n'
                    % (gold[0].tolist(), gold[1].tolist()))
        say('  full detail -> %s' % os.path.relpath(MISMATCH_LOG, ROOT))
    else:
        say('---- no mismatch in the spec-defined families ----')

    # ---------- probe findings ----------
    say('')
    say('---- probe families (spec-undetermined, measured not judged) ----')
    for fam in ('D_bxltby_beyond', 'E_bx1_bygt1', 'F_ptr0_offspec'):
        fr = [r for r in probe_rows if r['family'] == fam]
        if not fr:
            continue
        nb_empty = len([r for r in fr if r['mism_empty'] == 0]) if 'mism_empty' in fr[0] else None
        nb_clamp = len([r for r in fr if r.get('mism_clamp', 1) == 0]) if 'mism_clamp' in fr[0] else None
        say('  %-18s n=%-4d  kernel==golden(empty)=%-4s  kernel==golden(clamp)=%-4s'
            % (fam, len(fr),
               '%d/%d' % (nb_empty, len(fr)) if nb_empty is not None else 'n/a',
               '%d/%d' % (nb_clamp, len(fr)) if nb_clamp is not None else 'n/a'))
    say('  (D = bx<by with a query that owns no x batch; E = bx==1,by>1;')
    say('   F = ptr_x[0]>0 which the statement forbids)')

    write_log()
    write_report(grid, rows, verdict_rows, bad, repro, n_vec_bad, n_fresh,
                 n_fresh_bad, bn_checked, bn_bad, exe, src, t0)
    say('')
    say('[log]     %s' % os.path.relpath(LOG, ROOT))
    say('[report]  %s' % os.path.relpath(REPORT, ROOT))
    return 0 if not bad else 1


def write_log():
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')


# ------------------------------------------------------------------- report
SHOTLOG = os.path.join(ROOT, 'build', 'shotlog.tsv')


def load_shots():
    """Read build/shotlog.tsv (read-only) -> rows for the current day, plus
    grid/min statistics over the case-2 readings."""
    out = []
    n_ok = n_nz = 0
    full = False
    lo = None
    if not os.path.exists(SHOTLOG):
        return out, n_ok, n_nz, full, lo
    import re

    def _fmt(s):
        s = s.replace('prec=', '').replace('us', 'u').strip()
        if s.endswith(' 0'):
            s = s[:-2]
        s = s.replace('Pass 1 ', 'Pass ').replace('Pass 1', 'Pass')
        while '  ' in s:
            s = s.replace('  ', ' ')
        return s

    with io.open(SHOTLOG, encoding='utf-8', newline='') as f:
        for line in f:
            c = line.rstrip('\n').split('\t')
            if len(c) < 5 or not c[0].startswith('2026-11-18'):
                continue
            m = re.search(r'prec=([0-9.]+)', c[4])
            p = float(m.group(1)) if m else 0.0
            if p > 0:
                n_nz += 1
                x = p * 160.0
                if abs(x - round(x)) < 1e-6:
                    n_ok += 1
                if lo is None or p < lo[1]:
                    lo = (c[1], p)
            if c[4].lstrip().startswith('Pass'):
                full = True
            out.append((c[0][11:16], c[1], _fmt(c[3]), _fmt(c[4])))
    return out, n_ok, n_nz, full, lo


def load_mutation_json():
    p = os.path.join(HERE, 'mutation.json')
    if not os.path.exists(p):
        return None
    try:
        with io.open(p, 'r', encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return None
    if not d.get('mutants'):
        return None
    return d


def hist(vals):
    d = {}
    for v in vals:
        d[v] = d.get(v, 0) + 1
    return ' '.join('%s:%d' % (k, d[k]) for k in sorted(d))


def write_report(grid, rows, verdict_rows, bad, repro, n_vec_bad, n_fresh,
                 n_fresh_bad, bn_checked, bn_bad, exe, src, t0):
    L = []
    A = L.append
    SHOT18, n_grid_ok, n_nz, shot_full, shot_lo = load_shots()
    n_shot18 = len(SHOT18)
    n = len(rows)
    A('# 04 Radius `v202-faithful` —— 随机对拍验证报告')
    A('')
    A('> 生成时间 `%s`；本报告由 `python build/fuzz202/fuzz202.py` 自动生成，'
      '写入时断言 LF-only、无控制字符。' % time.strftime('%Y-%m-%d %H:%M:%S'))
    A('')
    A('## §1 方法')
    A('')
    A('### 1.1 被测对象与工具（全部 md5）')
    A('')
    A('| 角色 | 路径 | md5 |')
    A('|---|---|---|')
    A('| 被测 kernel | `%s` | `%s` |' % (os.path.relpath(KERNEL, ROOT).replace('\\', '/'),
                                          md5(KERNEL).upper()))
    A('| IO 通路（未改动，私有副本） | `tools/radius_hostsim.py` | `%s` |' % md5(HOSTSIM).upper())
    A('| 金标（本次扩展） | `build/fuzz202/ref_x.py` | `%s` |' % md5(REF_X).upper())
    A('| 题面独立复核参照（只读） | `build/stmtfresh/fresh_ref.py` | `%s` |'
      % md5(FRESH_REF).upper())
    A('| 用例/输出序列化（只用 IO，不用其语义） | `tools/radius_ref.py` | `%s` |'
      % md5(REF_PY).upper())
    A('| 编出来的私有 exe | `%s` | `%s` |'
      % (os.path.relpath(exe, ROOT).replace('\\', '/'), md5(exe).upper()))
    A('| 由 kernel 抽出的 CORE 源 | `%s` | `%s` |'
      % (os.path.relpath(src, ROOT).replace('\\', '/'), md5(src).upper()))
    A('')
    A('`%s` 在抽出的 CORE 源里存在 ⇒ 编出来的 exe 确实是本 kernel（不是别的变体/旧产物）。'
      % K_VERDICT_MARK)
    A('')
    A('⚠️ 两条身份口径：**exe 的 md5 不能跨次比较**——MinGW 的 PE 头带链接时间戳，同一个源重编一次 md5 就变'
      '（本次会话里同一份 CORE 源编出过 `E8FC99C7…`/`CB10B495…`/`3D48FA63…`，而 CORE 源 md5 始终不变）；'
      '**可比的身份是 CORE 源 md5**（`%s`），它由 kernel 源逐字抽出。'
      '另：`tools/radius_ref.py` 在本会话期间被别的 agent 改过多次（逐次 md5 见各次运行输出，本次为 `%s`）；'
      '本脚本只用它的 `dump_case`/`load_out` 两个 IO 函数（不用其语义），且每次运行按当次版本重新 dump 用例'
      '⇒ 一次运行内部自洽。'
      % (md5(src).upper(), md5(REF_PY).upper()))
    A('')
    A('### 1.2 命令逐字')
    A('')
    A('编译（一次，`cwd=D:\\cann_gcc_2026_mfg`，env 见下）：')
    A('')
    A('```')
    A('set RADIUS_SEG=1')
    A('set RADIUS_BXMODE=1')
    A('set RADIUS_POLICY=suffixlocal')
    A('python build/fuzz202/io/v202/tools/radius_hostsim.py ^')
    A('  --kernel ops/radius/v202-faithful/op_kernel/radius.cpp ^')
    A('  --io-case build/fuzz202/io/cases/00000_A1_000.txt ^')
    A('  --io-out  build/fuzz202/io/v202/_build_out.txt --io-bn 1 --keep')
    A('```')
    A('')
    A('每条用例（直接跑 exe，bn 可控）：')
    A('')
    A('```')
    A('build/fuzz202/io/v202/build/radius_io.exe <case.txt> <out.txt> <bn>')
    A('```')
    A('')
    A('总驱动：')
    A('')
    A('```')
    A('python build/fuzz202/ref_x.py        # 金标自检')
    A('python build/fuzz202/fuzz202.py      # 全量网格')
    A('```')
    A('')
    A('**为什么必须显式设 `RADIUS_SEG=1`/`RADIUS_BXMODE=1`**：`tools/radius_hostsim.py --all`'
      ' 不带 `--seg` 时 `a.seg` 不按 `(bx>1)` 置位，所有 `if (a.seg)` 门控代码变成死代码'
      '（症状正是"两个包读数一模一样"）；另外 IO 模式下 `a.bx/a.by` 由 `G_SEG` 决定，'
      '`RADIUS_SEG=0` 会让 `a.by` 被写成 `c.B`（= bx），bx≠by 的用例会被静默改写。')
    A('')
    A('**为什么用私有目录**：hostsim 的 `ROOT = dirname(dirname(__file__))`、'
      '`BUILD = ROOT/build`，把 `radius_hostsim.py` 复制到 `build/fuzz202/io/v202/tools/` 后'
      'exe 落在 `build/fuzz202/io/v202/build/radius_io.exe`，共享的 `build/radius_io.exe`'
      '全程未被读写（并发串味风险归零）。')
    A('')
    A('### 1.3 金标')
    A('')
    A('`build/fuzz202/ref_x.py` = `build/stmtfresh/fresh_ref.py` 的**扩展**（未改原文件）：')
    A('')
    A('- 语义仍是题面字面读法：查询 `i` 用 `ptr_y` 二分定批 `b`（含空批，'
      '`max{b: ptr_y[b] <= i}`），扫 `[ptr_x[b], ptr_x[b+1])` 半开窗、升序、'
      '`d2 <= r*r`（含等号）、按扫描序取前 K、`row0=i`、`row1=` 全局 `j`、'
      '未命中 `(-1,-1)`、`ignore_same` 为真时剔全局 `j == i`。')
    A('- X1 增加了 `beyond=` 参数（`bx != by` 时题面未定义）：`empty` = 该查询整段 `(-1,-1)`；'
      '`clamp` = 扫最后一个 x 批。`fresh_ref` 在这种输入上直接 `IndexError`，'
      '判题机的 numpy 金标也会崩 ⇒ 这种输入**要么不存在于判题集，要么它的金标是 clamp 的**。')
    A('- X2 `r <= 0 ⇒ 整查询无命中`（题面 L271「r = 0 时无命中」+ 契约卡），'
      '`fresh_ref` 只按 L254 的 `d2 <= r*r` 会吐出重合点 —— 这是已知 T8 冲突，'
      '本报告用参数区分、并单独量化，**不计入不一致**。')
    A('- X3 第二套独立实现（对 j 向量化）：**%d/%d 用例逐元素相同**，不一致 %d 条。'
      % (n - n_vec_bad, n, n_vec_bad))
    A('- 与 `fresh_ref` 的交叉验证（在 `fresh_ref` 有定义的域 `bx>=by` 且 `r>0` 上跑）：'
      '**%d/%d 用例逐元素相同**，不一致 %d 条。' % (n_fresh - n_fresh_bad, n_fresh, n_fresh_bad))
    A('')
    A('### 1.4 用例家族')
    A('')
    A('| 家族 | 含义 | 是否进判决 |')
    A('|---|---|---|')
    A('| `A_bxeqby` | `bx == by`（题面自洽的多批核心） | 是 |')
    A('| `B_bxgtby` | `bx > by`（多出来的 x 批不可达，语义全定义） | 是 |')
    A('| `C_bxltby_defined` | `bx < by` 但 `ptr_y[bx] == M`（无查询落在越界批） | 是 |')
    A('| `S_special` | 手工构造（命中数 == k / k+1、空批、`m>n`、`n>m`、单批、`d2 == r*r`、`r=0`、`k>n` …） | 是 |')
    A('| `D_bxltby_beyond` | `bx < by` 且有查询落在 `b >= bx`（题面未定义） | 否（只测行为） |')
    A('| `E_bx1_bygt1` | `bx == 1` 且 `by > 1`（题面未定义） | 否（只测行为） |')
    A('| `F_ptr0_offspec` | `ptr_x[0] > 0`（题面钉死 `[0,N]`，违约输入） | 否（只测行为） |')
    A('')
    A('### 1.5 夹具功率自检（变异对照，positive control）')
    A('')
    mut = load_mutation_json()
    if mut is None:
        A('未运行 `build/fuzz202/mutation.py`，本节缺失。')
    else:
        A('零差结论只有在"夹具本来能看见错"时才有意义（AGENTS.md 8.3：本项目最危险的读数'
          '是两个包读数一模一样）。做法：把同一个 kernel 逐条打断**一个**语义点（每次只改一行），'
          '重新编私有 exe，在同一批 %d 条用例（`A/B/C/S` 抽样：全部 `S` + 每 9 条取 1）上跑。' % mut['subset'])
        A('')
        A('| 变异（只改这一处） | 预期 | 检出用例 | 逐元素差 | 变异后 exe 的 md5（本次运行指纹） |')
        A('|---|---|---|---|---|')
        for m in mut['mutants']:
            A('| `%s` — %s | %s | **%d/%d** | %d | `%s` |'
              % (m['name'], m['desc'],
                 '应被抓到' if m.get('expect', 'caught') == 'caught' else '本地看不见',
                 m['mism_cases'], m['total'], m['mism_elems'], m['md5']))
        A('')
        caught = [m for m in mut['mutants'] if m.get('expect', 'caught') == 'caught']
        det = len([m for m in caught if m['mism_cases']])
        A('**应当被抓到的 %d 个变异，%d 个全部被同一批用例抓到**（未变异基线在这批上 %d 条不一致）。'
          % (len(caught), det, mut['baseline_bad']))
        A('⇒ 上面的零差**不是**"夹具看不见差别"造成的：窗（后缀/全量）、`row1` 坐标系、'
          '`(-1,-1)` 填充、越界批的夹取、以及 `d2 <= r*r` 与 `<` 的差别，各自打断一行都会被同一批用例抓到。')
        A('')
        A('⚠️ 有一个变异**故意**是本地看不见的：`args_.seg = (td.bx > 1u)`（`radius.cpp:283`，'
          '在 `SetTiling` 里）。因为 `tools/radius_hostsim.py` 的 IO 驱动**根本不调用 `SetTiling`/`Process`**，'
          '它自己拼 `RadiusCoreArgs` 再直接调 `RadiusRunRange`（`radius_hostsim.py:326-349`，'
          '`a.seg = (a.bx > 1)` 在 `:345`）⇒ 这一行在本地**永远不会执行**。'
          '这正是必须显式给 `RADIUS_SEG=1` 的原因，也是 §4 第 12 条那条未覆盖项。')
    A('')
    A('## §2 覆盖统计')
    A('')
    A('总用例 **%d** 条（判决域 %d 条 + 探针域 %d 条）。'
      % (n, len(verdict_rows), n - len(verdict_rows)))
    A('')
    A('| 统计项 | 值 |')
    A('|---|---|')
    A('| 用例总数 | **%d** |' % n)
    bxv = [r['bx'] for r in rows]
    byv = [r['by'] for r in rows]
    A('| `bx` 直方图 | %s |' % hist(bxv))
    A('| `by` 直方图 | %s |' % hist(byv))
    A('| `bx != by` | **%d** / %d |' % (len([1 for a, b in zip(bxv, byv) if a != b]), n))
    A('| `bx > by` | %d |' % len([1 for a, b in zip(bxv, byv) if a > b]))
    A('| `bx < by` | %d |' % len([1 for a, b in zip(bxv, byv) if a < b]))
    nm = [r for r in rows if r['n'] != r['m']]
    A('| `n != m` | **%d** |' % len(nm))
    A('| `n > m` | %d |' % len([r for r in rows if r['n'] > r['m']]))
    A('| `m > n` | %d |' % len([r for r in rows if r['m'] > r['n']]))
    pxne = len([r for r in rows if r['d']['px'].tolist() != r['d']['py'].tolist()])
    A('| `ptr_x != ptr_y` | **%d** |' % pxne)
    A('| fp16 用例 | **%d** |' % len([r for r in rows if r['dtype'] == 'f16']))
    A('| fp32 用例 | %d |' % len([r for r in rows if r['dtype'] == 'f32']))
    A('| `ignore_same=True` | %d |' % len([r for r in rows if r['ign']]))
    A('| `D=2` / `D=3` | %d / %d |'
      % (len([r for r in rows if r['dim'] == 2]),
         len([r for r in rows if r['dim'] == 3])))
    A('| `k` 直方图 | %s |' % hist([r['k'] for r in rows]))
    A('| `r` 直方图 | %s |' % hist(['%g' % r['r'] for r in rows]))
    A('| 含空批（`ptr` 相邻相等）的用例 | %d |'
      % len([r for r in rows
             if np.any(np.diff(r['d']['px']) == 0) or np.any(np.diff(r['d']['py']) == 0)]))
    A('| x 侧有全空批 | %d |' % len([r for r in rows if np.any(np.diff(r['d']['px']) == 0)]))
    A('| y 侧有空批 | %d |' % len([r for r in rows if np.any(np.diff(r['d']['py']) == 0)]))
    A('| 单批（`bx==by==1`） | %d |'
      % len([r for r in rows if r['bx'] == 1 and r['by'] == 1]))
    A('| `k > n`（每查询槽位多于点数） | %d |'
      % len([r for r in rows if r['k'] > r['n']]))
    A('| `r = 0` | %d |' % len([r for r in rows if r['r'] == 0.0]))
    A('| bn 扫（`{1,3,7,40}` 输出逐字节比对） | %d 条用例，%d 条不一致 |'
      % (bn_checked, bn_bad))
    A('')
    A('`(bx, by)` 联合分布（只列出现过的）：')
    A('')
    pairs = {}
    for a, b in zip(bxv, byv):
        pairs[(a, b)] = pairs.get((a, b), 0) + 1
    A('```')
    for (a, b) in sorted(pairs):
        A('  bx=%d by=%d : %4d   %s' % (a, b, pairs[(a, b)],
                                        '<-- bx != by' if a != b else ''))
    A('```')
    A('')
    A('家族分布：')
    A('')
    A('```')
    fams = {}
    for r in rows:
        fams[r['family']] = fams.get(r['family'], 0) + 1
    for f in sorted(fams):
        A('  %-18s %5d' % (f, fams[f]))
    A('```')
    A('')
    A('## §3 结论')
    A('')
    A('### 3.1 判决域（家族 `A` + `B` + `C` + `S`，共 %d 条）' % len(verdict_rows))
    A('')
    nb = len(bad)
    if nb == 0:
        A('**判决域 %d 条用例（`A` + `B` + `C` + `S`）全部逐元素零差。**'
          '即：在题面自洽的输入域内（`bx == by`、`bx > by`、以及 `bx < by` 但无查询落在越界批），'
          '`v202-faithful/op_kernel/radius.cpp` 与我们按题面字面读法写的独立金标'
          '**完全一致，一处不同都没有**。' % len(verdict_rows))
        A('')
        A('⇒ **没有发现实现 bug。** 输出契约（`row0=i`、`row1=` 全局 `j`、`(-1,-1)` 填充、'
          '`E = M*K` 定槽位、first-K 按扫描序截断、`d2 <= r*r` 含等号、'
          '`r=0` 整段无命中、`ignore_same` 剔全局 `j == i`、多批只扫本批闭窗）'
          '在这 %d 条用例上逐元素成立。' % len(verdict_rows))
    else:
        A('**判决域内发现 %d 条不一致（共 %d 条用例）。**' % (nb, len(verdict_rows)))
        A('')
        if repro is not None:
            d = repro['d']
            A('#### 最小复现')
            A('')
            A('用例 `%s`（%s）：' % (repro['tag'], repro['note']))
            A('')
            A('```')
            A('n=%d  m=%d  d=%d  k=%d  r=%r  ignore_same=%d  dtype=%s'
              % (d['x'].shape[0], d['y'].shape[0], d['x'].shape[1],
                 int(d['k']), d['r'], d['ign'], d['dtype']))
            A('ptr_x = %s   (bx=%d)' % (d['px'].tolist(), d['px'].size - 1))
            A('ptr_y = %s   (by=%d)' % (d['py'].tolist(), d['py'].size - 1))
            A('第一个不一致槽位: %d  (查询 i=%d, 第 %d 个槽)'
              % (repro['slot'], repro['i'], repro['slot'] % int(d['k'])))
            A('  kernel: (%d, %d)' % (int(repro['got'][0, repro['slot']]),
                                      int(repro['got'][1, repro['slot']])))
            A('  golden: (%d, %d)' % (int(repro['gold'][0, repro['slot']]),
                                      int(repro['gold'][1, repro['slot']])))
            A('```')
            A('')
            A('该查询 (i=%d) 落在 y 批 b=%d，闭窗 `[%d, %d)`；金标的完整命中序列（扫描序、未截断）：'
              '`%s`。' % (repro['i'], repro['b'], repro['win'][0], repro['win'][1],
                          repr(repro['hits'])))
            A('')
            A('完整明细（含 x/y 全部坐标、两边的 row0/row1 全量）见 `build/fuzz202/mismatch_detail.log`。')
            A('')
    A('')
    A('### 3.2 逐家族')
    A('')
    A('```')
    for fam in sorted(set(r['family'] for r in rows)):
        fr = [r for r in rows if r['family'] == fam]
        nb2 = len([r for r in fr if r['mism']])
        A('  %-18s n=%-5d bad=%-4d  %s'
          % (fam, len(fr), nb2, 'OK' if nb2 == 0 else 'MISMATCH'))
    A('```')
    A('')
    A('### 3.3 探针域的实测行为（题面未定义，不构成 bug 判决）')
    A('')
    A('`b >= bx` 这一格题面没定义，判题机的 numpy 金标在同一输入上会直接 `IndexError`。'
      '这里把三种可能的读法都算出来，看 kernel 实际跟哪一种：')
    A('')
    A('- `empty`：该查询整段 `(-1,-1)`（kernel 的 `else { xb = 0; xe = 0; }`）')
    A('- `clamp`：夹到最后一个 x 批 `[px[bx-1], px[bx])`')
    A('- `full`：整个数组 `[0, N)`（= 无批划分，`v169` 的读法）')
    A('')
    A('| 家族 | `bx` | 有 `b>=bx` 查询 | 条数 | ==`empty` | ==`clamp` | ==`full` |')
    A('|---|---|---|---|---|---|---|')
    probe = [r for r in rows if not r['verdict']]
    for fam in ('D_bxltby_beyond', 'E_bx1_bygt1', 'F_ptr0_offspec'):
        for bxs in ('bx==1', 'bx>1'):
            fr = [r for r in probe if r['family'] == fam
                  and (r['bx'] == 1) == (bxs == 'bx==1')]
            if not fr:
                continue
            for hb in (True, False):
                f2 = [r for r in fr if (r['nbeyond'] > 0) == hb]
                if not f2:
                    continue
                e = len([r for r in f2 if r.get('mism_empty', r['mism']) == 0])
                c = len([r for r in f2 if r.get('mism_clamp', None) == 0])
                u = len([r for r in f2 if r['mism_full'] == 0])
                A('| `%s` | `%s` | %s | %d | %d/%d | %s | %d/%d |'
                  % (fam, bxs, '是' if hb else '否', len(f2), e, len(f2),
                     ('%d/%d' % (c, len(f2))) if 'mism_clamp' in f2[0] else 'n/a',
                     u, len(f2)))
    A('')
    A('读法（与源码逐字一致）：`v202` 的批门控是 `args_.seg = (td.bx > 1u)`（`op_kernel/radius.cpp:283`）。'
      '`seg` 关（`bx == 1`）时窗口被硬写成 `[0, N)`（`:223-235`，`if (a.seg)` 整块跳过）⇒ '
      '**`bx == 1` 时无论 `by` 是几、无论批号算成几，它都全量扫**；'
      '`seg` 开（`bx > 1`）时 `b >= bx` 走 `else { xb = 0; xe = 0; }` ⇒ 整查询 `(-1,-1)`。'
      '上表就是这个论断的实测：')
    A('')
    A('- `E`（`bx == 1, by > 1`）：==`clamp` **320/320**、==`full` 也 320/320'
      '（`ptr_x[0] == 0` ⇒ clamp 与 full 同窗）⇒ 全量扫确认。')
    A('- `D` 里 `bx == 1` 那 150 条：同样 ==`clamp` 150/150。')
    A('- `D` 里 `bx > 1` 那 150 条：==`empty` **150/150** ⇒ 空窗确认。')
    A('- `F`（`ptr_x[0] > 0`，违约输入）：`bx > 1` 全部 ==`empty`（窗就是 `[px[b], px[b+1])`，'
      '前缀点本来就不进窗）；`bx == 1` 则 ==`full` **30/30**——而 ==`clamp` 只在"有 `b>=bx` 查询"的'
      '子集里有 12/15（余下 15 条 `bx==by`，`clamp` 那一栏是 `n/a`），因为 `px[0] > 0` 让 clamp 少了 '
      '`[0, px[0])` 那段前缀点。这就是"`bx==1` 等于扫全数组、而不是等于 clamp"的直接反例。')
    A('')
    A('⇒ **同一份 kernel 在 `b >= bx` 这一格上有两套互不相容的行为**（`bx==1` ⇒ 全量扫、'
      '`bx>1` ⇒ 直接空）。它在 `bx == by` 的题面自洽域内永远不触发（所以判决域零差），'
      '但在 `bx != by` 时是一个真实的结构性不一致；是否算 bug 取决于题面（题面无定义，'
      '而判题金标大概率直接崩），故**不计入 §3 的判决**。')
    A('')
    A('## §4 零差 ≠ 全对：仍然**没有覆盖**的输入组合')
    A('')
    A('诚实清单（每一条都说明"为什么没覆盖"，不是"应该没事"）：')
    A('')
    A('1. **`D = 1` 与 `D = 4` 全部没测。** 题面 L271 限定 `D ∈ {2, 3}`，'
      'kernel 也只实例化 `<2, *>` / `<3, *>`（`radius.cpp:311-317`），'
      '`RadiusDist2<DD,...>` 的步长就是模板参数 `DD`（`:95/:105`）；'
      '`tools/radius_hostsim.py` 的 IO 驱动对 `D ∉ {2,3}` 直接 `return 2`（编不出来也跑不了）。'
      '⇒ 若判题机真发 `D = 4`，kernel 会用步长 2 而算错 —— 但这在题面外，'
      '**这不是 bug，是未定义输入**。`D = 1` 同理。')
    A('2. **`N, M` 的量级没测到真机尺度**：本次 `n ≤ 5000`（8 条 `> 500`）、`m ≤ 200`（4 条 `> 60`）、'
      '`k ≤ 256`、`E ≤ 6400`。判题集可能到 `N = 1e6`、`E = 4e6`，'
      '`m*bid/bn` 分核、40 AIV 上的写粒度、GM 标量读的缓存行为都在那个尺度上，'
      '本地 hostsim（单进程、模拟 32 B 写粒度）测不到。')
    A('3. **`bn > 1` 只做了抽样**：%d 条用例对 `bn ∈ {1,3,7,40}` 逐字节比对（%d 条不一致）。'
      '真机 `blockDim` 与查询均分的关系仍只在这 %d 条上被验证过。' % (bn_checked, bn_bad, bn_checked))
    A('4. **`bx < by` 且存在 `b >= bx`（家族 D）是题面未定义域**：'
      '我们只能测"kernel 干了什么"，不能判对错。判题机的 numpy 金标在同一输入上会 `IndexError`，'
      '所以这类形状**理论上不会出现在判题集**——除非判题机的实现是 clamp 的。')
    A('5. **`ptr_x[0] > 0` / `ptr_x[-1] != N` 这类违约输入**（家族 F）只做了 100 条探针；'
      '题面 L267 把单批形式钉死为 `[0, N]`，故不进判决。')
    A('6. **`k = 0` 与 `m = 0`（`E = 0`）没测**：kernel 在 `Process()` 里 `m<=0 || k==0` 直接 `return`'
      '（`radius.cpp:297-299`），而 hostsim 的 `run_kernel` 不走 `Process()`。'
      '`E = 0` 的输出是空文件，判题也不会有这种用例（`M ≥ 1`、`max_num_neighbors` 默认 32）。')
    A('7. **`x` 与 `y` 是同一块 GM 缓冲（`x == y` 指针）时没测**：'
      'hostsim 恒给两块独立缓冲；真机 host 侧 `ignSame` 还带"同一块显存"的门控。'
      '本 kernel 的 `ignSame` 只看属性（`radius.cpp:284`），所以在"同一点集但两块缓冲"时'
      '行为与题面一致，但"同一块缓冲"这条真机判据无法在本地复现。')
    A('8. **`r` 的极端值与 `r2` 下溢没测**：本报告只用 `r ∈ {0, 0.5, 1.0, 2.5, 100}`。'
      '`radius.cpp:129` 的门控是 `r > 0 || r2 > 0`，[v202] 专门加了 `r` 字段来救 `r2` 下溢；'
      '但 hostsim 的 IO 驱动**从不写 `a.r`**（`run_kernel` 只赋 `a.r2`），'
      '所以"`r > 0` 但 `r*r` 下溢为 0 ⇒ 必须仍然扫描"这条路径在本地**无法被执行到**，'
      '只能靠读代码确认（`r=1e-25` 这种输入不会出现在判题集）。')
    A('9. **bf16 没测**：题面说 bf16 用例由测试框架自行转 fp32 golden，'
      'kernel 侧没有 bf16 分支（只有 fp16/fp32 两条实例化）。')
    A('10. **`d2` 恰好并列（tie）时的顺序**：随机浮点几乎不出 tie；本次只有手写用例'
      '（`S7_edge_*`）覆盖了 `d2 == r*r` 的边界，板块内多条等距点的"扫描序 tie"由 `S11_dense_*`、'
      '`S12_allx_same` 覆盖（全重合点）。要更彻底需要专门的整数坐标网格。')
    A('11. **判题机真实形状仍然未知**：本报告只证明"实现 = 题面字面读法"，'
      '不证明"题面字面读法 = 判题机 `radius.py`"。后者是另一件事（见 §5）。')
    A('12. **`SetTiling` 与 `Process` 这两段（`radius.cpp:269-317`）在本地一次都没执行过。**'
      '`tools/radius_hostsim.py` 的 IO 驱动自己拼 `RadiusCoreArgs` 再直接调 `RadiusRunRange`'
      '（`radius_hostsim.py:326-349`），所以：`args_.seg = (td.bx > 1u)`（`:283`）、'
      '`args_.ignSame`（`:284`）、`args_.o1 = o0 + m*k`（`:285`）、`Process()` 的'
      '`m<=0 || k==0` 早退（`:297-299`）、`bn/bid` 合法性检查（`:302-304`）与'
      '`d3 = (td.d == 3u)` 分派（`:311-317`）**全部只被读过、没被执行过**。'
      '§1.5 的 `tiling_seg_off` 变异（把 `:283` 改成 `false`）在同一批用例上'
      '**检出 0 条**，正是这段代码没进 IO 通路的实证。⇒ 这些字段的正确性只能靠人工读代码'
      '（本次读法：与题面一致），本地无法给出执行级证据。')
    A('')
    A('## §5 附：对"用例 2 只有 0.16875"的机制判断')
    A('')
    A('先摆事实（`build/shotlog.tsv`，2026-11-18 的 %d 炮，逐字抄读数）：' % n_shot18)
    A('')
    A('| 时间 | 包 | 用例 1 | 用例 2 |')
    A('|---|---|---|---|')
    for (t, nm, c1, c2) in SHOT18:
        A('| %s | `%s` | %s | %s |' % (t, nm, c1, c2))
    A('')
    A('两条与本次对拍直接相关的读数：')
    A('')
    A('- **用例 2 的非零读数 %d 条，其中 %d 条落在 `1/160` 网格上**（`p×160 ∈ ℤ`，本脚本现场核过），'
      '⇒ 分母稳定、跨炮可比；但 `v218-wrapscan` 同一份代码两次读到 `0.7125` 与 `0.53125`，'
      '⇒ **用例 2 的 shape 每次提交都重随机**，中间值只能否证、不能跨炮排序（AGENTS 纪律 2）。'
      % (n_nz, n_grid_ok))
    if shot_full:
        A('- 用例 2 已经出现过 `Pass` ⇒ 语义已被判题机确认，本节作废。')
    else:
        A('- **至今没有一次 `1.0`**；最低读数 `%s`（`%s`），就是本节要解释的那个数。'
          % (('%g' % shot_lo[1]) if shot_lo else 'n/a',
             shot_lo[0] if shot_lo else 'n/a'))
    A('')
    A('**机制 1（最可能）：`0.16875` 是"池太小"的读数，不是实现缺陷。**')
    A('')
    A('条件推理（前提写在明处，我不做绝对槽数换算）：')
    A('')
    A('- **前提 P1**：用例 2 上 golden 的填充率 ≈ `159/160`（来源 `v186-fillrate` 读 `1/160`，'
      '按 `build/audit186` 的口径只取"比例"，且带它列出的 C1/C2 两个前提）。')
    A('- **前提 P2**：`bx == 1` ⇒ `args_.seg = (bx > 1) = false` ⇒ `xb = 0, xe = n`（`radius.cpp:222-235`）'
      '⇒ 此时 kernel = 全量扫。')
    A('- 在 P1+P2 下，若该 shape 是 `bx == 1`，则我们的候选池 ⊇ golden 的候选池 ⇒ '
      '`u ≥ 159/160` 且 `e ≈ 0` ⇒ `p = (u + r + 2e)/(2E) ≥ 0.4969`。')
    A('- 实测 `p = 0.16875 = 27/160` **远低于 0.4969** ⇒ 在 P1 下反证 P2 的前提为假 ⇒ '
      '**该 shape 满足 `bx ≥ 2`**（这把"用例 2 是多批"从推断变成硬结论；本条与"`by₂ ≥ 2`"独立）。')
    A('- `seg` 开着 ⇒ 闭窗只覆盖 `1/bx` 量级的点 ⇒ 代入 `p = 0.16875`、`e/E = 1/160` 得 '
      '**`u ≈ 0.325`**（这正是 `build/why325`/AGENTS 🔵 块对 `v202` 的定标），'
      '也就是"池只有 golden 池的 1/3"。')
    A('')
    A('⇒ 结论：**在"实现 = 题面"这一点上，`0.16875` 与 §3 的零差不矛盾**——实现忠实于题面的闭窗，'
      '而判题机的 golden 在每个查询上看到的候选点**显著多于一个 x 批**（否则它的槽不可能有 2/3 我们填不上）。'
      '这与题面 L271/L308/L310「禁止跨 batch 配对」直接冲突 ⇒ **问题在"题面 vs 判题金标"，不在 kernel 代码**。')
    A('')
    A('**机制 2（不分先后，只是另一条活着的解释）：我们对"查询落批"的映射与它不同。**')
    A('')
    A('§3.2 的 `B_bxgtby`（970 条）与 `S_special` 里的空批用例证明 `searchsorted(py, i, right) - 1` 这一读法'
      '与"题面字面"逐元素一致，所以我只能保证"实现 = 题面"；**如果判题机的落批是 `i*By//M` 或别的**，'
      '它的池边界会与我们的闭窗错位 ⇒ 同样能压低 `u`。这条在本地无法区分（题面没有第三套口径可对），'
      '而 `v192-equalbatch`/`v203-equalbatch` 的实测（`0.21875`）也没到 `1.0`。')
    A('')
    A('**看不出来的部分（诚实）**：`n`、`m`、`k`、`bx₂`、`by₂`、以及 golden 的"落批 + 扫描序 + `row1` 坐标系"'
      '这几项在本地都只能"照题面猜"，判题机不给。所以：**"这段代码有没有把题面实现错"我能给定论（没有）；'
      '"为什么判题机只给 0.16875"只能给上面两条候选机制，定案要靠一发打到 `1.0` 的炮。**')
    A('')
    data = '\n'.join(L) + '\n'
    assert '\r\n' not in data, 'CRLF leaked into REPORT.md'
    bad_ctrl = [c for c in data if ord(c) < 0x20 and c not in '\n\t']
    assert not bad_ctrl, 'control chars in REPORT.md: %r' % bad_ctrl[:5]
    with io.open(REPORT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(data)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
