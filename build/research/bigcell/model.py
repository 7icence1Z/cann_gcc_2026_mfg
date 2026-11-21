# -*- coding: utf-8 -*-
"""c4/c5/c6 三格：compulsory-traffic 下界 / 纯算力下界 / roofline 判据 / 候选 cycle 预算。
只读复算，零发炮。所有真机读数取自台账与包内 NOTES，自算量全部标 [UNVERIFIED]。
用法: python -X utf8 -B build/research/bigcell/model.py
"""
import math

# ---------------- 平台常数（全部来自 build/research 既有报告，见 REPORT.md §0 出处表） ----------------
F    = 1.803e9      # Hz, 910B3 AIV 主频（eigh 交接 / ENTRY_DECOMP 同口径）
NC   = 40           # AIV 核数（host: GetCoreNumAiv() = 40）
LANE = 64           # 单条向量指令 lane 数
UBP  = 232.0        # B/cycle，有效 UB 端口（REPLY_1121 §14 / c5 REPORT §2 收敛值）
HBM_MEAS = 650e9    # GB/s，aclrtMemcpy 实测（cube3/DESIGN.md:64、c4/c5 REPORT）
HBM_CASES = {"0.65(实测锚)": 650e9, "0.8": 800e9, "1.0": 1000e9, "1.2": 1200e9}
DMA_WR = 400e9      # B/s，DataCopyPad UB->GM 实测大块写端（speed2/c6.md:76，K=63/r=0 20MB/50.32µs）
GATHER_LANE = 5.0   # lane/cycle，Gather 吞吐（BARRIER_INVENTORY §4③ devlab 实测）

TBEST = [6.660, 4.673, 35.377, 103.879, 88.281, 58.321, 6.713, 5.013]
# 第 161 炮 v373-ntab（lead 口径的"最近一次完整表"）
T_V373 = [22.340, 15.937, 92.935, 1572.428, 1024.237, 592.768, 22.053, 14.697]
# 第 222 炮 v468-mixaiv（现行最好包，均分 23.49；逐格取自 ops/radius/v468-mixaiv/NOTES.md §8）
T_V468 = [18.163, 15.440, 71.334, 1342.673, 937.005, 457.719, 17.933, 19.157]

def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

# ---------------- 形状（每项标级别；不可知的量给区间） ----------------
# E/槽位: m*K；m 来自 v437-mprobe，K 来自形状普查 bit1
CELLS = {
    #             D  fp16  K     m          n                    P(块数)   出处
    "c4": dict(DD=2, FP16=False, K=64, m=2.60e4, n_hi=131071, n_lo=256,  P=7.3e4 ),
    "c5": dict(DD=3, FP16=True,  K=64, m=0.51e4, n_hi=131071, n_lo=21280, P=5.3e4 ),
    "c6": dict(DD=2, FP16=False, K=32, m=3.20e4, n_hi=2048,  n_lo=512,   P=3.2e4 ),
}
def esz(fp16): return 2 if fp16 else 4

def traffic(c):
    d = CELLS[c]; es = esz(d["FP16"])
    # 强制读：x 整个点集一次（架构实际只读一次：块循环在查询循环外，见 radius.cpp L1183/L1233）
    x_lo = d["n_lo"] * d["DD"] * es          # 下界用 n 下界
    x_hi = d["n_hi"] * d["DD"] * es
    y    = d["m"] * d["DD"] * es
    ptr  = 32.0                              # 2 x int64（单批）
    slots = d["m"] * d["K"]
    out  = 2.0 * slots * 8.0                 # 两行 int64，**每槽必写**（含空槽 (-1,-1)）
    return dict(x_lo=x_lo, x_hi=x_hi, y=y, ptr=ptr, out=out, slots=slots,
                lo=x_lo + y + ptr + out, hi=x_hi + y + ptr + out)

def planes(DD):
    """d² 链 + CompareScalar + GatherMask 的 UB 平面触碰数（每 pair 的 B = 平面数*4）"""
    p = 11 if DD == 2 else 18          # Adds/Mul/Add 三元组（L1242-L1251），无 FMA
    p += 1.03                          # CompareScalar: 读 d2 + 写 mask(NB/8 B)
    p += 1.05                          # GatherMask: 读 ix + 写 sel(nh lane)
    return p

