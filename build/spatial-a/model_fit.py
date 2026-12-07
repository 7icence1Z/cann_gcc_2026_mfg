# -*- coding: utf-8 -*-
"""⚠️ 本脚本的前提（al = n/nc ≈ 256）已被判题读数 v865-qg128 推翻 —— 保留作废记录，勿引用其结论。

    v865（sid 6b0641bd85ad43bbe06298c7）实测：把查询组 512→128 后 c4 **+13%、c5 +17%**
    ⇒ "候选数 ∝ 组尺寸" 不成立；`used` 由**组内并集盒**决定且已饱和，c4 的每查询候选 ≈ **2050 lane**。
    因此下面 F=1400/L=0.5 的分解是本脚本 al=256 假设的产物，**不是事实**。
    正确口径见 build/spatial-a/DECISION.md §2：每查询候选 ≈ 1 个满宽（2050 lane），
    成本 ≈ 0.94~1.0 cycle/lane，与 roofline 0.156 cycle/元素 相差 ~6×。

    ---- 以下为原（已作废）说明 ----
Radius ms 三格：把「每查询成本」拆成 lane 无关项 F 与 lane 相关项 L。

只使用**已有判题读数**（不新增读数、不连平台）。所有数字 [UNVERIFIED] 为投影，
唯一"硬"输入是下面 READS 里逐条注明出处的判题 µs 与每核查询数。

用法: python -B build/spatial-a/model_fit.py
"""
F_CLK = 2.0e9            # FACTS.md §12.23/§12.24 口径按 2 GHz（AGENTS 用 1.803，见 SENS）
K = 64

# ---- 硬输入：判题读数 --------------------------------------------------------
READS = [
    # tag, 用例, µs, 每核查询数 Q, 每查询候选 lane 数 al
    ("v870 (当前最好)", "c4", 600.0, 650.0, 20480 / 80),   # nc=80 -> al=n/nc=256
    ("v870 (当前最好)", "c5", 260.158, 127.5, 61440 / 40),  # nc=40 -> al=n/nc=1536
]
# nc 单变量 A/B（FACTS §12.22 表：v733 nc=80 / v734 nc=40，同夜窗口 <0.4%）
NC_AB = [
    ("c4", 80, 20480, 655.416),
    ("c4", 40, 20480, 714.664),
    ("c5", 80, 61440, 371.144),
    ("c5", 40, 61440, 317.146),
]
Q = {"c4": 650.0, "c5": 127.5}


def cyc(us, q):
    return us * 1e-6 * F_CLK / q


def fit(p1, p2):
    """p=(al, cycles) 两点解 cycles = F + L*al"""
    (a1, t1), (a2, t2) = p1, p2
    L = (t2 - t1) / (a2 - a1)
    F = t1 - L * a1
    return F, L


