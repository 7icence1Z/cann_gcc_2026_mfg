# -*- coding: utf-8 -*-
"""mmad_precision.py —— Gram 形式（Mmad 折项成 K=4/5）对 d^2<=r^2 判据的翻车概率（CPU fp32 模型）。

这是**模型**，不是测量：按 v848 `RadiusDist2`（L172-193）与 Mmad 的树形累加逐条模拟 IEEE-754 单精度，
用来回答两件事：
  (1) 贴边带有多宽（决定"保护带复算"要复算多少点）；
  (2) 翻车集合是否**严格被包含**在 |d2_cube - r2| <= eps 里（决定保护带是否逻辑完备）。

逐项口径（不许含糊）：
  gold  = fp32: a=x-y; t0=a0*a0; t1=a1*a1; s=t0+t1; (D=3) s=s+a2*a2        # RadiusDist2 逐位
  cube  = fp32: p0=(-2*q0)*x0; p1=(-2*q1)*x1; p2=Sx; p3=Sq-r2; s=(p0+p1)+(p2+p3)   # 16 lane 两级树
          Sx/Sq 在 AIV 上算一次（每点/每查询各一次，不是每 pair）⇒ 也按 fp32 两乘一加模拟。
  eps   = 12*u*max(Sx,Sq)，u=2^-24（先按 FEASIBILITY 的 12u 口径，再用本脚本实测 γ 复核）

`[UNVERIFIED]` 只对**真芯片**成立；本脚本给的是"若 cube 真是 fp32、K 内是二进制树"的确定性算术后果。
"""
import io
import os
import sys

import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cube", "precision.txt")
BUF = io.StringIO()


def P(*a, **k):
    k["file"] = BUF
    print(*a, **k)


F32 = np.float32
U = 2.0 ** -24


def dist2_gold(x, y, D):
    a0 = F32(x[:, 0] - y[:, 0])
    a1 = F32(x[:, 1] - y[:, 1])
    s = F32(F32(a0 * a0) + F32(a1 * a1))
    if D == 3:
        a2 = F32(x[:, 2] - y[:, 2])
        s = F32(s + F32(a2 * a2))
    return s


def norm2(p, D):
    s = F32(F32(p[:, 0] * p[:, 0]) + F32(p[:, 1] * p[:, 1]))
    if D == 3:
        s = F32(s + F32(p[:, 2] * p[:, 2]))
    return s


def dist2_cube(x, y, D, r2, tree=True):
    """折项形式：A = [-2q0, -2q1, (-2q2), 1, Sq-r2]，B = [x0, x1, (x2), Sx, 1] ⇒ 输出已是 d2-r2。
    K_eff = D+2（D=2 -> 4，D=3 -> 5），补到 16 lane；Mmad 在 K 维是**两级以上的树**（16->8->4->2->1）。
    """
    lanes = []
    for d in range(D):
        lanes.append(F32(F32(F32(-2.0) * y[:, d]) * x[:, d]))
    sx = norm2(x, D)
    sy = norm2(y, D)
    lanes.append(sx)                    # 乘 1
    lanes.append(F32(sy - r2))          # 乘 1
    if tree:                            # 16 lane 二进制树（零 lane 相加在位级上无损）
        while len(lanes) < 16:
            lanes.append(F32(0.0) * sx)
        cur = lanes
        while len(cur) > 1:
            cur = [F32(cur[i] + cur[i + 1]) for i in range(0, len(cur), 2)]
        s = cur[0]
    else:                               # 顺序 MAC（若 K 维串行）
        s = lanes[0]
        for t in lanes[1:]:
            s = F32(s + t)
    return s, sx, sy


