# -*- coding: utf-8 -*-
"""v1820 ARM 第四轮修补（幂等）：把建表两条链的常数折进 Muls/Adds，各从 8 条向量 op 降到 6 条。
  L1: bucket = round(x·(invw/8) + (−xmin·invw/8 − 0.5))    ← 原来 Adds/Muls/Adds/Muls/Adds/Adds
  L2: sub    = round(x·invw + (−xmin·invw − 0.5 − 8b))      ← 原来 Adds/Muls/Adds/Adds/Adds/Adds
数学同值，只有 ulp 级差别；查询侧 ±1 槽余量足以吸收（NOTES §3 的单调性论证）。"""
import io
import sys

P = r'build\v1820_arm_patch.py'

OLD1 = """        Adds(id4c, id4, (int32_t)(st * 4), (int32_t)QCH);      // 本 chunk 的绝对字节偏移 4·(st+i)
        PipeBarrier<PIPE_V>();
        Adds(kf, Ax[st], -xminS, (uint32_t)al);                // d = x − xmin
        Muls(kf, kf, invw, (uint32_t)al);                      // v
        Adds(kf, kf, -4.0f, (uint32_t)al);                     // v − 4
        Muls(kf, kf, 0.125f, (uint32_t)al);                    // v/8 − 0.5
        Adds(kf, kf, 8388608.0f, (uint32_t)al);
        Adds(kf, kf, -8388608.0f, (uint32_t)al);               // round(v/8 − 0.5) ≈ 一级桶号
        Maxs(kf, kf, 0.0f, (uint32_t)al);
        Mins(kf, kf, 15.0f, (uint32_t)al);"""
NEW1 = """        Adds(id4c, id4, (int32_t)(st * 4), (int32_t)QCH);      // 本 chunk 的绝对字节偏移 4·(st+i)
        PipeBarrier<PIPE_V>();
        // v/8 − 0.5 = x·invw8 + bk0（常数已折好）⇒ 6 条 op 而不是 8 条
        Muls(kf, Ax[st], invw8, (uint32_t)al);
        Adds(kf, kf, bk0, (uint32_t)al);
        Adds(kf, kf, 8388608.0f, (uint32_t)al);
        Adds(kf, kf, -8388608.0f, (uint32_t)al);               // round(v/8 − 0.5) ≈ 一级桶号
        Maxs(kf, kf, 0.0f, (uint32_t)al);
        Mins(kf, kf, 15.0f, (uint32_t)al);"""

OLD2 = """            Adds(kf, x0c, -xminS, (uint32_t)cal);
            Muls(kf, kf, invw, (uint32_t)cal);
            Adds(kf, kf, -0.5f, (uint32_t)cal);
            Adds(kf, kf, 8388608.0f, (uint32_t)cal);
            Adds(kf, kf, -8388608.0f, (uint32_t)cal);            // round(v − 0.5) ≈ floor(v)
            Adds(kf, kf, (float)(-8 * b), (uint32_t)cal);        // 子桶号（减去本桶起点）
            Maxs(kf, kf, 0.0f, (uint32_t)cal);
            Mins(kf, kf, 7.0f, (uint32_t)cal);"""
NEW2 = """            Muls(kf, x0c, invw, (uint32_t)cal);                  // v
            Adds(kf, kf, sub0 - 8.0f * (float)b, (uint32_t)cal); // v − 0.5 − 8b（常数已折好）
            Adds(kf, kf, 8388608.0f, (uint32_t)cal);
            Adds(kf, kf, -8388608.0f, (uint32_t)cal);            // round(v − 0.5) ≈ floor(v)
            Maxs(kf, kf, 0.0f, (uint32_t)cal);
            Mins(kf, kf, 7.0f, (uint32_t)cal);"""

OLD3 = "    float invw = (float)NBIN / wspan;\n    if (!(invw > 0.0f) || !(invw < 1e30f)) { invw = 1e30f; }"
NEW3 = ("    float invw = (float)NBIN / wspan;\n"
        "    if (!(invw > 0.0f) || !(invw < 1e30f)) { invw = 1e30f; }\n"
        "    const float invw8 = invw * 0.125f;                 // L1 折叠常数（v/8 的斜率）\n"
        "    const float bk0   = -(xminS * invw8) - 0.5f;       // L1 折叠常数（v/8 − 0.5 的截距）\n"
        "    const float sub0  = -(xminS * invw)  - 0.5f;       // L2 折叠常数（v − 0.5 的截距）")


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    if 'invw8' in s:
        print('already fixed')
        return 0
    for a, b in ((OLD1, NEW1), (OLD2, NEW2), (OLD3, NEW3)):
        if s.count(a) != 1:
            print('anchor count %d for %r' % (s.count(a), a[:70]))
            return 1
        s = s.replace(a, b, 1)
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    print('fixed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