def main():
    print("=" * 78)
    print("0. 每查询实测成本（cycles/查询，2 GHz）")
    for tag, c, us, q, al in READS:
        print(f"   {c}: {us:8.3f} us / Q={q:6.1f} = {cyc(us, q):7.0f} cyc/查询"
              f"   (al={al:6.0f} lane)")

    print("=" * 78)
    print("1. 拟合 A：c4 与 c5 两点（跨用例：n、D、dtype、nc 全不同 ⇒ 只作量级参考）")
    F, L = fit((20480 / 80, cyc(600.0, 650.0)), (61440 / 40, cyc(260.158, 127.5)))
    print(f"   F = {F:7.0f} cyc/查询（lane 无关）   L = {L:5.2f} cyc/lane")
    print(f"   F 占比 c4 = {F / cyc(600.0, 650.0):5.1%}   c5 = {F / cyc(260.158, 127.5):5.1%}")

    print("=" * 78)
    print("2. 拟合 B：c4 的 nc 单变量 A/B（同一内核、同一窗口、只改格数）")
    print("   注意：nc=80 -> 每核 2 遍点扫；nc=40 -> 1 遍 ⇒ 差里混着一次扫描 S，须单列")
    t80 = cyc(655.416, Q["c4"])
    t40 = cyc(714.664, Q["c4"])
    print(f"   nc=80: {t80:7.0f} cyc/查询 (al=256)")
    print(f"   nc=40: {t40:7.0f} cyc/查询 (al=512)")
    d = t40 - t80
    print(f"   差 = +{d:.0f} cyc/查询 = 512L - 256L + S_q  (S_q = 多出来的那一遍扫描摊到每查询)")
    for S_us in (20, 33, 54, 90):          # 一次全点扫描/核 的实测区间（§12.22: 54~90 for c5）
        Sq = S_us * 1e-6 * F_CLK / Q["c4"]
        Lb = (d - Sq) / 256.0
        Fb = t80 - 256 * Lb
        print(f"     S={S_us:3d} us/核 ⇒ S_q={Sq:6.0f} ⇒ L={Lb:5.2f}  F={Fb:7.0f}"
              f"  (F 占比 {Fb / t80:5.1%})")

    print("=" * 78)
    print("3. 拟合 C：c5 的 nc A/B —— 用来给 L 定上界（同 D=3 同 dtype，只有 al 与扫描数变）")
    t80 = cyc(371.144, Q["c5"])
    t40 = cyc(317.146, Q["c5"])
    print(f"   nc=80: {t80:7.0f} cyc/查询 (al=768, 2 遍扫描)")
    print(f"   nc=40: {t40:7.0f} cyc/查询 (al=1536, 1 遍扫描)")
    print(f"   差 = -{t80 - t40:.0f} = 768L - S_q  ⇒ S_q = 768L + {t80 - t40:.0f}")
    for L2 in (0.5, 0.71, 1.0, 1.79):
        Sq = 768 * L2 + (t80 - t40)
        print(f"     若 L={L2:4.2f} ⇒ S_q={Sq:6.0f} cyc/查询 ⇒ S={Sq * Q['c5'] / F_CLK / 1e-6 * 1e-0:5.1f} us/核")

    print("=" * 78)
    print("4. L 的独立约束：c5 的 nc A/B 只能与省略 S 的解自洽")
    print("   §12.22 实测: 一次全点扫描/核 S = 54~90 us（c5, 判题机 nc 单变量导数）")
    for L2 in (0.32, 0.5, 0.71, 1.75):
        Sq = 768 * L2 + (cyc(371.144, Q["c5"]) - cyc(317.146, Q["c5"]))
        S = Sq * Q["c5"] / F_CLK * 1e6
        flag = "  <= 落在实测带内" if 54 <= S <= 90 else "  <= 与实测带矛盾，排除"
        print(f"   L={L2:4.2f} ⇒ 反解 S={S:6.1f} us/核{flag}")

    print("=" * 78)
    print("5. 投影：8 路跨查询拼包（8 x 256 lane = 2048 lane），三档情景")
    print("   模型: 拼包把每查询的「指令数/标量脚手架」(F) 摊 8 倍; lane 项 L*al 不变;")
    print("         另加拼包脚手架 OV（每包 8 次 256-lane Duplicate 广播 q 坐标 + 包内边界）")
    TB = {"c4": 94.263, "c5": 67.681, "c6": 38.860}
    CASES = {
        "c4": (600.0, 650.0, 20480 / 80),
        "c5": (260.158, 127.5, 61440 / 40),
    }
    # c6: 382.4 us 对「臂 / NB / 容量 / 写回」等一切变体都几乎不动 ⇒ 近纯 F。
    #     F=1800 ⇒ 反解 Q = 425 查询/核（与 n<8192 时 al=n/80≈102 极小自洽）
    SCEN = [
        ("保守", 1400.0, 1.75, 300.0),
        ("中枢", 1800.0, 0.50, 150.0),
        ("乐观", 1800.0, 0.20, 80.0),
    ]
    PF = 8
    for name, F1, L1, OV in SCEN:
        print(f"   --- {name}: F={F1:.0f} L={L1:.2f} OV={OV:.0f} ---")
        print(f"   {'case':4s} {'today':>7s} {'packed':>7s} {'倍数':>6s} {'投影us':>7s}"
              f" {'tbest':>7s} {'倍数vs_tbest':>12s}")
        for c, (us, q, al) in CASES.items():
            t = us * 1e-6 * F_CLK / q
            lane = L1 * al
            packed = F1 / PF + lane + OV
            nu = us * packed / t
            print(f"   {c:4s} {t:7.0f} {packed:7.0f} {t / packed:6.2f}x {nu:7.1f}"
                  f" {TB[c]:7.2f} {nu / TB[c]:9.2f}x"
                  f"   (今 {us / TB[c]:.2f}x)")
        t6, packed6 = 1800.0, F1 / PF + OV
        nu6 = 382.410 * packed6 / t6
        print(f"   c6   {t6:7.0f} {packed6:7.0f} {t6 / packed6:6.2f}x {nu6:7.1f}"
              f" {TB['c6']:7.2f} {nu6 / TB['c6']:9.2f}x   (今 {382.410 / TB['c6']:.2f}x)")

    print("=" * 78)
    print("6. 判死门（预登记）：若不满足就放弃这条路")
    print("   (a) 若实测 F < 900 cycle/查询（<50% of 1846）⇒ 立刻放弃，别再写拼包。")
    print("   (b) 若拼包后 c4 的倍数 < 1.45x ⇒ 说明 F 其实是「每包一次」而非「每指令一次」，")
    print("       拼包收益被 OV 吃掉 ⇒ 回滚，改攻 PerInstruction 税本身（屏障/掩码延迟）。")


if __name__ == "__main__":
    main()