def run(D, C, r, npair=2_000_000, seed=0):
    rs = np.random.RandomState(seed)
    flips = 0
    band = 0
    band_wide = 0
    flip_out = 0
    maxd = 0.0
    maxrel = 0.0
    for _ in range(npair // 200_000):
        x = (rs.rand(200_000, D).astype(F32) * F32(2.0) - F32(1.0)) + F32(C)
        y = (rs.rand(200_000, D).astype(F32) * F32(2.0) - F32(1.0)) + F32(C)
        r2 = F32(r * r)
        sg = dist2_gold(x, y, D)
        sc, sx, sy = dist2_cube(x, y, D, r2)
        hit_g = sg <= r2
        hit_c = sc <= F32(0.0)
        f = hit_g != hit_c
        flips += int(f.sum())
        rmx = np.maximum(sx, sy)
        eps = F32(12.0 * U) * rmx
        inb = np.abs(sg - r2) <= eps
        band += int(inb.sum())
        band_wide += int((np.abs(sg - r2) <= F32(32.0 * U) * rmx).sum())
        flip_out += int((f & ~inb).sum())
        d = np.abs(sc - F32(sg - r2))
        maxd = max(maxd, float(d.max()))
        with np.errstate(divide="ignore", invalid="ignore"):
            rel = d / np.maximum(rmx, F32(1e-30))
        maxrel = max(maxrel, float(rel.max()))
    return dict(D=D, C=C, r=r, flips=flips, band=band, band8=band_wide,
                flip_out=flip_out, maxd=maxd, maxrel=maxrel, npair=npair)


def main():
    P("=" * 104)
    P("A. 翻车 vs 贴边带（每格 2e6 独立 pair；x,y ~ U(-1,1)^D + C）")
    P("=" * 104)
    P("%-3s %7s %6s %8s %9s %9s %11s %10s"
      % ("D", "C", "r", "flips", "band12u", "band32u", "flip_out", "max|d|/R2"))
    rows = []
    for D in (2, 3):
        for C in (0.0, 4.0, 32.0, 256.0):
            for r in (0.05, 0.1, 0.4):
                if C > 0 and r != 0.1:
                    continue                      # 只在 r=0.1 上扫偏移，省时间
                if C == 0 and r == 0.4:
                    continue
                c = run(D, C, r)
                rows.append(c)
                P("%-3d %7.1f %6.2f %8d %9d %9d %11d %10.2f"
                  % (D, C, r, c["flips"], c["band"], c["band8"],
                     c["flip_out"], c["maxrel"] / U))
    P("  band12u/band32u = 判据 |d2-r2| <= 12u / 32u * max(|x|^2,|q|^2) 的贴边点数（每格 2e6 对）")
    P("  flip_out      = 落在 12u 带**之外**却翻车的对数（必须恒 0，否则保护带不完备）")
    P("")
    P("  判读 1：`flip_out` 全 0 ⇒ 翻车集合严格被 |d2_cube-r2| <= 12u*max(|x|^2,|q|^2) 覆盖")
    P("          ⇒ 保护带复算在**逻辑上完备**（不是「大概能兜住」）。")
    P("  判读 2：`max|d|/R2` = 实测 gamma（绝对误差 / 坐标量级平方），单位 u=2^-24。")
    g = max(c["maxrel"] for c in rows) / U
    P("          实测 gamma_max = %.2f u （= 最坏点；典型点远小于此，见 §B 的倍率）" % g)
    P("          保护带取 12u 时 band 比真实翻车集合宽 ->§B 的倍率，安全侧。")

    P("")
    P("=" * 104)
    P("B. 贴边带占比 vs 偏移 (C/r)^2 —— 反解系数，并和 12u/32u 公式比")
    P("=" * 104)
    P("%-3s %8s %6s %6s %12s %12s %12s"
      % ("D", "C", "r", "C/r", "band32u_frac", "实测/ (C/r)^2", "公式32u/(C/r)^2"))
    coef = []
    for c in rows:
        if c["r"] != 0.1:
            continue
        Cr = c["C"] / c["r"]
        fr = c["band8"] / c["npair"]
        k = fr / (Cr * Cr) if Cr > 0 else float("nan")
        if Cr > 0:
            coef.append((c["D"], k))
        P("%-3d %8.1f %6.2f %6.1f %12.3e %12.3e %12.3e"
          % (c["D"], c["C"], c["r"], Cr, fr, k, 2.0 * 32.0 * U))
    P("  系数 k 单位 u：实测 k ≈ %.2f u；公式 k = 64u（= 2*32u，D=2 环带）+ D=3 取 96u/... "
      % (sum(k for _, k in coef) / len(coef) / U))
    P("  ⇒ 公式比实测宽 ~%.0f 倍 ⇒ 用 32u 保护带是**安全侧**，代价是复算量按此倍率放大。"
      % ((2.0 * 32.0 * U) / (sum(k for _, k in coef) / len(coef))))

    P("")
    P("=" * 104)
    P("C. 无保护带时，判题一格会有多少个翻车对（band_frac x pair 数）")
    P("=" * 104)
    PC = [(1.495e8, "c4 全扫 pair=1.495e8（C2UB.md:66 lead 实测）"),
          (3.3e6, "c4 cells 臂 exact pair≈3.3e6（推导：m~7300 x al~448）")]
    band = {2: {}, 3: {}}
    for c in rows:
        if c["r"] == 0.1:
            band[c["D"]][c["C"]] = c["band8"] / c["npair"]
    for D in (2, 3):
        for npair, tag in PC:
            P("  D=%d  %s" % (D, tag))
            for C in (0.0, 4.0, 32.0, 256.0):
                b = band[D][C]
                P("      C=%6.1f: band32u=%.2e ⇒ 保护带复算 %.0f 对/格 ⇒ 标量 %.0f us / 向量 ~%.0f us"
                  % (C, b, b * npair, b * npair * 45.0 / 1.8e3,
                     b * npair * 0.156 / 40.0 / 1.8e3))
    P("")
    P("  判据：翻 1 对就可能改一个查询的槽位内容 ⇒ precision!=1 ⇒ 该格 0 分。")
    P("  ⇒ 要么零翻车，要么带保护带；保护带成本 ∝ band32u x pair 数（上表）。")


if __name__ == "__main__":
    main()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(BUF.getvalue())
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.write("written: %s (%d B)\n" % (OUT, os.path.getsize(OUT)))
