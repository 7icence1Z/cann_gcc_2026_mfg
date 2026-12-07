# -*- coding: utf-8 -*-
"""
build/revive-algo/model.py —— 12 条路线的 op/lane/UB 预算计算器（可复现，只读仓库常量）

纪律
----
* 本脚本**不产生任何性能读数**。它只做两件事：
  (1) 把仓库里已有的真机读数用**同一套单价模型**还原，检验模型自洽（残差打出来）；
  (2) 用同一个模型给「复活方案」算预期值，输出一律 `[UNVERIFIED]`。
* 单价真源（全部来自 build/refamily/REPORT.md §1 / FACTS.md §17.1，判题机读数反解）：
      arith(op, lane)  = 40 + 0.156 * lane        # 纯向量算术，2048 lane ⇒ 359 cycle
      permute(lane)    = 1.19 * lane              # Gather / GatherMask / 解交错
      roofline(lane)   = 0.031 * lane             # 理论下限（未实测，[FIT-UNVERIFIED]）
  barrier = 1.04 cycle（FACTS §12.21 直测）
* 用法： python -X utf8 -B build/revive-algo/model.py
"""
import math

GHZ = 1.8                 # 时间轴（probe-residual §2 明写）
AIV = 40                  # 判题机 AIV 核数
UB_TOTAL = 192512         # 字节
UB_FREE_V940 = 10240      # v940 静态余量（FACTS §12.22 引 :1484 static_assert）
K_ARITH, K_PERM, K_ROOF = 0.156, 1.19, 0.031
FIX = 40.0

def arith(lane):   return FIX + K_ARITH * lane
def permute(lane): return K_PERM * lane
def roof(lane):    return K_ROOF * lane
def us(cyc):       return cyc / (GHZ * 1e9) * 1e6          # cycle -> µs


# ---------------------------------------------------------------- 0. 模型自检
def selftest():
    print("=" * 78)
    print("0. 模型自检：用单价模型还原两段式的两个真机读数")
    print("=" * 78)
    # (a) cells 臂建候选：DIAG.md §E3 每轮 17 个块级 op（12 arith + 5 permute），2048 lane
    #     真机：40 轮/核 ⇒ 355.797 µs（v833-probe-notexact）
    per_iter = 12 * arith(2048) + 5 * permute(2048) + 11 * 1.04
    pred = 40 * per_iter
    real = 355.797e-6 * GHZ * 1e9
    print(f"  建候选 每轮: 12*arith(2048)+5*perm(2048)+11*bar = {per_iter:8.0f} cycle")
    print(f"             ×40 轮 = {pred:9.0f} cycle = {us(pred):7.1f} µs  |  真机 {us(real):7.1f} µs"
          f"  |  残差 {100*(pred-real)/real:+.1f}%")
    print(f"             其中 permute 占 {5*permute(2048)/per_iter*100:.0f}%"
          f"  arith 占 {12*arith(2048)/per_iter*100:.0f}%")
    # (b) 精确复核：v833 差分 ⇒ 229 µs（v940 585.0 - 355.8）
    exact_real = 229.0e-6 * GHZ * 1e9
    for m in (6000, 12000, 20000):
        q_per_core = m / AIV
        al = 435.0                      # 候选/查询（refamily §1 与 ms-gap 拟合区间 384~1025 的中档）
        cyc = exact_real / (q_per_core * al)      # 反解「每次点对」实测单价
        print(f"  精确复核 若 m={m:5d}: 每核 {q_per_core:5.0f} 查询 ⇒ 实测 {cyc:5.2f} cycle/点对"
              f"（算术下限 6*0.156={6*K_ARITH:.2f} ⇒ 窄向量倍率 {cyc/(6*K_ARITH):4.1f}×）")
    print()


# ---------------------------------------------------------------- 1. c4 成本模型
def c4_model(m, n=20480, al_ref=435.0, nc_ref=80, build_us=355.797, exact_us=229.0):
    """把 c4 建成 T(nc) = A_build·nc + A_exact/nc，先由两个真机读数定标，再外推。"""
    # 建候选：nc=80 时实测 40 轮/核 ⇒ 每 cell 的全局价
    iters_ref = 40
    A_build = build_us * 1e-6 * GHZ * 1e9 / iters_ref / (nc_ref / 20.0)   # cycle / cell
    # 精确：al = k_s·n/nc，k_s 由 nc=80、al=435 定标
    k_s = al_ref * nc_ref / n
    exact_real_cyc = exact_us * 1e-6 * GHZ * 1e9
    A_exact = exact_real_cyc * nc_ref / (m / AIV)        # cycle·cell / query
    return A_build, A_exact, k_s, iters_ref


