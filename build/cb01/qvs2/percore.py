# -*- coding: utf-8 -*-
# build/cb01/qvs2/percore.py —— 「每查询一次 V->S」降到「每批一次」的逐核拓扑与价格拟合
# 只做算术，不碰内核、不发平台。所有输入量都在下面的 SHAPES 里注明出处。
# 用法: $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build/cb01/qvs2/percore.py
import math

CLK = 1.8e9          # A2 主频 1.8 GHz（AGENTS/FACTS 常用口径）

# ---- 判题拓扑输入（出处见 REPORT.md §Q4 表） --------------------------------
# m = 查询总数, B = blockDim, al = 本 shape 的 lane 数, NB = 块缓冲长度
SHAPES = [
    # name, m,    B,  al,   NB,   nq_src,                      note
    ("c1",   75,  20, 448, 2048, "m=75,B=20,v1370 NOTES §3"),
    ("c7",   75,  20, 448, 2048, "同 c1（fp16 只换 dtype）"),
    ("c2",   20,  20, 512,  512, "m=20,B=20(每核1条); al=NB 按 §0.4 NB 派发"),
    ("c8",   20,  20,1024, 4096, "m=20,B=20; al=1024 由领队 v1370 读数反推"),
]

TMAX = 4          # 本设计自设上限（v1370 同值；真界 = UB 布局，见 AGENTS §0.9(a)）
PAD  = 64         # GatherMask 落点 32B 粒度补齐余量（v1460 NOTES 记 <64 个）

