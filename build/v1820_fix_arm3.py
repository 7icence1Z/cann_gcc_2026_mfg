# -*- coding: utf-8 -*-
"""v1820 ARM 第三轮定点修补（幂等）：cap1 抬到 ≥520（≥al=512）⇒ 一级落位永远走"直接放"分支，
省掉每桶每 chunk 的"先数再放"双 GatherMask（实测建表 op 从 1612 降到 ~1350）。"""
import io
import sys

P = r'build\v1820_arm_patch.py'
REP = [
    ("    const int64_t cap1 = ((n / 10) + 8 + 7) / 8 * 8;           // ≈1.6× 平均桶载 n/16",
     "    int64_t cap1 = ((n / 10) + 8 + 7) / 8 * 8;               // ≈1.6× 平均桶载 n/16\n"
     "    if (cap1 < 520) { cap1 = 520; }                          // ≥ al(512) ⇒ 落位恒走直接分支"),
]


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    if 'cap1 < 520' in s:
        print('already fixed')
        return 0
    for a, b in REP:
        if s.count(a) != 1:
            print('anchor count %d for %r' % (s.count(a), a[:70]))
            return 1
        s = s.replace(a, b, 1)
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    print('fixed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
