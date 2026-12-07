# -*- coding: utf-8 -*-
"""按 v2066 内核里的 oTot 公式复算 kW 用例的 UB/o0 预算（只算 staging 区，纯算术）。"""
C = 1024
histB = 40 * C * 4
htB = (1361 * 4 + 31) & ~31


def al(x):
    return (x + 31) & ~31


def fit(n, m, k):
    rst = (k + 7) & ~7
    pStep, pSH = al(4 * n), al(36 * n)
    qStep = al(4 * m)
    stB = al(4 * rst * m)
    oTB = 40 * 8 * 4 + 2 * histB + 4 * qStep + stB
    halo = (9 * n <= 16777216)
    oTot = oTB + 3 * (pSH if halo else pStep) + (2 * htB if halo else 0)
    note = 'halo'
    if oTot + 32 > m * k * 8:
        halo = False
        oTot = oTB + 3 * pStep
        note = 'no-halo'
    cap = m * k * 8
    return oTot, cap, (oTot + 32 <= cap), rst, note


CASES = [
    ('kW-k31-n4k-m8k', 4096, 8192, 31),
    ('kW-k31-hot', 4096, 8192, 31),
    ('kW-k31-dense-r2', 4096, 8192, 31),
    ('kW-k25-n4k-m16k', 4096, 16384, 25),
    ('kW-k25-same', 4096, 16384, 25),
    ('kW-ign-k25', 4096, 16384, 25),
    ('kW-k17-n4k-m32k', 4096, 32768, 17),
    ('kW-k15-hf', 4096, 16384, 15),
    ('kW-k31-n8k-m12k', 8192, 12288, 31),
    ('kW-k7-nofit', 4096, 8192, 7),
    ('kW-k9-nofit', 4096, 8192, 9),
    ('kW-k25-nofit', 4096, 4096, 25),
]
for nm, n, m, k in CASES:
    oTot, cap, ok, rst, note = fit(n, m, k)
    print('%-18s n=%-5d m=%-6d k=%-3d rst=%-2d oTot=%-9d cap=%-9d margin=%-8d %s %s'
          % (nm, n, m, k, rst, oTot, cap, cap - oTot - 32, 'FIT' if ok else 'DECLINE', note))
