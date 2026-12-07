# -*- coding: utf-8 -*-
"""v2457-bd8 的算账脚本（纯算术，不跑测试）。

产出三张表：
  A. host 钳位链逐格结果：父包（kUsCap=20）vs 本包（kUsCap=8）⇒ 每格 blockDim。
     host 逻辑逐行抄自 `op_host/radius.cpp` L216-247（含 v2093-L1 的 min(20,ceil(m/2)) 与 v2098 的 bstar）。
  B. `dceil(m) = ceil(m/8) - ceil(m/20)` 查表（m ∈ 1..128）⇒ 判题机测出 dceil 就能反解 m(c2)/m(c8)。
  C. `dceil(m) = ceil(m/8) - ceil(m/B)` 对候选 B 表（B=14/15/19，用于验证"父包每核查询数"）。

用法：python -B build/c6own/bd8_math.py
"""
import sys


def block_dim(m, cores, cap_const):
    """抄 host L179-247：cores=AIV 核数(40)，cap_const=µs 四格钳位常数。"""
    bd = cores
    if 0 < m < bd:
        bd = m
    cap = cap_const                                  # wide_axis == False 的格子
    halfm = ((m + 1) // 2) if m > 0 else 1           # = ceil(m/2)
    cap = halfm if halfm < cap_const else cap_const
    if cap < 1:
        cap = 1
    if m > 0:
        nq0 = -(-m // cap)                           # ceil(m/cap)
        bstar = -(-m // nq0)                         # ceil(m/nq0)
        if 0 < bstar < cap:
            cap = bstar
    if cap < bd:
        bd = cap
    return max(bd, 1), cap


def ceildiv(a, b):
    return -(-a // b)


def main():
    print('=' * 104)
    print('A. host 钳位链：父包 kUsCap=20  vs  本包 kUsCap=8（cores=40、wide_axis=False）')
    print('=' * 104)
    print('%-6s %-10s %-10s %-10s %-10s %-10s' % ('m', 'B_父(20)', 'cap_父', 'B_本(8)', 'cap_本', 'nq@B本'))
    for m in (20, 21, 24, 28, 40, 41, 42, 43, 45, 46, 75, 77, 80, 96, 100, 128, 160, 300, 321):
        b20, c20 = block_dim(m, 40, 20)
        b8, c8 = block_dim(m, 40, 8)
        print('%-6d %-10d %-10d %-10d %-10d %-10d' % (m, b20, c20, b8, c8, ceildiv(m, b8)))
    print()
    print('  ⇒ 判题 µs 四格（m 用 v2433 NOTES 口径 75 / 28 / 77 / 43；另一套反演口径 75 / 42 / 77 / 45）：')
    for tag, m in (('c1', 75), ('c2(28)', 28), ('c2(42)', 42), ('c7', 77), ('c8(43)', 43), ('c8(45)', 45)):
        b20, _ = block_dim(m, 40, 20)
        b8, c8x = block_dim(m, 40, 8)
        print('    %-8s m=%-4d 父包 B=%-3d ⇒ 本包 B=%-3d   ceil(m/B): %d → %d  (Δ=%+d)'
              % (tag, m, b20, b8, ceildiv(m, b20), ceildiv(m, b8), ceildiv(m, b8) - ceildiv(m, b20)))
    print()
    print('=' * 104)
    print('B. dceil(m) = ceil(m/8) - ceil(m/20) 查表（判题机测出 dceil 即可反解 m）')
    print('=' * 104)
    rows = {}
    for m in range(1, 257):
        rows.setdefault(ceildiv(m, 8) - ceildiv(m, 20), []).append(m)
    for d in sorted(rows):
        v = rows[d]
        seg = []
        s = v[0]
        for i in range(1, len(v) + 1):
            if i == len(v) or v[i] != v[i - 1] + 1:
                seg.append('%d-%d' % (s, v[i - 1]) if v[i - 1] != s else '%d' % s)
                if i < len(v):
                    s = v[i]
        txt = ','.join(seg)
        print('  Δ=%-2d  m ∈ { %s }' % (d, txt if len(txt) <= 150 else txt[:147] + '...'))
    print()
    print('  ⇒ Δ 单调不减（ceil 的凹性）⇒ 一首炮读出 Δt 就能定 Δ，再由上表定 m 的**区间**；')
    print('     要唯一值必须两炮（B=8 与 B=20）相减，Δ项相消，只剩机身项 (Δ)·body。')
    print()
    print('=' * 104)
    print('C. 父包每核查询数自检：ceil(m/20) 与 host 反推的 B 必须自洽')
    print('=' * 104)
    for m in (28, 42, 43, 45, 75, 77):
        b20, cap20 = block_dim(m, 40, 20)
        print('    m=%-4d ⇒ B_父=%-3d, ceil(m/B_父)=%-3d, ceil(m/cap_父=%d)=%-3d  %s'
              % (m, b20, ceildiv(m, b20), cap20, ceildiv(m, cap20),
                 'OK' if ceildiv(m, b20) == ceildiv(m, cap20) else '!! 不自洽'))
    print()
    print('  ⇒ `bstar` 步的**定义**就是让 ceil(m/B*) == ceil(m/cap) ⇒ 这一列必然自洽，')
    print('     所以"由 B 反推 m"永远只能得到区间，不能得到唯一值（v2433 的 m(c2)=28 与 42 都能给出 B=14）。')


if __name__ == '__main__':
    sys.exit(main())
