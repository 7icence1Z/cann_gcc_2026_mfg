# -*- coding: utf-8 -*-
"""v165 改版自检：V = round(E*(20+code)/64)，p 与 E 无关 ⇒ code = 128*(0.5-p) - 20"""
A, D, CM = 20, 64, 31

def enc(E, code):
    V = (E * (A + code) + D // 2) // D
    return 0.5 - V / (2.0 * E)

def dec(p):
    return int(round(128.0 * (0.5 - p) - A))

print("p 设计区间:")
for c in (0, 1, 15, 31):
    print("   code=%-3d -> p≈%.6f" % (c, 0.5 - (A + c) / 128.0))
print()
bad = 0
tot = 0
for E in (64, 96, 128, 160, 200, 256, 320, 480, 640, 800, 960, 1200, 2400, 2401, 3200, 5000, 24000, 76800, 192000):
    for code in range(32):
        p = enc(E, code)
        got = dec(p)
        tot += 1
        if got != code:
            bad += 1
            print("  FAIL E=%-6d code=%-2d p=%.17g -> %d" % (E, code, p, got))
print("解码自检: %s  (%d/%d 通过)" % ("PASS" if bad == 0 else "FAIL", tot - bad, tot))
print()
print("最坏 E 下 code 的余量（相邻 code 的 p 距 vs round 误差上界 0.25/E）:")
for E in (64, 96, 128, 160):
    print("   E=%-4d 相邻 p 距=%.6f  误差上界=%.6f  余量=%.1f×" % (
        E, abs(enc(E,1)-enc(E,0)), 0.25/E + 1e-12, abs(enc(E,1)-enc(E,0))/(0.25/E)))