def compute(c, NB):
    d = CELLS[c]; PR = d["P"] * NB
    npl = planes(d["DD"]); bpp = npl * 4.0
    cyc_port = bpp / UBP                       # cyc / pair
    cyc_issue = (6 if d["DD"] == 2 else 9) / LANE   # Adds,Mul,Adds,Mul,Add[,+3],Cmp
    t_port = PR * cyc_port / NC / F * 1e6
    t_issue = PR * cyc_issue / NC / F * 1e6
    return dict(pairs=PR, planes=npl, bpp=bpp, cyc_port=cyc_port, cyc_issue=cyc_issue,
                t_port=t_port, t_issue=t_issue)

def tail(c):
    d = CELLS[c]; return d["m"] * d["K"]       # RadiusPut/RadiusGridSink.Put 调用总次数 = m*K（恒等）

def show():
    print("=" * 108)
    print("A. 逐格基线：t / tbest / 分（两套 t）")
    print("=" * 108)
    for tag, T in (("v373", T_V373), ("v468", T_V468)):
        v = [score(t, tb) for t, tb in zip(T, TBEST)]
        print(f"  {tag}: " + " ".join(f"c{i+1}={T[i]:9.3f}({T[i]/TBEST[i]:5.2f}x,{v[i]:5.2f})"
                                      for i in range(8)) + f"  均分={sum(v)/8:5.2f}")

    print("\n" + "=" * 108)
    print("B. compulsory traffic（每格必过的 HBM 字节）与纯流量下界")
    print("=" * 108)
    hdr = f"{'格':<4}{'x读(下/上)':>20}{'y读':>11}{'out写':>12}{'合计(下/上)':>22}"
    for k in HBM_CASES: hdr += f"{k+'(µs)':>16}"
    print(hdr)
    rows = {}
    for c in CELLS:
        t = traffic(c); rows[c] = t
        s = f"{c:<4}{t['x_lo']/1e3:8.1f}/{t['x_hi']/1e3:8.1f}KB{t['y']/1e3:9.1f}KB{t['out']/1e6:9.2f}MB"
        s += f"{t['lo']/1e6:9.2f}/{t['hi']/1e6:.2f}MB"
        for k, bw in HBM_CASES.items():
            s += f"{t['lo']/bw*1e6:16.1f}"
        print(s)
    print("  ↑ x 读下界用 n_lo（c4/c5 的 n 不可知，只知区间），实际 x 已在 L2（n<=131071 ⇒ x<=1.05MB）")

    print("\n" + "=" * 108)
    print("C. 离流量下界的倍数（t / 纯流量下界，取 1.0 TB/s 档）")
    print("=" * 108)
    for c in CELLS:
        t = traffic(c)
        print(f"  {c}: v373 {T_V373['c4c5c6'.index(c)//2+3]*1 if False else 0:0.0f}" if False else "", end="")
    print(f"{'格':<4}{'v373 µs':>11}{'/下界':>10}{'v468 µs':>11}{'/下界':>10}{'tbest µs':>11}{'/下界':>10}")
    for c in CELLS:
        i = {"c4": 3, "c5": 4, "c6": 5}[c]
        t = traffic(c)
        print(f"{c:<4}{T_V373[i]:11.1f}{T_V373[i]/(t['lo']/1e6):10.0f}"
              f"{T_V468[i]:11.1f}{T_V468[i]/(t['lo']/1e6):10.0f}"
              f"{TBEST[i]:11.1f}{TBEST[i]/(t['lo']/1e6):10.0f}")

    print("\n" + "=" * 108)
    print("D. 纯算力下界（d² 链 + CompareScalar + GatherMask）")
    print("=" * 108)
    print(f"{'格':<4}{'NB':>6}{'pairs':>12}{'平面':>6}{'B/pair':>8}{'cyc/pair(port)':>16}"
          f"{'port µs':>10}{'issue µs':>10}{'实测 µs':>10}{'实测cyc/pair':>13}{'/port':>8}")
    NBof = {"c4": 2048, "c5": 2048, "c6": 512}
    for c in CELLS:
        k = compute(c, NBof[c]); i = {"c4": 3, "c5": 4, "c6": 5}[c]
        meas = T_V468[i] * 1e-6 * NC * F / k["pairs"]
        print(f"{c:<4}{NBof[c]:6d}{k['pairs']:12.3e}{k['planes']:6.2f}{k['bpp']:8.1f}"
              f"{k['cyc_port']:16.4f}{k['t_port']:10.1f}{k['t_issue']:10.1f}{T_V468[i]:10.1f}"
              f"{meas:13.3f}{meas/k['cyc_port']:8.2f}")

    print("\n" + "=" * 108)
    print("E. 写端下界与实测写端单价")
    print("=" * 108)
    print(f"{'格':<4}{'m·K 槽':>12}{'out MB':>9}{'DMA下界µs':>11}{'若15cyc/槽':>12}{'若30cyc/槽':>12}"
          f"{'实测µs':>9}{'哪一档自洽':>14}")
    for c in CELLS:
        d = CELLS[c]; sl = d["m"] * d["K"]; ob = 2 * sl * 8 / DMA_WR * 1e6
        c15 = sl * 15 / NC / F * 1e6; c30 = sl * 30 / NC / F * 1e6
        i = {"c4": 3, "c5": 4, "c6": 5}[c]
        tag = "15cyc" if c30 < T_V468[i] else "30cyc"
        print(f"{c:<4}{sl:12.3e}{2*sl*8/1e6:9.2f}{ob:11.1f}{c15:12.1f}{c30:12.1f}{T_V468[i]:9.1f}{tag:>14}")

    print("\n" + "=" * 108)
    print("F. 合成下界 = max(流量, 算力) + 写端DMA下界  ⇒  倍率与『砍半可行性』")
    print("=" * 108)
    print(f"{'格':<4}{'算力port':>11}{'写端DMA':>10}{'合成下界':>11}{'v468':>10}{'倍率':>8}{'砍半目标':>11}{'目标>下界?':>12}")
    for c in CELLS:
        k = compute(c, NBof[c]); tr = traffic(c)
        wr = 2 * tail(c) * 8 / DMA_WR * 1e6
        comp = max(tr["lo"] / 650e9 * 1e6, k["t_port"]) + wr
        i = {"c4": 3, "c5": 4, "c6": 5}[c]
        half = T_V468[i] / 2
        print(f"{c:<4}{k['t_port']:11.1f}{wr:10.1f}{comp:11.1f}{T_V468[i]:10.1f}"
              f"{T_V468[i]/comp:8.2f}{half:11.1f}{'YES' if half > comp else 'NO':>12}")

    print("\n" + "=" * 108)
    print("G. 分数敏感性（v468 基线；砍 X% 对均分的影响）")
    print("=" * 108)
    print(f"{'格':<4}{'t µs':>10}{'t/tbest':>9}{'现分':>8}{'-10%':>8}{'-20%':>8}{'-50%':>8}{'砍半=均分':>11}")
    for i, c in enumerate(["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]):
        base = score(T_V468[i], TBEST[i])
        d = []
        for f in (0.9, 0.8, 0.5):
            d.append(score(T_V468[i] * f, TBEST[i]) - base)
        print(f"{c:<4}{T_V468[i]:10.3f}{T_V468[i]/TBEST[i]:9.3f}{base:8.2f}"
              + "".join(f"{x:8.2f}" for x in d) + f"{d[2]/8:11.3f}")
    print("  (-10%/-20%/-50% 列 = 该格分数增量；'砍半=均分' = 该格砍半对 8 格均分的增量)")

    print("\n" + "=" * 108)
    print("H. 清 +0.5 均分门禁需要的单格加速倍数（score 反解）")
    print("=" * 108)
    for i, c in enumerate(["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]):
        s0 = score(T_V468[i], TBEST[i]); need = s0 + 4.0
        if need >= 100: print(f"  {c}: 不可达（现分 {s0:.2f} +4 >= 100）"); continue
        lam = 100.0 / need - 1.0
        ratio = math.exp(lam * math.log(1.5))          # 需要的最终 t/tbest
        tgt = TBEST[i] * ratio
        print(f"  {c}: 现分 {s0:5.2f} 需 t/tbest<={ratio:5.2f} ⇒ 加速 {T_V468[i]/ratio/TBEST[i]*ratio*0+ (T_V468[i]/tgt):5.3f}x"
              f"  ⇒ t {T_V468[i]:9.1f} → {tgt:9.1f} µs  （−{(1-tgt/T_V468[i])*100:5.1f}%）")

    print("\n" + "=" * 108)
    print("I. 为什么『压实后窄算』这条路数学上不划算（本报告最硬的一条）")
    print("=" * 108)
    for c in CELLS:
        d = CELLS[c]; NB = NBof[c]
        gm = NB / GATHER_LANE                       # 一次 GatherMask 覆盖整块的代价
        d2 = planes(d["DD"]) * 4.0 / UBP * NB       # 整块 d² 链 + cmp + gathermask 的 port 代价
        print(f"  {c}: NB={NB} 一次 GatherMask≈{gm:6.1f} cyc vs 整块 d² 链≈{d2:6.1f} cyc"
              f" ⇒ 1 次压实 = {gm/d2*100:5.1f}% 的 d² 链；要『先窄后算』至少 2 次压实 ⇒ "
              f"{2*gm/d2*100:5.0f}% 成本")


    print("\n" + "=" * 108)
    print("J. 候选 cycle 预算（每核每『查询-迭代』；迭代数 = P/40）")
    print("=" * 108)
    # 每查询循环里现存的 ordering 原语（radius.cpp L1233-L1290）
    ORD = [("L1235 SetFlag<S_V>", "可删：qy0/qy1 是标量写标量读，无跨 pipe 依赖"),
           ("L1236 WaitFlag<S_V>", "同上"),
           ("L1252 PipeBarrier<V>", "可删：d2 链与 CompareScalar 同 pipe 同缓冲（RAW 由队列保序）"),
           ("L1259 PipeBarrier<V>", "可删：与 L1271 重复，掩码 RAW 由 L1271 负责"),
           ("L1271 PipeBarrier<V>", "**必须保留**：CompareScalar 掩码 → GatherMask 的 RAW"),
           ("L1275 PipeBarrier<ALL>", "降级为 V_S 事件对（sel 写 → 标量读），ALL 会顺带排空 MTE2/MTE3")]
    print(f"{'格':<4}{'查询-迭代/核':>13}{'ordering原语':>13}{'可删':>6}{'@40cyc µs':>11}{'@100cyc µs':>13}"
          f"{'占实测':>9}{'砍后µs':>10}{'均分Δ':>8}")
    for c in CELLS:
        d = CELLS[c]; it = d["P"] / NC; i = {"c4": 3, "c5": 4, "c6": 5}[c]
        for cyc, tag in ((40.0, "40"), (100.0, "100")):
            save = it * 4.0 * cyc / F * 1e6
            pass
        s40 = it * 4.0 * 40.0 / F * 1e6; s100 = it * 4.0 * 100.0 / F * 1e6
        t40 = T_V468[i] - s40; sc40 = score(t40, TBEST[i]) - score(T_V468[i], TBEST[i])
        print(f"{c:<4}{it:13.0f}{len(ORD):13d}{4:6d}{s40:11.1f}{s100:13.1f}"
              f"{s40/T_V468[i]*100:8.1f}%{t40:10.1f}{sc40/8:8.3f}")
    print("  可删 4 个 / 保留 1 个 / 降级 1 个；c=单个 ordering 原语的真机代价（**未测**，40 与 100 两档并列）")
    print("  均分Δ = 单格分数增量 / 8；三格同改合计 =")
    for cyc in (40.0, 100.0):
        tot = 0.0
        for c in CELLS:
            i = {"c4": 3, "c5": 4, "c6": 5}[c]
            save = CELLS[c]["P"] / NC * 4.0 * cyc / F * 1e6
            tot += score(T_V468[i] - save, TBEST[i]) - score(T_V468[i], TBEST[i])
        print(f"    @{cyc:3.0f}cyc/原语 ⇒ 均分 +{tot/8:.3f}")

    print("\n" + "=" * 108)
    print("K. 候选 2（写端逐槽 13cyc → 30%）单独 / 与候选 1 叠加")
    print("=" * 108)
    print(f"{'格':<4}{'槽数':>11}{'13cyc/slot µs':>15}{'砍70%后省':>11}{'仅候选2':>9}{'Δ均分':>8}"
          f"{'1+2 叠加':>10}{'Δ均分':>8}")
    for c in CELLS:
        i = {"c4": 3, "c5": 4, "c6": 5}[c]
        t13 = tail(c) * 13.0 / NC / F * 1e6
        sv = t13 * 0.7
        t2 = T_V468[i] - sv
        t12 = T_V468[i] - sv - CELLS[c]["P"] / NC * 4.0 * 40.0 / F * 1e6
        print(f"{c:<4}{tail(c):11.3e}{t13:15.1f}{sv:11.1f}{t2:9.1f}"
              f"{(score(t2,TBEST[i])-score(T_V468[i],TBEST[i]))/8:8.3f}"
              f"{t12:10.1f}{(score(t12,TBEST[i])-score(T_V468[i],TBEST[i]))/8:8.3f}")

if __name__ == "__main__":
    show()