def nc_opt(m, n=20480, perm_scale=1.0, pair_scale=1.0):
    """给定「建候选 permute 数缩放」与「精确复核单价缩放」，求最优 nc 与总时间。"""
    A_build, A_exact, k_s, it = c4_model(m, n)
    A_build *= perm_scale
    A_exact *= pair_scale
    nc = math.sqrt(A_exact / A_build)
    T = A_build * nc + A_exact / nc
    return nc, us(T), us(A_build * nc), us(A_exact / nc)


# ---------------------------------------------------------------- 2. 条目预算
def item_budgets():
    print("=" * 78)
    print("1. 条目 2/5/8（空间重排 + 索引表）的容量账：12 B/点 是唯一合法组合")
    print("=" * 78)
    print("  合法形式必须同时驻留：坐标 SoA 点集 (n·D·4 B) + 下标表 (n·4 B)")
    print("  理由：`Gather` 源必须在 UB（AIV 无 GM gather，FACTS §12.22(2)），")
    print("        而输出要求原始点号 j ⇒ 下标表不可省（重排后位置 j' ≠ j）。")
    for cell, (nlo, nhi, d, fp16) in {
        "c4": (16384, 24576, 2, 0),
        "c5": (57344, 65536, 3, 1),
        "c6": (1, 8192, 2, 0),
    }.items():
        bpp = d * (2 if fp16 else 4) + 4
        lo, hi = nlo * bpp, nhi * bpp
        verdict = "全量放得下" if hi <= UB_TOTAL else "放不下"
        print(f"  {cell}: D={d} {'fp16' if fp16 else 'fp32'} ⇒ {bpp} B/点"
              f"  ⇒ n∈[{nlo},{nhi}) ⇒ {lo/1024:.1f}~{hi/1024:.1f} KB / {UB_TOTAL/1024:.1f} KB"
              f"  ⇒ {verdict}")
        if hi > UB_TOTAL:
            need = hi / UB_TOTAL
            print(f"       超预算 {need:.2f}× ⇒ 必须按空间切 S 段，每段只驻留 1/S；"
                  f"c4 最小合法 S = {math.ceil(need)}")
            s = math.ceil(need)
            print(f"       S={s}: 每段 {hi/s/1024:.1f} KB ✓ ⇒ 查询集扫 {s} 遍 + "                  f"j 序归并（合法：两条升序 j 链表二路归并仍是升序 j）")
    print()


def item3_qtile():
    print("=" * 78)
    print("2. 条目 3（query-tile）在 cells 臂上的收益：候选集本来就是格内共享的")
    print("=" * 78)
    al = 435.0
    for nq in (1, 2, 4, 8):
        lanes = min(2048, math.ceil(nq * al / 2048) * 2048)   # 铺满整条向量的 lane 数
        npass = math.ceil(nq * al / 2048)
        arith_cyc = 5 * arith(2048) * npass          # 5 条算术/维(D=2)，按整宽计
        dup_cyc = 2 * permute(2048) * npass          # 广播 x[c]、拼 q 平面（每 pass 2 条 permute）
        cmp_cyc = 1 * arith(2048) * npass
        compact = nq * 88                            # 每查询一次压实（FACTS §12.24 实测 88 cycle）
        total = arith_cyc + dup_cyc + cmp_cyc + compact
        print(f"  nq={nq}: {npass} pass × 8 条 op + {nq}×88 压实 ⇒ {total/nq:7.0f} cycle/查询"
              f"  （现状实测 2740 cycle/查询）")
    print("  ⇒ 净收益见正文；瓶颈是 UB：每 pass 需要 3 条 2048-lane 缓冲 = 24 KB，")
    print(f"     而 v940 静态余量只有 {UB_FREE_V940} B ⇒ 必须与 u.raw（24 KB）联合体复用。")
    print()


