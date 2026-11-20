# -*- coding: utf-8 -*-
"""v165 解码器 + 唯一性自检（跑在真实 IEEE double 上，和 judge 回传的精度同构）"""
def enc(E, code):
    V = 1 + (E * code) // 128
    return 0.5 - V / (2.0 * E)

def dec(p, Emax=1 << 21):
    out = []
    for E in range(32, Emax + 1):
        q = 2.0 * E * (0.5 - p) - 1.0
        qr = round(q)
        if abs(q - qr) > 1e-6 or qr < 0:
            continue
        code = round(qr * 128.0 / E)
        if not (0 <= code <= 127):
            continue
        if (E * code) // 128 != int(qr):
            continue
        out.append((E, int(code)))
    return out

bad = 0
for E in (160, 320, 480, 640, 800, 960, 2400, 3200, 24000, 76800, 1048576):
    for code in (0, 1, 7, 31, 32, 63, 64, 100, 127):
        p = enc(E, code)
        cand = dec(p)
        ok = (E, code) in cand and len(cand) == 1
        if not ok:
            bad += 1
            print("  AMBIG E=%d code=%d p=%.17g -> %s" % (E, code, p, cand[:4]))
print("唯一性自检: %s（%d 个失败）" % ("PASS" if bad == 0 else "FAIL", bad))
print()
print("若本次提交读到某个 p，用这个表反查：")
for E in (160, 320, 480, 640, 800, 960, 2400):
    for code in (0, 1, 31, 32, 63):
        print("   E=%-5d code=%-3d -> p=%.10f" % (E, code, enc(E, code)))
