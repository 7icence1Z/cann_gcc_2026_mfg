# -*- coding: utf-8 -*-
"""cliff_calc.py —— 榜首 c4/c5 的"每对价"与"每查询点数"反解
模型：T = t0(B) + m/B * (F + rho * P)
  t0(B) = 3.466 + 0.0812*(B-1) us   [REAL v578/v579 拟合, FACTS 台账]
  F     = 每查询非算术尾巴 (cycle)
  rho   = 每点对价 (cycle/pair)
  P     = 每查询扫过的点对数
只做算术，不产生任何"实测"。
"""
f = 1.803e9          # Hz  判题机时钟（BRIEF 口径）
NMS = 1e-6


def t0(B):
    return 3.466 + 0.0812 * (B - 1)


def cycles(t_us, B, m):
    """每查询的核内 cycle（扣掉发射税 t0）"""
    return (t_us - t0(B)) * NMS * f * B / m


def dense_us(m, n, B, rho):
    """全扫 m*n 需要多少 us（含发射税）"""
    return t0(B) + m * n * rho / (f * B) / NMS


def pairs_from(t_us, B, m, rho, F=0.0):
    return (cycles(t_us, B, m) - F) / rho


print("=" * 78)
print("0. 硬件/价格常量")
print("  f = %.3f GHz, 满核 B=40 的发射税 t0 = %.3f us (B=20 时 %.3f us)"
      % (f / 1e9, t0(40), t0(20)))
print("  64 fp32 lane/指令(VLEN 256B)；1 指令/cycle ⇒ 1 条指令 = 64 对")
print("  6 条指令/64 对 = %.4f cycle/对（BRIEF 的理想暴力）" % (6 / 64))
print("  D=3 9 乘加+比较 ≈ 12 条/128 fp16 对 = %.4f cycle/对" % (12 / 128))

print("=" * 78)
print("1. c3 —— 唯一一格能独立标定榜首内层价格（m*n 小，不需要剪枝）")
m3, B3 = 1250, 40
for n3 in (16385, 20480):
    for tb in (34.610,):
        cyc = cycles(tb, B3, m3)
        print("  n=%6d  tbest=%.3f us ⇒ %7.1f cycle/查询; 全扫 %d 对 ⇒ rho=%.4f cycle/对"
              % (n3, tb, cyc, n3, cyc / n3))
# 反过来：若 rho=0.094，c3 的 tbest 应该是多少
for n3 in (16385, 20480):
    print("  验证: rho=0.094 ⇒ c3 全扫 = %.2f us (tbest 34.610)"
          % dense_us(m3, n3, B3, 0.094))
print("  ⇒ c3 的 tbest 与「6 条指令/64 对、零剪枝」的纯暴力吻合到 1.0~1.2×")

print("=" * 78)
print("2. c4 —— 榜首 85.356 us。若用 c3 标定出的 rho，它扫了多少对？")
RHOS = (0.094, 0.110, 0.156, 0.220)   # 0.094 理想6指令 / 0.110 D=2实测族 / 0.156 本仓 roofline / 0.220 我们稠密臂实测
for m4 in (2.2e4, 2.6e4):
    cyc = cycles(85.356, 40, m4)
    print("  m=%.1e ⇒ 每查询 %6.1f cycle" % (m4, cyc))
    for rho in RHOS:
        P = cyc / rho
        print("      rho=%.3f ⇒ 每查询 %6.0f 对 = n 的 %4.1f%% (n=20480)"
              % (rho, P, 100 * P / 20480))
    print("      若真的全扫 n=20480: rho=0.094 ⇒ %.1f us ；rho=0.156 ⇒ %.1f us  (tbest 85.356)"
          % (dense_us(m4, 20480, 40, 0.094), dense_us(m4, 20480, 40, 0.156)))
    print("      我们 585.741 us ⇒ %7.1f cycle/查询" % cycles(585.741, 40, m4))

print("=" * 78)
print("3. c5 —— m=5.1e3（REAL v438），n∈[57344,65536]")
m5 = 5100.0
for tb, ours in ((67.681, 262.725), (72.102, 267.0)):
    cyc = cycles(tb, 40, m5)
    print("  tbest=%.3f us ⇒ %6.1f cycle/查询；我们 %.3f us ⇒ %6.1f cycle/查询 (×%.2f)"
          % (tb, cyc, ours, cycles(ours, 40, m5), ours / tb))
    for rho in (0.094, 0.156, 0.220):
        print("      rho=%.3f ⇒ %6.0f 对/查询 = n 的 %4.1f%% (n=61440)"
              % (rho, cyc / rho, 100 * cyc / rho / 61440))
    print("      全扫 n=61440: rho=0.094 ⇒ %.1f us (tbest %.3f)"
          % (dense_us(m5, 61440, 40, 0.094), tb))

print("=" * 78)
print("4. 我们的每候选价 vs 榜首的每对价")
m5_cyc = cycles(262.725, 40, m5)
print("  我们 c5: %.1f cycle/查询 ÷ 1059 候选 = %.2f cycle/候选" % (m5_cyc, m5_cyc / 1059))
print("  榜首 c5: 863 ÷ 6120-9180 对    = 0.09-0.14 cycle/对")
print("  ⇒ 每单位工作贵 %.0f~%.0f 倍，而扫描量反而少 %.1f~%.1f 倍"
      % (m5_cyc / 1059 / 0.094, m5_cyc / 1059 / 0.14, 6120 / 1059, 9180 / 1059))
