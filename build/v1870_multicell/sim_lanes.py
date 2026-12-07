# -*- coding: utf-8 -*-
"""v1870_multicell / sim_lanes.py -- 加权 lane 成本模拟器 + 对已发炮真机读数的证伪检验

目的（三条，按重要性）：
  1. 用 v1810_c4acct_close 的实测计数**反向标定** c4 的机型账（它闭到 -3.6%）；
  2. 用同一套计价器去**预测 4 个已发炮结构实验**（v1610 / v1640 / v1723 / v1880），
     再与判题机真机 Δ 对比 ⇒ 检验"Cost = 1.19*(Gather+GatherMask lane) + 0.036*Arith lane"
     这条律**在边际上**是否可作决策用；
  3. 在 (1)(2) 的结论上给两个候选方案（v1721 式 2-cell 融合、Supercell nc=40 + UB 内 2 级微格）
     的加权成本降低比，并按 >=40% 的门判是否该建包。

纪律：
  * 本脚本**只读**已存在的包/报告，不写任何 ops/ 目录，不发炮。
  * 全部时间价标 [UNVERIFIED]（模型账）；真机 µs 一律来自台账 sid，脚本里只写引用。
  * 用法：python -X utf8 -B build\\v1870_multicell\\sim_lanes.py
"""
import math

# ----------------------------------------------------------------------------
# 0. 价目表（三套，互相独立；哪套算数由 §2 的证伪检验决定）
# ----------------------------------------------------------------------------
# M1 = v1810_c4acct_close 采用的律（AGENTS/FACTS 现行真源）：
#      permute(Gather/GatherMask) 1.19 cycle/lane，向量算术 0.036 cycle/lane
M1 = dict(permute=1.19, arith=0.036, ub_scalar=7.4, gm_scalar=73.0, barrier=1.04)
# M2 = 由 v1640 判题读数反解出的**边际**价（见 §2）：permute ~0.10 cycle/lane
M2 = dict(permute=0.10, arith=0.036, ub_scalar=7.4, gm_scalar=73.0, barrier=1.04)

# 真机读数（tools/cannjudge.py query 抓的逐格 µs；单列是 c4/c5）
SID = {
    "v1608-bd8c2":          ("6b07d74485ad43bbe04febdd", 586.531, 266.668),
    "v1610-exactq4":        ("6b08007a85ad43bbe0c22dc9", 587.688, 264.785),
    "v1618-qretire":        ("6b0817a785ad43bbe002da57", 607.352, 277.428),
    "v1640-cellsplit":      ("6b0827f385ad43bbe033a648", 576.881, 269.748),
    "v1660-union":          ("6b0832e185ad43bbe0537c29", 612.894, 274.114),
    "v1720-partrow-q8":     ("6b09041d85ad43bbe04cf48a", 554.878, 265.505),
    "v1723-cells-combo-slim": ("6b090a0e85ad43bbe05dead8", 562.194, 257.128),
    "v1730-q32p64-cells":   ("6b09116c85ad43bbe0736805", 916.343, 658.299),
    "v1765-c5-1pkt-fast":   ("6b09347f85ad43bbe0d9c96a", 559.311, 223.621),
    "v1774-us4-slim":       ("6b0944b785ad43bbe00b5857", 559.114, 223.324),
    "v1766-c4-nc120":       ("6b0949f485ad43bbe01a50b9", 554.228, 225.707),
    "v1791-small-direct-gm": ("6b09740885ad43bbe08b4efc", 551.681, 222.454),
    "v1802-c5gmask":        ("6b0a576a85ad43bbe0e13845", 546.692, 223.835),
    "v1880-c4deep":         ("6b0a71d485ad43bbe03055c2", 548.111, 221.674),
}
TBEST = dict(c4=82.826, c5=67.390)   # build/_read_shot.py 同刻读数

