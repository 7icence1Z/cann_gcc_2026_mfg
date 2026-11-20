# -*- coding: utf-8 -*-
"""Diagnose the probe families D/E/F of fuzz202: which 'beyond bx' reading does
the kernel follow, split by bx==1 vs bx>1, and what to make of a case that
matches neither golden."""
import importlib.util
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fuzz202 as F                                        # noqa: E402

ref = F.load_mod('radius_ref_ioonly', F.REF_PY)
refx = F.load_mod('ref_x', F.REF_X)
exe = os.path.join(F.IO_ROOT, 'v202', 'build', 'radius_io.exe')
assert os.path.exists(exe)

out = []


def say(s=''):
    print(s)
    out.append(s)


def batch_of(i, py):
    return int(np.searchsorted(py, i, side='right')) - 1


grid = [g for g in F.build_grid() if not g['verdict']]
cdir = os.path.join(HERE, 'io', 'diag')
os.makedirs(cdir, exist_ok=True)

stats = {}
detail = []
for idx, g in enumerate(grid):
    d = g['d']
    cp = os.path.join(cdir, 'c%04d.txt' % idx)
    op = os.path.join(cdir, 'c%04d.out' % idx)
    ref.dump_case(F.to_case(ref, d), cp)
    p, err = F.run_case(exe, cp, op)
    assert p is not None, err
    got = ref.load_out(op)
    os.remove(cp)
    os.remove(op)
    gm = refx.golden_loop(d['x'], d['y'], d['px'], d['py'], d['r'], d['k'],
                          d['ign'], beyond='empty')
    gc = refx.golden_loop(d['x'], d['y'], d['px'], d['py'], d['r'], d['k'],
                          d['ign'], beyond='clamp')
    me = int((got != gm).sum())
    mc = int((got != gc).sum())
    bx = int(d['px'].size) - 1
    by = int(d['py'].size) - 1
    nbeyond = 0
    for i in range(int(d['y'].shape[0])):
        if batch_of(i, d['py']) >= bx:
            nbeyond += 1
    key = (g['family'], 'bx==1' if bx == 1 else 'bx>1', nbeyond > 0)
    st = stats.setdefault(key, [0, 0, 0, 0])   # n, match_empty, match_clamp, neither
    st[0] += 1
    st[1] += (me == 0)
    st[2] += (mc == 0)
    st[3] += (me and mc)
    if me and mc:
        detail.append((g['family'], g['tag'], g['note'], bx, by, nbeyond, me, mc))

say('=== probe families: which reading does the kernel follow? ===')
say('%-20s %-7s %-9s %4s %8s %8s %8s'
    % ('family', 'bx', 'hasBeyond', 'n', '=empty', '=clamp', 'neither'))
for k in sorted(stats):
    st = stats[k]
    say('%-20s %-7s %-9s %4d %8d %8d %8d'
        % (k[0], k[1], str(k[2]), st[0], st[1], st[2], st[3]))
say('')
say('cases matching NEITHER reading: %d' % len(detail))
for row in detail[:15]:
    say('  %-20s %-14s bx=%d by=%d beyond=%d  d_vs_empty=%d d_vs_clamp=%d  %s'
        % (row[0], row[1], row[3], row[4], row[5], row[6], row[7], row[2]))
with io.open(os.path.join(HERE, 'probe_diag.log'), 'w', encoding='utf-8',
             newline='\n') as f:
    f.write('\n'.join(out) + '\n')
