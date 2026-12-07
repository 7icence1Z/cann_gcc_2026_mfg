# -*- coding: utf-8 -*-
"""空间重排 / n->h 的真实成本模型（v2：chi 改成"包围盒枚举格数"，这是 CSR 实现的真实做法）。

两个价，都是本仓实测，不引外部数：
  c_t = 0.156 cycle/点    稠密臂每元素（radius.cpp L1831 注释：10 条向量指令 / 64 lane）
  c_l = 7.4   cycle/格    UB 标量读（radius.cpp L1560 v867 注释：64 x 7.4 = 474）

几何（全部由 c45w FORMA.md 的 r^3*n ≈ 8.9e3 反解，h ≈ 37 与 n 无关）：
  u = s/r      格边长 / 球半径
  每格占用 = n*s^3/L^3 = h*u^3/(4pi/3)
  球包围盒每轴跨 ceil(2/u)+... 格 => chi = ceil(2/u + 1)^3（实现按包围盒枚举，不按精确球面）
  候选 C = chi * 每格占用
  cost(u) = chi*c_l + C*c_t
"""
import math

CT = 0.156
CL_UB = 7.4
CL_GM = 73.0
SPH = 4.0 * math.pi / 3.0

N = dict(c1=448, c2=448, c3=16384, c4=20480, c5=61440, c6=8192, c7=448, c8=448)
V940 = dict(c1=8.850, c2=7.240, c3=69.754, c4=584.988, c5=266.638, c6=385.774, c7=8.983, c8=7.297)
TBH = dict(c1=5.130, c2=4.527, c3=32.367, c4=85.356, c5=67.390, c6=38.860, c7=5.197, c8=4.660)
T0 = 3.547
H = 37.0
ORD = ('c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8')


def chi_of(u):
    """球包围盒每轴跨的格数：跨度 2r，格宽 s=u*r，中心随机 => 平均 2/u + 1 格，向上取整。"""
    per_axis = math.ceil(2.0 / u + 1.0)
    return float(per_axis ** 3)


def C_of(u):
    occ = H * (u ** 3) / SPH            # 每格占用（点数）
    return chi_of(u) * occ


def cost(u, cl=CL_UB):
    return chi_of(u) * cl + C_of(u) * CT


def sc(t, tb):
    if t <= tb:
        return 100.0
    return max(0.0, min(100.0, 100.0 / (1.0 + math.log(t / tb) / 0.405465)))


print("=" * 104)
print("扫 u = s/r（chi = 包围盒格数，C = chi x 每格占用）")
print("=" * 104)
print(f"{'u':>5} {'chi':>5} {'occ/cell':>9} {'C':>9} {'cost(UB)':>9} | " +
      " ".join(f"{k:>7}" for k in ORD))
best = None
for u in (4.0, 3.0, 2.5, 2.0, 1.667, 1.5, 1.25, 1.0, 0.75, 0.5):
    c = cost(u)
    sps = [N[k] * CT / c for k in ORD]
    print(f"{u:>5.3f} {chi_of(u):>5.0f} {H*u**3/SPH:>9.1f} {C_of(u):>9.1f} {c:>9.1f} | " +
          " ".join(f"{s:>7.2f}" for s in sps))
    if best is None or c < best[1]:
        best = (u, c)
print(f"\n=> 最优点 u = {best[0]:.3f}，cost = {best[1]:.1f} cycle/查询")

UOPT = best[0]
print()
print("=" * 104)
print(f"最优 u = {UOPT}：chi={chi_of(UOPT):.0f}  C={C_of(UOPT):.0f}  cost={cost(UOPT):.0f} cycle/查询")
print("=" * 104)
rows = []
for k in ORD:
    n = N[k]
    scan = n * CT
    sp = scan / cost(UOPT)
    need = V940[k] / TBH[k]
    real = 1.0 + 0.35 * (sp - 1.0) if sp > 1 else sp
    body = V940[k] - T0
    t_new = T0 + body / real
    rows.append((k, n, scan, sp, need, real, t_new, sc(t_new, TBH[k]), sc(V940[k], TBH[k])))
    print(f"{k:>3} n={n:>6} 全扫={scan:>7.0f}cyc  **加速 {sp:>6.2f}x**  需要 {need:>5.2f}x  "
          f"兑现0.35 {real:>5.2f}x  t {V940[k]:>7.2f}->{t_new:>7.2f}  "
          f"分 {sc(V940[k],TBH[k]):>5.1f}->{sc(t_new,TBH[k]):>5.1f} ({sc(t_new,TBH[k])-sc(V940[k],TBH[k]):+.1f})")