# ----------------------------------------------------------------------------
# 1. 用例几何（c4 唯一自洽的一组：v1810 §2 的 fixture，账闭到 -3.6%）
#    c5 只用 census 的**比值**（2r/w = 0.375/维），因为它的账从未闭环（见 §2.4）
# ----------------------------------------------------------------------------
class Geo:
    def __init__(self, name, D, n, m, r, side, widths, cores=40, k=64):
        self.name, self.D, self.n, self.m, self.r = name, D, n, m, r
        self.side, self.widths, self.cores, self.k = side, widths, cores, k
        vol = side ** D
        self.rho = n / vol
        self.nq_core = m / cores

    def w(self, nc, sub=1):
        """nc 个格（格数按基准 width 等比放大），再按 sub 每维细分。"""
        base = self.widths                      # 基准网格（nc=80 时 c4 的 10x8）
        cells = nc / (base[0] * base[1] * (base[2] if self.D == 3 else 1))
        f = cells ** (1.0 / self.D)
        return [self.side / (base[d] * f) / sub for d in range(self.D)]

    def used(self, nc, sub=1, calib=1.0):
        """到格盒距离 <= r 的点数（解析式，跟实测 551.0 对齐后 calib=1.045）。"""
        u = self.rho * math.prod(wd + 2 * self.r for wd in self.w(nc, sub))
        return u * calib

C4 = Geo("c4", 2, 20480, 22100, 2.0, 82.70, [10, 8, 1])
# c5：n=61440 / m=5148 / D=3 fp16；2r/w=0.375 由 census 反解（used 3976 @nc=40, n/nc=1536）
C5 = Geo("c5", 3, 61440, 5148, 1.0, 61440 ** (1.0 / 3.0), [5, 4, 2])

CAL_C4 = 551.0 / C4.used(80)      # 实测 nq 加权 used=550.9 ⇒ 解析式偏低 4.5%
CAL_C5 = 1536.0 * 2.6 / C5.used(40, calib=1.0)

# ----------------------------------------------------------------------------
# 2. 成本模型：把一个设计折算成"计数"，再按价目表计价
#    计数项与 v1810 §2 的表逐项对齐（gather/gmask/arith/scalar/barrier）
# ----------------------------------------------------------------------------
def counters(geo, nc_load, sub=1, micro_levels=(), fuse=1):
    """返回每查询的计数。

    nc_load      : 点云扫描的格数（决定 Load 遍数与池子大小）
    sub          : 最终 Exact 用的细分倍数（每维）；与 nc_load 一起决定 used_exact
    micro_levels : 在 UB 池域里做几级细分，每级每维 x2（例如 (2,2) = 先 2x2 再 2x2 = 4x4）
    fuse         : 同一遍 Load 里同时喂几个邻格（v1721 式 2-cell 融合 = 2）
    """
    D, m, n, cores = geo.D, geo.n, geo.m, geo.cores
    q = geo.nq_core
    cells = nc_load / cores                        # 每核负责的 Load 格数
    slabs_q = math.ceil(m / 2048.0)                # Rows 扫查询数组
    slabs_p = math.ceil(n / 2048.0)                # Group 扫点云
    c = dict(gather=0.0, gmask=0.0, arith=0.0, ub_scalar=0.0, gm_scalar=0.0,
             barrier=0.0, blocks=0.0, read_b=0.0, write_b=0.0, ops=0.0)
    P = D + 1                                      # DD 个坐标平面 + id 平面

    # --- Rows：枚举落入本核格子的查询（扫 a.y）。fuse 个格共享一遍 Load ---
    c["gather"]  += cells / fuse * slabs_q * D * 2048 / q
    c["gmask"]   += cells * slabs_q * 2048 / q      # 每格一条 CompareScalar+GatherMask
    c["arith"]   += cells * slabs_q * D * 2048 / q  # 每格每维一条 CompareScalar
    c["blocks"]  += cells / fuse * slabs_q
    c["read_b"]  += cells / fuse * slabs_q * 2048 * D * 4 / q

    # --- Group：单遍扫 a.x，压实成本格池（每 slab 的 lane 数与 used 无关！） ---
    G_OPS = 4 * D + 1        # Group 的 v839 clamp 式：d<D-1 每维 4 条、末维 +1（D=2 -> 9, D=3 -> 13）
    E_OPS = 4 * D - 1        # Exact 的 v839 式（D=2 -> 7, D=3 -> 11；v1810 实测 7 条）
    c["gather"]  += cells / fuse * slabs_p * D * 2048 / q
    c["gmask"]   += cells * slabs_p * P * 2048 / q
    c["arith"]   += cells * slabs_p * G_OPS * 2048 / q
    c["blocks"]  += cells / fuse * slabs_p
    c["read_b"]  += cells / fuse * slabs_p * 2048 * D * 4 / q
    c["barrier"] += cells / fuse * slabs_p * (1 + G_OPS) / q

    # --- UB 池域细分（微格）：每级每维 x2，子池只装"父池 ∩ 子盒+r" ---
    calib = CAL_C4 if geo is C4 else CAL_C5
    for lv in range(len(micro_levels)):
        n_sub = (2 ** lv) ** D                        # 本级要建的子盒数
        al_child = round64(geo.used(nc_load, sub=2 ** (lv + 1), calib=calib) * 1.15)
        c["gmask"] += n_sub * al_child * P / q
        c["arith"] += n_sub * al_child * G_OPS / q
        c["ub_scalar"] += n_sub * P * 7 / q           # 池片对齐补哨兵（每平面 7 个）
        c["barrier"] += n_sub * (2 + G_OPS) / q

    # --- Exact：每查询一次，lane 数 = 最终 used ---
    used_ex = geo.used(nc_load, sub, calib)
    al_ex = round64(used_ex)
    c["gmask"] += used_ex
    c["arith"] += E_OPS * al_ex
    c["ops"]   += E_OPS
    if micro_levels:
        c["ub_scalar"] += 6.0        # 查询->微格 路由（每查询 6 条 UB 标量）
        c["barrier"]   += 3.0

    # --- 每查询固定结构项（父版实测口径：27.137 UB 标量 / 1 GM 标量 / 10.278 屏障） ---
    c["ub_scalar"] += 27.137 - (0.0)
    c["gm_scalar"] += 1.0
    c["barrier"]   += 10.278
    c["write_b"]   += geo.k * 2 * 8
    return c