def item4_single():
    print("=" * 78)
    print("3. 条目 4（单相扫描）的真实倍数：按「每个点对」计，不按 lane-op 计")
    print("=" * 78)
    n, al = 20480, 435.0
    for m in (6000, 20000):
        pairs = m * n
        # 单相 + 查询组(8)：每块(2048 点)每 8 查询 = 8 chunk × 6 条 op
        per_block = (2048 // 256) * 6 * arith(2048) + 2 * permute(2048)   # 8 个点 chunk × 6 条满宽 op + 每块解交错(2 Gather)
        single_cyc = per_block * (n / 2048) / 8                 # per query
        two_exact = 2740.0
        two_build = 355.797e-6 * GHZ * 1e9 / (m / AIV)          # cycle/查询
        print(f"  m={m:5d}: 全对 {pairs:.2e}")
        print(f"     单相+查询组(8): {single_cyc:8.0f} cycle/查询  (n·6·{K_ARITH} = {n*6*K_ARITH:.0f} 是下限)")
        print(f"     两段式现状   : {two_exact+two_build:8.0f} cycle/查询"
              f"  (精确 {two_exact:.0f} + 建候选 {two_build:.0f})")
        print(f"     ⇒ 单相 比 两段式 贵 {single_cyc/(two_exact+two_build):4.1f}×")
        roof_all = pairs * 6 * K_ROOF / AIV
        print(f"     ⇒ 全对在 roofline 单价(0.031)下 = {us(roof_all):6.1f} µs"
              f"  |  在实测单价(0.156)下 = {us(pairs*6*K_ARITH/AIV):7.1f} µs"
              f"  |  tbest = 85.356 µs")
    print()


def item12_prune():
    print("=" * 78)
    print("4. 条目 11/12：tbest 85.356 µs 需要的「剪枝比」—— 只对 m 敏感，对单价不敏感")
    print("=" * 78)
    print("  需要的点对数 P* 满足  P*·6·price/40/1.8GHz = 85.356 µs")
    for tag, price in (("实测价 0.156", K_ARITH), ("roofline 0.031", K_ROOF)):
        for m in (6000, 12000, 20000, 20480):
            p_all = m * 20480
            p_star = 85.356e-6 * GHZ * 1e9 * AIV / (6 * price)
            print(f"  {tag}: m={m:5d} ⇒ 全对 {p_all:.2e}，tbest 只容 {p_star:.2e} 对"
                  f" ⇒ 只许算 {100*p_star/p_all:6.2f}% 的点对 ⇒ 剪枝比 {p_all/p_star:5.1f}×")
    print("  ⚠️ m 从未测过（AGENTS §0.3）⇒ 上表是灵敏度表，不是结论。")
    print()


def compose():
    """c4 合成投影：建候选的 permute 条数 × 精确复核的查询组宽度。全部 [UNVERIFIED]。"""
    print("=" * 78)
    print("5b. c4 合成投影（T = 建候选 + 精确复核，定标点 = 355.797 + 229.0 = 584.988 µs）")
    print("=" * 78)
    build_real, exact_real, total_real = 355.797, 229.0, 584.988
    iters = 40
    base_iter = 12 * arith(2048) + 5 * permute(2048) + 11 * 1.04
    print("  建候选（40 轮/核）：permute 条数 → 总时长")
    build_scale = {}
    for P in (5, 4, 3, 2, 1):
        it = 12 * arith(2048) + P * permute(2048) + 11 * 1.04
        build_scale[P] = it / base_iter
        print(f"    permute={P}: {it:7.0f} cycle/轮 ⇒ 建候选 {build_real*build_scale[P]:6.1f} µs"
              f"（−{build_real*(1-build_scale[P]):5.1f}）")
    print("  精确复核（格内查询组 nq）：cycle/查询 → 总时长")
    # ⚠️ 公式只对 nq>=2 有可比性：nq=1 时用的是 435 lane 的窄 op（绝对 cycle 更少、但大部分 lane 空），
    #    实测锚点 2740 cycle/查询 就建立在这种窄 op 上。tiled 公式按整宽 2048 lane 计。
    exact_scale = {1: 1.0}
    al = 435.0
    print(f"    nq=1: {2740:7.0f} cycle/查询（真机锚点，2740 实测）⇒ 精确复核 {exact_real:6.1f} µs")
    for nq in (2, 4, 8):
        npass = math.ceil(nq * al / 2048)
        cyc = (6 * arith(2048) * npass + 2 * permute(2048) * npass + nq * 88) / nq
        exact_scale[nq] = cyc / 2740.0
        print(f"    nq={nq}: {cyc:7.0f} cycle/查询（整宽公式）"
              f" ⇒ 精确复核 {exact_real*exact_scale[nq]:6.1f} µs"
              f"（−{exact_real*(1-exact_scale[nq]):5.1f}）")
    # 乐观锚点：每次点对跌到「整宽算术地板 1.05 + 压实摊销」
    floor_cyc = al * 6 * K_ARITH + 22
    print(f"    nq→∞ 地板: {floor_cyc:7.0f} cycle/查询（{al} 点对 × 6 × {K_ARITH} + 22）"
          f" ⇒ 精确复核 {exact_real*floor_cyc/2740:6.1f} µs"
          f"（−{exact_real*(1-floor_cyc/2740):5.1f}，乐观上界）")
    # 广播平面的两种计账：permutes 按 pass 计（保守：每 pass 重建）vs 按 tile 计（现实：一组只建一次）
    print("  广播平面计账敏感性（nq=4，435 候选/查询，6 条算术/点对）：")
    for tag, nperm_per_tile in (("每 pass 重建(保守)", None), ("每 tile 建一次(现实)", 2)):
        for nq in (2, 4, 8):
            npass = math.ceil(nq * al / 2048)
            if nperm_per_tile is None:
                np_ = 2 * npass
            else:
                np_ = nperm_per_tile
            cyc = (6 * arith(2048) * npass + np_ * permute(2048) + nq * 88) / nq
            print(f"    {tag:18s} nq={nq}: {cyc:7.0f} cycle/查询"
                  f" ⇒ 精确复核 {exact_real*cyc/2740:6.1f} µs（{2740/cyc:4.2f}× 该段）")
    print("  合成（建候选 permute=P × 精确 nq）：")
    for P in (5, 3, 1):
        for nq, nperm in ((1, None), (4, 2), (8, 2)):
            if nperm is None:
                exact_scale[nq] = 1.0
            else:
                npass = math.ceil(nq * al / 2048)
                cyc = (6 * arith(2048) * npass + nperm * permute(2048) + nq * 88) / nq
                exact_scale[nq] = cyc / 2740.0
            T = build_real * build_scale[P] + exact_real * exact_scale[nq]
            s = 100/(1+math.log(T/85.356)/math.log(1.5))
            s0 = 100/(1+math.log(total_real/85.356)/math.log(1.5))
            print(f"    P={P} nq={nq}: c4 = {T:6.1f} µs ⇒ {total_real/T:4.2f}×"
                  f" ⇒ 该格分 {s:5.1f}（现状 {s0:.1f}）⇒ 均分 {((s-s0)/8):+.2f}")
    print()


def rank():
    print("=" * 78)
    print("5. 清单排序：覆盖格数 × 预期倍数 ÷ 验证成本（只排『可复活的动作』）")
    print("=" * 78)
    # (名称, 覆盖格数, c4 预期倍数[UNVERIFIED], 验证成本 1=纯常量/纯删除 2=单函数 3=换循环 4=新相位 5=新数据结构)
    # 倍数：条目 3/2 由本脚本 §2/§0 定标外推；其余为对应报告已算过的预期值，属 [UNVERIFIED]
    rows = [
        ("3  query-tile（格内查询组 nq=4）", 3, 1.27, 3, "c4 / c5 / c6"),
        ("2  建候选 permute 5→1", 3, 1.94, 2, "c4 / c5 / c6"),
        ("2+3 复合（两个乘数项正交）", 3, 2.40, 3, "c4 / c5 / c6"),
        ("9  位集候选 + 组内一次合并", 3, 1.20, 3, "c4 / c5 / c6"),
        ("1  向量化 qgrid（格边 = r）", 3, 1.55, 4, "c4 / c5 / c6"),
        ("8  两级：粗格 + 精复核", 3, 1.15, 3, "c4 / c5 / c6"),
        ("6  空间索引 = 隐式网格", 3, 1.35, 5, "c4 / c5 / c6"),
        ("5  排序段（顺序化）", 3, 1.30, 5, "c4 / c5 / c6"),
        ("10 Cube 距离矩阵 + 复核", 2, 1.90, 4, "c4 / c5"),
        ("7  LSH / 随机投影", 3, 1.05, 5, "c4 / c5 / c6"),
    ]
    out = sorted(((c * g / k, nm, cov, c, g, k) for nm, c, g, k, cov in rows), reverse=True)
    for i, (s, nm, cov, c, g, k) in enumerate(out, 1):
        print(f"  {i:2d}. {nm:30s} 值={s:5.2f}  {cov:14s}"
              f"（{c} 格 × {g:.2f}× ÷ 成本 {k}）")
    print()


if __name__ == "__main__":
    selftest()
    item_budgets()
    item3_qtile()
    item4_single()
    item12_prune()
    compose()
    rank()
