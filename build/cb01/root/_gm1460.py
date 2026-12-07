# -*- coding: utf-8 -*-
"""Re-price v1460-gmask with per-cell chunk counts (nvu-correct)."""
import math
LN15 = 0.405465
def score(t, tb): return 100.0 / (1.0 + math.log(t / tb) / LN15)

TB = dict(c1=5.130, c2=4.527, c3=32.367, c4=85.356, c5=67.390, c6=38.860, c7=5.197, c8=4.660)
T0 = dict(c1=8.850, c2=7.240, c3=69.754, c4=584.988, c5=266.638, c6=385.774, c7=8.983, c8=7.297)
# cell: (DD, n, NB, chunks, rot, goes-through-gridscan)
CELL = {
    'c1': (3, 448,   2048, 1,  1, True),
    'c2': (2, 448,   2048, 1,  1, True),
    'c3': (2, 16384, 2048, 8,  1, True),
    'c6': (2, 6113,  512,  12, 1, True),
    'c7': (3, 448,   2048, 1,  1, True),
    'c8': (2, 448,   2048, 1,  1, True),
}
GATHER_PER_ELEM = 1.19     # measured: 3 calls = 1600 cycle @ nvu=448

print('%-4s %-3s %-6s %-5s %-4s | %-9s %-9s %-9s | %-8s %-8s | %-7s %-7s %-7s' % (
      'cell','DD','nvu','chunk','rot','Gather/blk','GMask/blk','save/blk',
      'save cyc','save us','old sc','new sc','delta'))
tot_rows = []
for c, (DD, n, NB, chunks, rot, grid) in CELL.items():
    if not grid: continue
    nvu = min(NB, n)
    gath = DD * GATHER_PER_ELEM * nvu
    # GatherMask: official 32 elements/cycle over DD*nvu source elements
    gm   = (DD * nvu) / 32.0
    # pessimistic variant later
    blocks = chunks * rot
    save_cyc = blocks * (gath - gm)
    save_us  = save_cyc / 1803.0
    t_new = max(T0[c] - save_us, TB[c])
    s0, s1 = score(T0[c], TB[c]), score(t_new, TB[c])
    tot_rows.append((c, s1 - s0))
    print('%-4s %-3d %-6d %-5d %-4d | %-9.0f %-9.1f %-9.0f | %-8.0f %-8.3f | %-7.2f %-7.2f %+7.2f' % (
          c, DD, nvu, chunks, rot, gath, gm, gath-gm, save_cyc, save_us, s0, s1, s1-s0))

print()
print('--- 三档 GatherMask 单价敏感性（每元素 cycle）---')
for gm_per_elem, label in ((1.19, '同 Gather（=0 收益）'),
                           ('8elem', '8 元素/cycle（官方 1/4）'),
                           ('16elem','16 元素/cycle（官方 1/2）'),
                           (1/32.0, '32 元素/cycle（官方口径）')):
    tot = 0.0
    line = []
    for c, (DD, n, NB, chunks, rot, grid) in CELL.items():
        if not grid: continue
        nvu = min(NB, n)
        gath = DD * GATHER_PER_ELEM * nvu
        gm = (DD*nvu) * (gm_per_elem if isinstance(gm_per_elem, float) else 1.0/float(gm_per_elem.replace('elem','')))
        save_cyc = chunks * rot * (gath - gm)
        t_new = max(T0[c] - save_cyc/1803.0, TB[c])
        d = score(t_new, TB[c]) - score(T0[c], TB[c])
        line.append('%s %+5.2f' % (c, d))
        tot += max(d, 0.0)
    print('%-26s %s | 合计单格 %+7.2f | 均分 %+6.3f' % (
          label, '  '.join(line), tot, tot/8.0))