def percore(m, B):
    """逐核查询数：核 i 拿 [i*m//B, (i+1)*m//B)，返回列表"""
    return [(i + 1) * m // B - i * m // B for i in range(B)]

print("=" * 78)
print("[Q4] 逐核拓扑：谁会进「每批一次排空」分支（机制执行次数，不是门开着的比例）")
print("=" * 78)
print(f"{'格':4}{'每核nq分布':22}{'Σnq':>5}{'m':>5}{'核数':>6}{'al':>6}{'T':>4}{'每核批数':>9}{'GatherMask次数 基线→新':>24}")
for name, m, B, al, NB, src in SHAPES:
    dist = percore(m, B)
    nqmax = max(dist)
    cap = NB // (al + PAD)          # 落点容量闸
    T = min(TMAX, cap, nqmax)
    if T < 1:
        T = 1
    calls_old = m                                  # 全局每查询一次
    calls_new = sum(math.ceil(n / T) if T > 1 else n for n in dist)
    d = {}
    for n in dist:
        d[n] = d.get(n, 0) + 1
    dist_s = " ".join(f"{n}x{c}" for n, c in sorted(d.items(), reverse=True))
    print(f"{name:4}{dist_s:22}{sum(dist):5d}{m:5d}{B:6d}{al:6d}{T:4d}"
          f"{sum(math.ceil(n/T) for n in dist)/B:9.2f}{calls_old:8d} -> {calls_new:<6d}")
    assert sum(dist) == m, f"{name}: Σnq={sum(dist)} != m={m}"
    if name == "c1":
        C1 = (dist, T, al, cap)
    if name == "c7":
        C7 = (dist, T, al, cap)

print()
print("  通道判定：")
for name, m, B, al, NB, src in SHAPES:
    dist = percore(m, B)
    cap = NB // (al + PAD)
    T = min(TMAX, cap, max(dist))
    if max(dist) < 2:
        why = "结构性排除：每核只 1 条查询（nq<2 ⇒ 无可摊）"
    elif cap < 2:
        why = f"容量排除：T<2（cap=NB/(al+PAD)={cap}）⇒ 与基线同形，零收益零风险"
    else:
        why = f"进分支：T={T}，每核批数 {sum(math.ceil(n/T) for n in dist)/B:.2f}（基线 {sum(dist)/B:.2f}）"
    print(f"   {name}: {why}")

print()
print("=" * 78)
print("[Q5] 价格拆分：把给定 1.78 cycle/元素（448 元素 = 796 cycle/查询）拆成 F(每次固定) + e(每元素)")
print("=" * 78)
# 两个锚点：基线 448 元素 = 796 cycle（mandate 给定）；v1460 三次 1344 元素调用 = +1.637us/c1 帧
# v1460 的 3 次调用**从不读** rsvdCnt（`(void)rsv;`，L1292）⇒ 它的价不可能含「标量读点停顿」
d1460 = 1.637e-6 * CLK                      # = 2946.6 cycle / 帧
GM1344_net = d1460 / 3                      # 每次 1344 元素的净价（已含扣掉被替换的 Gather）
print(f"v1460 实测 (平台, [REAL]) : +1.637 us/帧 = {d1460:.1f} cycle/帧 ⇒ 每次调用净价 {GM1344_net:.1f} cycle")
print(f"   注：3 次调用全是 `(void)rsv`（L1292）⇒ 调用后没有任何标量读计数 ⇒ 这一发不含「读点停顿」")
models = []
for gname, g448 in [("Gather 官方吞吐 5 elem/cyc", 448 / 5),     # 89.6
                    ("qvs REPORT 1.19 cyc/lane", 448 * 1.19)]:   # 533.1
    # GM448 = F + e*448 ;  GM1344 - G448 = F + e*1344 - g448 = GM1344_net
    # => e*(1344-448) = GM1344_net + g448 - 796  (F 消掉)
    e = (GM1344_net + g448 - 796) / (1344 - 448)
    F = 796 - e * 448
    models.append((gname, g448, e, F))
    print(f"   [{gname:24}] 扣掉 Gather 后联立 ⇒ e={e:.3f} cycle/元素, F={F:.1f} cycle/次")
# 第三个锚：假设 F=0（纯吞吐），反解 e
e0 = 796 / 448
models.append(("纯每元素（F=0 假设）", 448 * e0, e0, 0.0))
print(f"   [{'纯每元素 F=0':24}] e={e0:.3f} cycle/元素, F=0.0 cycle/次")
models.append(("给定归因 F=796（全额可省假设）", 0.0, 0.0, 796.0))
print(f"   [{'给定归因 F=796':24}] e=0.000 cycle/元素, F=796.0 cycle/次（= mandate 的 1.78x448 全部记在每次上）")

print()
print("=" * 78)
print("[Q5] 每模型下「每批一次排空」的收益（c1/c7，基线 = 实测 c1 9.400 / c7 9.730）")
print("=" * 78)
BASE = {"c1": 9.400, "c7": 9.730}          # 领队给的最新实测（sid 6b07afce85ad43bbe0e9952b）
print(f"{'价格模型':30}{'F':>7}{'批/帧':>7}{'省的cycle/帧':>13}{'省us':>8}{'c1':>8}{'c7':>8}{'均分':>7}{'兑现?':>8}")
def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))
tb_c1, tb_c7 = 5.130, 5.197
for gname, g448, e, F in models:
    dist, T, al, cap = C1                      # c1 与 c7 同 shape（m=75,B=20,al=448）
    nq = sum(dist) / len(dist)
    b = sum(math.ceil(n / T) for n in dist) / len(dist)
    assert b == 1.0
    save_cyc = (nq - b) * F
    save_us = save_cyc / CLK * 1e6
    d1 = score(BASE["c1"] - save_us, tb_c1) - score(BASE["c1"], tb_c1)
    d7 = score(BASE["c7"] - save_us, tb_c7) - score(BASE["c7"], tb_c7)
    flag = "是" if (BASE["c1"] - save_us <= 8.20 and BASE["c7"] - save_us <= 8.70) else "否"
    print(f"{gname:30}{F:7.1f}{b:7.2f}{save_cyc:13.0f}{save_us:8.3f}"
          f"{BASE['c1']-save_us:8.3f}{BASE['c7']-save_us:8.3f}"
          f"{(d1+d7)/2:7.2f}{(d1+d7)/8:8.2f}{flag:>8}")
print()
print("  兑现 = c1<=8.20 且 c7<=8.70（预登记，见 START.md）；反证 = c1>9.15 或 c7>9.65")
print("  均分列 = 两格各自的分数增量取平均（总均分增量 = 该值 x 2/8）")

print()
print("=" * 78)
print("[Q2] 「不读计数」替代方案：标量扫掩码字（零 GatherMask）的每查询价 vs 796")
print("=" * 78)
al = 448
nw = al // 32                                   # 14 个掩码字
for wcost in (15.5,):                           # 掩码字扫描 15.5 cycle/字（AGENTS §0.7 第 5 条）
    reads = nw * wcost
    for bcost in (0.5, 1.0, 1.5, 2.0):
        tot = reads + al * bcost
        print(f"  掩码字读 {nw}字 x {wcost} = {reads:6.1f}  +  逐位判 {al} 位 x {bcost:.1f} cycle/位 = {al*bcost:6.1f}"
              f"  ⇒  合计 {tot:7.1f} cycle/查询  {'优于' if tot < 796 else '劣于'} GatherMask 的 796")
print("  ⇒ 「读完再判断」：位是 15% 稀疏时 14 个字**全部非零**（448x0.15≈67 位/14字≈4.8 位/字）")
print("     ⇒ 零字跳过无效，必须逐位判 448 位 ⇒ 只有每位的价 < 1.29 cycle 才能赢过 GatherMask")

