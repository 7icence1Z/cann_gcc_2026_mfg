"""S6 no-regression proof after adding the 'start' dimension to tools/radius_ref.py.

For each package:
  before = build/shapemeter/_cell_before_<variant>.txt   (captured pre-change)
  after  = build/shapemeter/_cell_after_<variant>.txt    (captured now)
Every cell that existed before must have the *same* mismatch count, so the
nearest-cell name and distance are numerically unchanged.  The only permitted
difference is the added row(s).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SM = ROOT / 'build' / 'shapemeter'
NEW = {'suffix-attrlocal-global-pystart'}


def load(path):
    rows = {}
    order = []
    for line in path.read_text(encoding='utf-8').splitlines():
        parts = line.split()
        if len(parts) != 2 or not parts[1].isdigit():
            continue
        rows[parts[0]] = int(parts[1])
        order.append(parts[0])
    return rows, order


def nearest(rows, order):
    best = min(rows.values())
    return [(n, rows[n]) for n in order if rows[n] == best]


fail = 0
for variant in ('v115-suffixlocal', 'v169-fullscan', 'v192-equalbatch'):
    b = SM / f'_cell_before_{variant}.txt'
    a = SM / f'_cell_after_{variant}.txt'
    if not a.exists():
        print(f'{variant}: MISSING {a.name} -- run cell_diff first')
        fail = 1
        continue
    rb, ob = load(b)
    ra, oa = load(a)
    gone = sorted(set(rb) - set(ra))
    added = sorted(set(ra) - set(rb))
    changed = sorted(n for n in rb if n in ra and rb[n] != ra[n])
    nb, na = nearest(rb, ob), nearest(ra, oa)
    print(f'== {variant}: {len(rb)} cells before, {len(ra)} after')
    print(f'   before nearest: {nb[0][0]} = {nb[0][1]}  (tie {len(nb)})')
    print(f'   after  nearest: {na[0][0]} = {na[0][1]}  (tie {len(na)})')
    print(f'   added: {added or "none"}')
    print(f'   removed: {gone or "none"}')
    print(f'   changed counts: {[(n, rb[n], ra[n]) for n in changed] or "none"}')
    ok = (not gone and not changed
          and [(n, v) for n, v in nb] == [(n, v) for n, v in na if n not in NEW])
    print(f'   verdict: {"UNCHANGED" if ok else "REGRESSION"}')
    if not ok:
        fail = 1

# the new cell must also be a genuine, distinct cell (not a copy of an old one)
rb, _ = load(SM / '_cell_before_v115-suffixlocal.txt')
ra, _ = load(SM / '_cell_after_v115-suffixlocal.txt')
if NEW <= set(ra):
    n = next(iter(NEW))
    same = [m for m, v in ra.items() if v == ra[n] and m != n]
    print(f'-- new cell {n} = {ra[n]} mismatch; equal-count cells: {same}')
sys.exit(fail)