def round64(x):
    return float(int((x + 63) // 64) * 64)

def price(c, pr):
    return (pr["permute"] * (c["gather"] + c["gmask"])
            + pr["arith"] * c["arith"]
            + pr["ub_scalar"] * c["ub_scalar"]
            + pr["gm_scalar"] * c["gm_scalar"]
            + pr["barrier"] * c["barrier"])

# M3 = **边际可兑现价**：只用真机能兑现的那部分单价，绝对量锚在实测 1797（不重算绝对账）。
#   依据见 §2：v1640 把 permute lane 砍掉 291/查询只换到 -1.6%（c5 作窗口对照后 -2.8%）
#   ⇒ 边际 permute 价 0.076 cycle/lane（而不是 1.19）；算术/标量价按原值。
M3 = dict(permute=0.076, arith=0.036, ub_scalar=7.4, gm_scalar=73.0, barrier=1.04)
ANCHOR_C4 = 1797.0     # v1791 实测 cycle/查询

def delta_pct(c, base, pr):
    """相对 base 的**边际**成本变化率（把实测 ANCHOR 当真值往上加）。"""
    d = price(c, pr) - price(base, pr)
    return d / (ANCHOR_C4 if pr is M3 else price(base, pr))

# ----------------------------------------------------------------------------
# 3. §1 标定：v1810 §2 的实测计数（c4, bn=40, 551.681 µs）
# ----------------------------------------------------------------------------
def sec1_calibrate():
    print("=" * 78)
    print("§1 标定：能不能用解析几何 + 价目表复现 v1810 的 c4 实测计数？")
    print("=" * 78)
    b = counters(C4, 80)
    meas = dict(gather=311.9, gmask=858.8, arith=5113.0, ub_scalar=27.137, gm_scalar=1.0, barrier=10.278)
    print(f"    used(解析, nc=80) = {C4.used(80):7.1f}   实测 nq 加权 = 550.9  (calib {CAL_C4:.4f})")
    print(f"    Gather lane       = {b['gather']:7.1f}   实测 311.9   ({(b['gather']/311.9-1)*100:+.1f}%)")
    print(f"    GatherMask lane   = {b['gmask']:7.1f}   实测 858.8   ({(b['gmask']/858.8-1)*100:+.1f}%)")
    print(f"    Arith lane        = {b['arith']:7.1f}   实测 5113    ({(b['arith']/5113-1)*100:+.1f}%)")
    print(f"    Load blocks/核    = {b['blocks']:7.1f}   实测 1700/40=42.5")
    print(f"    Read  bytes/查询  = {b['read_b']:7.1f}   实测 1247.8")
    print(f"    Write bytes/查询  = {b['write_b']:7.1f}   实测 1024.0")
    cyc1 = price(b, M1)
    print(f"    M1 计价 = {cyc1:7.1f} cycle/查询   实测 1797 (551.681us*1.8GHz/552.5)  "
          f"残差 {(cyc1/1797-1)*100:+.1f}%")
    cyc2 = price(b, M2)
    print(f"    M2 计价 = {cyc2:7.1f} cycle/查询   ⇒ M2 **不闭环**（欠 {(1-cyc2/1797)*100:.0f}%），"
          f"说明 M1 的 1797 里有一大块不随 lane 走")
    return b

# ----------------------------------------------------------------------------
# 4. §2 证伪检验：拿已发炮的 4 个结构实验做预测 vs 真机
# ----------------------------------------------------------------------------
def sec2_falsify():
    print()
    print("=" * 78)
    print("§2 证伪：同一套计价器预测 4 个**已发炮**结构实验，再与判题机逐格 µs 对比")
    print("=" * 78)
    base_c = counters(C4, 80)
    b1 = price(base_c, M1)
    rows = []
    # v1610-exactq4：TQ=4 把 2D 的 7 条算术压成 T=4 宽的 ~4 条 ⇒ arith lane 0.57x，op 0.57x
    c = counters(C4, 80); c["arith"] *= 0.57; c["ops"] *= 0.57
    rows.append(("v1610-exactq4", "算术 op 7->4（TQ=4 打包）", c, 587.688, 586.531))
    # v1640-cellsplit：nc=80 不变，Exact 前切 4 个子盒（t=2/维）
    rows.append(("v1640-cellsplit", "4 子盒 (t=2/维, 1 级)", counters(C4, 80, sub=2, micro_levels=(2,)), 576.881, 586.531))
    # v1723-cells-combo-slim：nc=80，2 格共享 1 遍 Load
    rows.append(("v1723-cells-combo-slim", "2-cell 融合 (fuse=2)", counters(C4, 80, fuse=2), 562.194, 554.878))
    # v1880-c4deep：依赖链 1+2D -> 3（op 数不变、lane 不变）⇒ 本模型预期 0%
    rows.append(("v1880-c4deep", "依赖链解耦（lane/op 不变）", counters(C4, 80), 548.111, 551.681))

    print(f"{'包':24s} {'唯一变量':26s} {'M1 预测Δ%':>9s} {'真机Δ%':>8s} {'误差(点)':>8s}")
    for name, tag, c, meas, par in rows:
        p1 = price(c, M1) / b1 - 1
        real = meas / par - 1
        print(f"{name:24s} {tag:26s} {p1*100:+8.1f}% {real*100:+7.1f}% {(p1-real)*100:+8.1f}")
    print()
    print("    ⇒ 两发**真降了载荷**的：v1640 模型说 -18.8%、真机 -1.6%（差 17.2 点）；")
    print("      v1723 模型说 -6.4%、真机 **+1.3%**（符号反，差 7.7 点）。")
    print("    ⇒ 两发**没动载荷**的对照：v1610 与 v1880 都落在 +-5 点内（模型对'不动载荷'敏感度正确）。")
    print("    ⇒ 结论：M1 是**归因账**（它把 1867 对 1797 闭到 +3.9%），不是**边际决策账**——")
    print("      它对'少扫几遍/少压几 lane'这类改动系统性高估 8~17 个点。")
    return rows

# ----------------------------------------------------------------------------
# 5. §3 两个候选方案
# ----------------------------------------------------------------------------
def sec3_designs():
    print()
    print("=" * 78)
    print("§3 候选方案：加权总 Cost 降低比（c4，基准 = v1791 551.681us / 1797 cycle/查询）")
    print("=" * 78)
    base = counters(C4, 80)
    designs = [
        ("D0 v1791 基准 (nc=80, 2 格/核)",                counters(C4, 80)),
        ("D1 v1721 式 2-cell 融合 (nc=80, fuse=2)",        counters(C4, 80, fuse=2)),
        ("D2 Supercell nc=40 (1 格/核, 不细分)",           counters(C4, 40)),
        ("D3 Supercell nc=40 + UB 4x4 微格 (2 级)",        counters(C4, 40, sub=4, micro_levels=(2, 2))),
        ("D4 Supercell nc=40 + UB 8x8 微格 (3 级)",        counters(C4, 40, sub=8, micro_levels=(2, 2, 2))),
    ]
    print(f"{'设计':44s} {'used':>6s} {'permute':>9s} {'arith':>8s} {'M1 cyc':>8s} {'Δ%':>7s} {'M2 cyc':>8s} {'Δ%':>7s} {'M3 Δ%':>7s}")
    out = {}
    for name, c in designs:
        c1 = price(c, M1); c2 = price(c, M2)
        out[name] = (c1, c2, c)
        print(f"{name:44s} {c['gmask']:6.0f} {c['gather']+c['gmask']:9.0f} {c['arith']:8.0f} "
              f"{c1:8.0f} {(c1/price(base,M1)-1)*100:+6.1f}% {c2:8.0f} {(c2/price(base,M2)-1)*100:+6.1f}% "
              f"{delta_pct(c, base, M3)*100:+6.1f}%")
    print()
    print("    M3 = 边际可兑现价（permute 0.076/lane，由 v1640 真机反解；绝对量锚实测 1797）")
    print("    列名对照：M1 = v1810 的归因律（permute 1.19）｜M2 = 全 lane 0.10（c5 口径）")
    print()
    b1, b2 = price(base, M1), price(base, M2)
    for k in out:
        if "D3" in k:
            d = [x for n, x in designs if "D3" in n][0]
            print(f"    D3 (Supercell nc=40 + UB 2 级 4x4) 的降低比：")
            print(f"      M1（v1810 归因律）  {(1-out[k][0]/b1)*100:5.1f}%   => 过 >=40% 门（但该律在边际上已被证伪）")
            print(f"      M2（全 lane 0.10）  {(1-out[k][1]/b2)*100:5.1f}%   => 不过门")
            print(f"      M3（边际可兑现）    {-delta_pct(d, base, M3)*100:5.1f}%   => **远不过门**（这是唯一与 3 发真机读数不冲突的估计）")

    # ---- c5（同样两套价；但 c5 的账从未闭环，整块 [UNVERIFIED]）----
    print()
    print("-" * 78)
    print("§3b c5（D=3 fp16, nc=40 已是 1 格/核 ⇒ Supercell 无载荷收益，只剩微格）[UNVERIFIED]")
    print("-" * 78)
    b0 = counters(C5, 40)
    cs = [("C0 c5 基准 (nc=40, 1 格/核)", counters(C5, 40)),
          ("C1 nc=40 + UB 2x2x2 微格 (1 级)", counters(C5, 40, sub=2, micro_levels=(2,))),
          ("C2 nc=40 + UB 4x4x4 微格 (2 级)", counters(C5, 40, sub=4, micro_levels=(2, 2)))]
    print(f"{'设计':40s} {'used':>6s} {'permute':>9s} {'arith':>8s} {'M1 cyc':>8s} {'Δ%':>7s} {'M2 cyc':>8s} {'Δ%':>7s}")
    for name, c in cs:
        print(f"{name:40s} {c['gmask']:6.0f} {c['gather']+c['gmask']:9.0f} {c['arith']:8.0f} "
              f"{price(c,M1):8.0f} {(price(c,M1)/price(b0,M1)-1)*100:+6.1f}% "
              f"{price(c,M2):8.0f} {(price(c,M2)/price(b0,M2)-1)*100:+6.1f}%")
    print("    ⚠️ c5 的 M1 账**本来就超真机 2 倍以上**（§4）：nc=40 的 Load 一项就有 7710 lane/查询，")
    print("       乘 1.19 得 9175 cycle/查询，而真机机身只有 3111 ⇒ 表里的 Δ% 只能作**相对**参考。")
    return out

# ----------------------------------------------------------------------------
# 6. 附带：c5 的自洽性检查（为什么 c5 的账从未闭环）
# ----------------------------------------------------------------------------
def sec4_c5():
    print()
    print("=" * 78)
    print("§4 c5 自洽性：census 的 used=3976 与真机 222.454us 不能同时成立")
    print("=" * 78)
    q = C5.nq_core
    cyc = 222.454e-6 * 1.8e9 / q
    print(f"    c5 每核查询 = {q:.1f}，真机机身 = {cyc:.0f} cycle/查询")
    for used in (3976, 1832, 600):
        gm = used * 1.19
        print(f"      若 used = {used:5d} ⇒ Exact 的 GatherMask 一项 = {gm:6.0f} cycle/查询 "
              f"({gm/cyc*100:5.0f}% 机身) {'<= 物理不可能' if gm > cyc else ''}")
    print("    census 的 c5-f16-d3-k64 真读数是 used p50=1832 / max=3608（不是 3976）；")
    print("    3976 那一行是 half=40 的 c4 3D fixture，**不属于 c5**。")
    print("    ⇒ 任何 'c5 的 used=4000、Exact 占 88%' 的叙述都不许再用。")

# ----------------------------------------------------------------------------
# 5b. §2b 窗口校正：c5 在这 4 发里**代码路径逐字节不变**（1 格/核，融合/细分都不进）
#     ⇒ 用 c5 的 Δ 当窗口计，把 c4 的 Δ 减掉它 = 真正的效应（AGENTS §0.6 的做法）
# ----------------------------------------------------------------------------
def sec2b_window():
    print()
    print("=" * 78)
    print("§2b 窗口校正（c5 当窗口计：这 4 发在 c5 上代码路径不变）")
    print("=" * 78)
    pairs = [
        ("v1720 -> v1723  (Load 遍数 /2)",  554.878, 562.194, 265.505, 257.128),
        ("v1608 -> v1640  (Exact lane /2.5)", 586.531, 576.881, 266.668, 269.748),
        ("v1765 -> v1766  (nc 80 -> 120)",  559.311, 554.228, 223.621, 225.707),
        ("v1791 -> v1880  (依赖链 5 -> 3)", 551.681, 548.111, 222.454, 221.674),
        ("v1608 -> v1610  (arith op 7 -> 4)", 586.531, 587.688, 266.668, 264.785),
    ]
    print(f"{'A/B':34s} {'c4 原值Δ':>9s} {'c5 窗口Δ':>9s} {'c4 校正后':>9s}")
    for tag, a4, b4, a5, b5 in pairs:
        d4 = b4 / a4 - 1
        w = b5 / a5 - 1
        print(f"{tag:34s} {d4*100:+8.2f}% {w*100:+8.2f}% {(d4-w)*100:+8.2f}%")
    print()
    print("    ⇒ 5 发**结构改动**在 c4 上的真实效应全在 -3% ~ +5% 之间，没有一发超过 5%。")
    print("    ⇒ 而我们离 c4 的 tbest 还有 6.66 倍 ⇒ 不可能是这类杠杆的问题。")

if __name__ == "__main__":
    sec1_calibrate()
    sec2_falsify()
    sec2b_window()
    out = sec3_designs()
    sec4_c5()
    b0 = counters(C4, 80)
    d3e = [v for n, v in out.items() if "D3" in n][0]
    d3 = d3e[2]
    b1, b2 = price(b0, M1), price(b0, M2)
    m3 = -delta_pct(d3, b0, M3) * 100
    print()
    print("=" * 78)
    print(f"判据：D3 的加权 Cost 降低比 = M1 {(1-d3e[0]/b1)*100:5.1f}% | M2 {(1-d3e[1]/b2)*100:5.1f}% | M3 {m3:5.1f}%")
    if m3 < 40.0:
        print("      只有 M1 过 40% 门，而 M1 已被 §2 用 3 发判题机读数证伪 ⇒ **不建包**（判据不过）。")
    else:
        print("      M3 也过门 ⇒ 建包。")
    print("=" * 78)
