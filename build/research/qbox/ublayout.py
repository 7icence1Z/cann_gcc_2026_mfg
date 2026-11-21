"""Exact UB layout accounting for the radius kernel (same arithmetic as radius.cpp L1104-1124)."""
QM = 512
GRID_NB = 2048


def ub_end(DD, FP16, k, gm_plane, NB=None):
    if NB is None:
        NB = 512 if (DD == 2 and not FP16 and k < 64) else GRID_NB
    cur = 0
    lv_mk = ((NB // 8 + 32) + 31) // 32 * 32
    def add(b):
        nonlocal cur
        cur = (cur + b + 63) & ~63
    add(lv_mk)
    add(NB * 4)                  # oC0
    add(NB * 4)                  # oC1
    add((NB if DD == 3 else 1) * 4)   # oC2
    add(NB * 4)                  # oD2
    add(NB * 4)                  # oTT
    add(NB * 4)                  # oIX
    add(0 if gm_plane else NB * 4)    # oIXB
    add(0 if gm_plane else NB * DD * 4)   # oRAW
    add((NB * DD * 2) if (FP16 and not gm_plane) else 0)  # oRAWH
    add(QM * 4)                  # oQY0
    add(QM * 4)                  # oQY1
    add(QM * 4)                  # oQY2 (DD==3 ? QM : 1)
    add(QM * 4)                  # oQCT
    add(QM * 4)                  # oQFL
    return NB, cur


CELLS = [
    ('c1', 3, False, 32), ('c2', 2, False, 32), ('c3', 2, True, 64), ('c4', 3, False, 64),
    ('c5', 3, True, 64), ('c6', 2, False, 32), ('c7', 3, True, 32), ('c8', 2, True, 32),
]

print('%-4s %-3s %-6s %-5s %-6s %-9s %s' % ('cell', 'DD', 'fp16', 'k', 'NB', 'ubEnd', 'of 192 KiB'))
for name, DD, fp16, k in CELLS:
    nb, u = ub_end(DD, fp16, k, False)
    print('%-4s %-3d %-6s %-5d %-6d %-9d %.1f%%' % (name, DD, fp16, k, nb, u, 100.0 * u / (192 * 1024)))
    if u > 188 * 1024:
        print('    ^^^ ABOVE THE 188 KiB GATE -> falls back')
