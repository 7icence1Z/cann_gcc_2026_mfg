# -*- coding: utf-8 -*-
"""v1820 ARM 第五轮修补（幂等）：一级桶 16 → 12（槽数 128 → 96）。
建表成本模型（每 512 点一个 chunk）：
  L1 = 7 + 2·NB1 条 / chunk；L2 = Σceil(mb/512) × (6 + 3·NB2)，NB2 = NBIN/NB1
  ⇒ NB1=16: 16×39 + 24×30 = 1344；NB1=12: 16×31 + 22×30 = 1156（−14%）
同时 MCH 2 → 3（桶载 n/12 更大，512-lane 分段可能到 3 段），cap1 改 n·2/15（≈1.6× 平均桶载）。"""
import io
import sys

P = r'build\v1820_arm_patch.py'
REP = [
    ("    enum { NB1 = 16, NB2 = 8, NBIN = 128, QCH = 512, MCH = 2, KMAX = 16 };",
     "    enum { NB1 = 12, NB2 = 8, NBIN = 96, QCH = 512, MCH = 3, KMAX = 16 };"),
    ("    if (!(f < 128.0f)) { f = 127.0f; }                             // +inf / 正向溢出 ⇒ 末槽",
     "    if (!(f < 96.0f)) { f = 95.0f; }                               // +inf / 正向溢出 ⇒ 末槽"),
    ("    if (!(g < 15.5f)) { g = 15.0f; }",
     "    if (!(g < 11.5f)) { g = 11.0f; }"),
    ("        Mins(kf, kf, 15.0f, (uint32_t)al);",
     "        Mins(kf, kf, 11.0f, (uint32_t)al);"),
    ("    // ② 容量：一级桶按 n/16 均分再留 160 槽余量（≈7σ）。溢出 ⇒ 整个臂判负（NOTES §4）。\n"
     "    int64_t cap1 = ((n / 10) + 8 + 7) / 8 * 8;               // ≈1.6× 平均桶载 n/16",
     "    // ② 容量：一级桶按 n/12 均分、留 1.6× 余量。溢出 ⇒ 整个臂判负（NOTES §4 的 ovf 闸）。\n"
     "    int64_t cap1 = ((n * 2 / 15) + 8 + 7) / 8 * 8;           // ≈1.6× 平均桶载 n/12"),
    ("    if (cap1 > 1024 || cs * NB1 > n + 16384) { V1820_GATE(15); return false; }   // n ≤ 8192 时 cap1 ≤ 672，恒真",
     "    if (cap1 > 2048 || cs * NB1 > n + 16384) { V1820_GATE(15); return false; }   // n ≤ 8192 时 cap1 ≤ 1104"),
    ("    // ===== 循环 2：一级分桶（16 桶 × 固定 cs 步长，桶内落位由标量计数器给）=====",
     "    // ===== 循环 2：一级分桶（NB1 桶 × 固定 cs 步长，桶内落位由标量计数器给）====="),
    ("//   · 建表：点先按 x 落进 16 个一级桶（每桶 `cap1` 槽、固定步长），再把每桶内的点按 8 个二级\n"
     "//     子桶压成一张 128 槽、按槽号连续排列的稠密 CSR 表 `D`，配一张槽基址表 `base[0..128]`；",
     "//   · 建表：点先按 x 落进 NB1=12 个一级桶（每桶 `cap1` 槽、固定步长），再把每桶内的点按 8 个二级\n"
     "//     子桶压成一张 NBIN=96 槽、按槽号连续排列的稠密 CSR 表 `D`，配一张槽基址表 `base[0..96]`；"),
]


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    if 'NB1 = 12' in s:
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
