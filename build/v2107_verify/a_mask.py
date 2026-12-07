# -*- coding: utf-8 -*-
"""改动 A 的掩码表逐 bit 穷举复算（纯 Python，不依赖编译器）。"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
CONST = (0x49249249, 0x92492492, 0x24924924)
def bits_of(nvu):
    nwt = ((nvu * 3 + 31) // 32)
    nwt3 = ((nwt + 23) // 24) * 24
    return nwt, nwt3
bad = 0
for nvu in (448, 2048, 64, 65, 1023, 1024, 1, 7, 8, 9, 63):
    nwt, nwt3 = bits_of(nvu)
    for p in (0, 1, 2):
        base = p * nwt3
        for w in range(nwt):
            v = CONST[(p + w) % 3]
            for b in range(32):
                i = 32 * w + b
                if i >= 3 * nvu:
                    continue
                got = ((v >> b) & 1) == 1
                want = (i % 3) == p
                if got != want:
                    bad += 1
                    if bad < 4:
                        print('MISMATCH nvu=%d p=%d w=%d b=%d i=%d got=%d want=%d' % (nvu, p, w, b, i, got, want))
    # 每平面被选中的 lane 数必须恰为 nvu
    for p in (0, 1, 2):
        cnt = 0
        for w in range(nwt):
            v = CONST[(p + w) % 3]
            for b in range(32):
                i = 32 * w + b
                if i < 3 * nvu and ((v >> b) & 1) == 1:
                    cnt += 1
        if cnt != nvu:
            bad += 1
            print('COUNT nvu=%d p=%d cnt=%d != %d' % (nvu, p, cnt, nvu))
print('检查组合：11 个 nvu x 3 平面 x 全部字 x 全部位；n=448 => nwt3=%d、n=2048 => nwt3=%d' % (bits_of(448)[1], bits_of(2048)[1]))
print('RESULT: %s' % ('PASS（逐 bit 全等 + 每平面恰 nvu 条）' if bad == 0 else 'FAIL %d' % bad))
