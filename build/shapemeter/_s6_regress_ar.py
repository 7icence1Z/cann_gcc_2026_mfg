"""任务④的 no-regression 证明：给 `tools/radius_ref.py` 加 STUB_FIELDS 之后，
50 个语义格对同一 kernel 的错元素数必须**逐格不变**，因此"最近格 / 最远格"的名字与距离也不变。

对标 `build/shapemeter/_s6_regress.py` 的口径（同一份 cell_diff 汇总表），差别只有两点：
  - 这里要求**全部 50 格**都不变（不只 nearest），并额外打印 farthest；
  - 输入文件名带 `_ar_`，避免与 S6 的历史文件混。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SM = ROOT / 'build' / 'shapemeter'
VARIANTS = ('v115-suffixlocal', 'v202-faithful')


def load(path):
    rows, order = {}, []
    for line in path.read_text(encoding='utf-8').splitlines():
        parts = line.split()
        if len(parts) != 2 or not parts[1].isdigit():
            continue
        rows[parts[0]] = int(parts[1])
        order.append(parts[0])
    return rows, order


fail = 0
for v in VARIANTS:
    b = SM / f'_cell_before_ar_{v}.txt'
    a = SM / f'_cell_after_ar_{v}.txt'
    if not b.exists() or not a.exists():
        print(f'{v}: MISSING ({b.name} / {a.name}) -- 先跑 tools/cell_diff.py')
        fail = 1
        continue
    rb, ob = load(b)
    ra, oa = load(a)
    gone = sorted(set(rb) - set(ra))
    added = sorted(set(ra) - set(rb))
    changed = sorted(n for n in rb if n in ra and rb[n] != ra[n])
    nb, na = min(rb.values()), min(ra.values())
    near_b = sorted(n for n in ob if rb[n] == nb)
    near_a = sorted(n for n in oa if ra[n] == na)
    fb, fa = max(rb.values()), max(ra.values())
    far_b = sorted(n for n in ob if rb[n] == fb)
    far_a = sorted(n for n in oa if ra[n] == fa)
    print(f'== {v}: {len(rb)} 格 before / {len(ra)} 格 after')
    print(f'   nearest  before: {near_b} = {nb}')
    print(f'   nearest  after : {near_a} = {na}')
    print(f'   farthest before: {far_b[0]} = {fb}   （并列 {len(far_b)}）')
    print(f'   farthest after : {far_a[0]} = {fa}   （并列 {len(far_a)}）')
    print(f'   added: {added or "none"}   removed: {gone or "none"}')
    print(f'   changed counts: {[(n, rb[n], ra[n]) for n in changed] or "none"}')
    ok = (not gone and not added and not changed
          and near_b == near_a and nb == na and far_b == far_a and fb == fa)
    print(f'   verdict: {"UNCHANGED" if ok else "REGRESSION"}')
    if not ok:
        fail = 1

print()
print('RESULT: %s' % ('PASS 50 格逐格不变、最近/最远格的名字与距离都不变'
                     if fail == 0 else 'FAIL 见上'))
sys.exit(fail)