base = sum(sc(V940[k], TBH[k]) for k in ORD)
print()
for rho in (0.15, 0.20, 0.35, 0.50, 1.00):
    tot = []
    for k in ORD:
        sp = N[k] * CT / cost(UOPT)
        real = 1.0 + rho * (sp - 1.0) if sp > 1 else sp
        t_new = T0 + (V940[k] - T0) / real
        tot.append(sc(t_new, TBH[k]))
    print(f"兑现率 {rho:.2f}: 均分 {sum(tot)/8:>6.2f}  (现在 {base/8:>6.2f})  => **{sum(tot)/8 - base/8:+.2f}**")

print()
print("=" * 104)
print("敏感性 A：u = 1（chi=27）与 u = 2（chi=8）两个端点")
print("=" * 104)
for uu in (1.0, 2.0):
    tot = []
    for k in ORD:
        sp = N[k] * CT / cost(uu)
        real = 1.0 + 0.35 * (sp - 1.0) if sp > 1 else sp
        tot.append(sc(T0 + (V940[k] - T0) / real, TBH[k]))
    print(f"  u={uu}: chi={chi_of(uu):.0f} C={C_of(uu):.0f} cost={cost(uu):.0f}  "
          f"c4={N['c4']*CT/cost(uu):.1f}x c6={N['c6']*CT/cost(uu):.1f}x  "
          f"均分(兑现0.35)={sum(tot)/8:.2f} => {sum(tot)/8 - base/8:+.2f}")

print()
print("=" * 104)
print("敏感性 B：第一-K 扫描序恢复的排序价（这是第二个决定性的数）")
print("  h ~ 37 < k(ms 三格都 >= 64) => 命中全留，但必须按【原始下标升序】写出")
print("  标量 64 元素 bitonic = 21 级 x 64 x 7.4 ... 实测锚 = v867 注释的 419~474 cycle")
print("  向量 64 lane bitonic  = 21 级 x 1 向量 op ~= 21~(21x64x0.0156)=21~21  => 取 21~100")
print("=" * 104)
print(f"{'sort':>7} | {'cost':>6} {'c4 sp':>7} {'c4 reel':>8} {'c4 t':>7} {'c4 分':>6} | "
      f"{'c6 sp':>7} {'c6 t':>7} {'c6 分':>6} | {'均分':>7} {'Δ':>7}")
for srt in (0, 21, 60, 100, 200, 419, 474):
    c = cost(UOPT) + srt
    tot = []
    for k in ORD:
        sp = N[k] * CT / c
        real = 1.0 + 0.35 * (sp - 1.0) if sp > 1 else sp
        tot.append(sc(T0 + (V940[k] - T0) / real, TBH[k]))
    c4sp = N['c4'] * CT / c
    c4re = 1.0 + 0.35 * (c4sp - 1.0)
    c4t = T0 + (V940['c4'] - T0) / c4re
    c6sp = N['c6'] * CT / c
    c6re = 1.0 + 0.35 * (c6sp - 1.0) if c6sp > 1 else c6sp
    c6t = T0 + (V940['c6'] - T0) / c6re
    print(f"{srt:>7} | {c:>6.0f} {c4sp:>7.2f} {c4re:>8.2f} {c4t:>7.1f} {sc(c4t, TBH['c4']):>6.1f} | "
          f"{c6sp:>7.2f} {c6t:>7.1f} {sc(c6t, TBH['c6']):>6.1f} | "
          f"{sum(tot)/8:>7.2f} {sum(tot)/8 - base/8:>+7.2f}")
