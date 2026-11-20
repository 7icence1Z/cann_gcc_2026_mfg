import io, re

src = io.open('ops/radius/v340-gridgm/op_kernel/radius.cpp', 'r', encoding='utf-8').read()
m = re.search(r'#define\s+GRID_QMAX\s+(\d+)', src)
QM = int(m.group(1))
print('GRID_QMAX =', QM)

def align(x):
    return (x + 63) // 64 * 64

def ubend(NB, DD, plane):
    LV_MK = ((NB // 8) + 32 + 31) // 32 * 32
    cur = 0
    def step(sz):
        nonlocal cur
        cur = align(cur + sz)
    step(LV_MK)              # mk
    step(NB * 4)             # c0
    step(NB * 4)             # c1
    step((NB if DD == 3 else 1) * 4)   # c2
    step(NB * 4)             # d2
    step(NB * 4)             # tt (sel 复用)
    step(NB * 4)             # ix
    step(0 if plane else NB * DD * 4)  # raw
    step(QM * 4)             # qy0
    step(QM * 4)             # qy1
    step((QM if DD == 3 else 1) * 4)   # qy2
    step(QM * 4)             # qct
    step(QM * 4)             # qfl
    return cur

LIM = 196608
for plane in (1, 0):
    for DD in (2, 3):
        for NB in (8192, 6912, 6144, 5376, 5120, 4864, 4608, 4224, 4096, 3840):
            u = ubend(NB, DD, plane)
            pct = 100.0 * u / LIM
            flag = 'OK' if pct <= 80.0 else ('GATE' if u <= 188 * 1024 else 'OVER')
            print('plane=%d DD=%d NB=%5d  ubEnd=%7d  %5.1f%%  %s' % (plane, DD, NB, u, pct, flag))
        print()
