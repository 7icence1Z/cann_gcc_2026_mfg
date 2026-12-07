# -*- coding: utf-8 -*-
"""c3rest: c3 剩余段的逐项账户 / 两端算分（纯算术，无 IO 依赖）。
用法: python -B build/cb01/c3rest/_acct.py
所有价格的出处写在 price() 的注释里；本脚本只做算术与一致性校验。
"""
import math

F = 1.803e9              # Hz，判题机
B = 40                   # blockDim（ms 三格；budget §2.4）
T_US = 69.754            # c3 现行读数 µs（v940 基线，judge）
TBEST = 32.367           # c3 的 tbest（build/_read_shot.py 那一套，勿抄旧文档）
M = 1252.0               # c3 查询数（= 4018 反解值；budget 给 1250 [1190,1256]）
P = 2585.0               # (查询,块) 对数（v438-pchunk 反解，[UNVERIFIED-2]）
NB = 2048                # v940 L949: c3 = D2 ∧ fp16 ∧ k>=64 ⇒ 2048（无 4096 路径）
K = 64                   # k（c3 的 K 档；h≈37 < k 见 v534/h 实测）
SLOTS = K                # 每查询槽数 = k

def score(t):
    return 100.0 / (1.0 + math.log(t / TBEST) / math.log(1.5))

cyc_per_core = T_US * 1e-6 * F
body = cyc_per_core * B / M          # cycle/查询
q_per_core = M / B
pair_per_core = P / B
bq = P / M
blk_iter_core = 3.20                 # 块迭代/核（c3scan §7，r=34 口径）
slot_per_core = M * K / B

def line(name, lo, mid, hi, unit_src):
    return (name, lo, mid, hi, unit_src)

def show(rows):
    print("%-30s %8s %8s %8s  %s" % ("项", "下界", "中心", "上界", "单价出处"))
    L = M_ = H = 0.0
    for n, lo, mid, hi, src in rows:
        print("%-30s %8.0f %8.0f %8.0f  %s" % (n, lo, mid, hi, src))
        L += lo; M_ += mid; H += hi
    print("%-30s %8.0f %8.0f %8.0f  实测体 %0.0f" % ("合计", L, M_, H, body))
    print("%-30s %+8.1f%% %+7.1f%% %+7.1f%%" % ("闭合残差", 100*(L/body-1), 100*(M_/body-1), 100*(H/body-1)))
    return L, M_, H

print("=" * 100)
print("0. 换算")
print("  每核周期 = %.0f  (%.3f µs × %.3f GHz)" % (cyc_per_core, T_US, F/1e9))
print("  每查询体 = %.1f cycle  (m=%.0f ⇒ 与题面 4018 差 %+.1f%%)" % (body, M, 100*(body/4018-1)))
print("  每核查询 = %.2f   每核对数 = %.2f   bq = %.3f   每核槽 = %.0f" % (q_per_core, pair_per_core, bq, slot_per_core))
print("  基线分 = %.2f   t/tbest = %.4f" % (score(T_US), T_US/TBEST))

print("=" * 100)
print("1. 残差 1260 的逐项账户（cycle/查询）")
# ① 入口: t0(40) = 3.466+0.0812*40 = 6.714 µs（v579 B=1 3.547 / v578 B=48 9.250 三点拟合，AGENTS §0.1）
t0 = 3.466 + 0.0812 * B
entry = t0 * 1e-6 * F / q_per_core             # µs -> cycle/core -> /q
# ② 造表: ntab=min(n,NB)=2048 ⇒ 1024 次 int64 SetValue（L1081-1085）；SetValue 6.4~9.7 cycle（devlab 差分）
tab_lo, tab_mid, tab_hi = 1024*6.4/q_per_core, 1024*9.5/q_per_core, 1024*13.0/q_per_core
# ③ 每查询序言/收尾: 4 SetValue + 2 次 GM 半字读 + 每对 5 次 UB 标量读
ub = 8.5
_lo = (4*ub + 2*0.0 + 5*bq*ub)
_mid = (4*ub + 2*100.0 + 5*bq*ub)     # GM 标量读按流水价 100（FACTS L604：650 次裸 GM 读不构成成本）
_hi = (4*ub + 2*280.0 + 5*bq*ub)      # 若按依赖链价 280（FACTS §22.2）
prof = (_lo, _mid, _hi)
# ④ 每块解交错: 0.85 µs/块（devlab speed2/c3.md §1.3），摊 3.2 块迭代/核
load_mid = 0.85 * 1e-6 * F * blk_iter_core / q_per_core
load_lo = 0.9 * 64 * bq / 1.0          # c3x ⑤ 0.9 cyc/槽
load_hi = 0.85 * 1e-6 * F * 2 * blk_iter_core / q_per_core   # ×2 若 3 Gather/Cast 全按上界
# ⑤ flush: 2×16 KB/核 ÷ 400 GB/s
flush = (2*16*1024/400e9)*F/q_per_core
# ⑥ 向量并发: 2×4096 lane Duplicate /核
dup = 2*4096*0.0156/q_per_core, 2*4096*0.036/q_per_core
resid = [
    line("入口/块税 t0(40)=6.71µs", entry, entry, entry, "v579/v578 三点拟合（每核固定，B 冻结）"),
    line("造表 1024×SetValue", tab_lo, tab_mid, tab_hi, "L1081 + devlab 6.4~9.7 cyc/次"),
    line("每查询序言/收尾(标量)", *prof, "4 SetValue + 2 GM 读 + 5×bq UB 读"),
    line("每块解交错(Cast+2Gather+DMA)", load_lo, load_mid, load_hi, "devlab 0.85 µs/块 / c3x 0.9 cyc/槽"),
    line("flush 2×DataCopyPad", flush, flush, flush, "32 KB/核 ÷ 400 GB/s"),
    line("并发 Duplicate 2×4096", dup[0], dup[0], dup[1], "lane 吞吐 0.0156~0.036"),
]
L1, M1, H1 = show(resid)
print("  ⇒ 残差 1260 的账户 = %.0f..%.0f（中心 %.0f）；题面残差 %.0f" % (L1, H1, M1, 4018-979-1779))

print("=" * 100)
print("2. 三段划分的两端算分（体 %0.0f，bq=%.3f，al=%d）" % (body, bq, NB))
def endpoint(x_body, tag):
    t = T_US * x_body / body
    s = score(t)
    print("  %-34s 体 %5.0f → t %7.2f µs → 单格 %5.2f → 均分 %+5.2f"
          % (tag, x_body, t, s, (s - score(T_US))/8))
    return t, s
endpoint(4018, "题面口径基线 4018")
endpoint(body, "本脚本基线")
# 扫描段: 6 op × 73 + GatherMask 44 + 屏障
scan_law = bq * (6*73 + 44 + 3)
scan_dev = bq * 665                      # devlab n 轴差分 0.369 µs/对
print("  扫描段: 价律 %.0f / devlab 差分 %.0f  cycle/查询（差 %.0f%%）" % (scan_law, scan_dev, 100*(scan_dev/scan_law-1)))
hit = 1779.0
print("  两段之和 %.0f..%.0f ⇒ 残差 %.0f..%.0f（不是 0）" % (scan_law+hit, scan_dev+hit, 4018-(scan_dev+hit), 4018-(scan_law+hit)))

print("=" * 100)
print("3. Q5 两端算分：把 460 cycle/查询 定为 +0.5 均分的门槛")
bar_t = TBEST * math.exp(math.log(1.5) * (100/ (score(T_US)+4.0*(8)/1.0*0) - 1))
# 直接反解: score>=score0+4.0
s0 = score(T_US)
bar_t = TBEST * math.exp((100/(s0+4.0) - 1) * math.log(1.5))
bar_body = body * bar_t / T_US
print("  需要 t ≤ %.2f µs（单格 %.2f）⇒ 体 ≤ %.0f ⇒ 省 ≥ %.0f cycle/查询" % (bar_t, s0+4.0, bar_body, body-bar_body))
cands = [
    ("扫描 6 op→5 op（不成立，5 已是 D=2 最少）", body - bq*73),
    ("扫描价 665→482（不是机制，是改账）", body - (scan_dev-scan_law)),
    ("残差全部清零 %.0f→0" % (4018-979-1779), body - (4018-979-1779)),
    ("序言 322→40（y 改 UB 批量读）", body - (prof[1]-40)),
    ("每块解交错 %.0f→0" % load_mid, body - load_mid),
    ("序言+解交错 同时归零（%.0f）" % (prof[1]+load_mid), body - prof[1] - load_mid),
    ("序言(上界 682)+解交错(上界 340)", body - 682 - 340),
    ("命中槽 28→10 cyc/槽（c3x2 领地，不在我这）", body - (1779 - 64*10)),
    ("命中槽 28→0（天花板）", body - 1779),
]
for tag, xb in cands:
    t, s = endpoint(xb, tag)

print("=" * 100)
print("4. Q4 价律: max(73, lanes×0.0156)（FACTS §29.2）vs max(73, lanes×0.036)（题面）")
for al in (512, 1024, 2048, 4096, 8192):
    print("  al=%5d  0.0156律 %6.1f   0.036律 %6.1f" % (al, max(73, al*0.0156), max(73, al*0.036)))
print("  交接点: 0.0156 → %d lane ; 0.036 → %d lane" % (73/0.0156, 73/0.036))
vop = bq * 6 * max(73, NB*0.0156)
print("  向量 op 下界 = bq×6×73 = %.0f = %.1f%% 的体" % (vop, 100*vop/body))
al_impl = body / (bq * 6 * 0.036)
print("  若强行把整条体拟合到 lane 律 ⇒ al_impl = %.0f lane = 真实 al 的 %.2f×" % (al_impl, al_impl/NB))
print("  同理 0.0156 口径 ⇒ al_impl = %.0f lane = %.2f×" % (body/(bq*6*0.0156), body/(bq*6*0.0156)/NB))
print("  c3scan 的 0.0385 cyc/lane = 979/bq/%d/6 = %.4f  ← 是 73.7/2048 的商，不是吞吐测量"
      % (NB, 979/bq/NB/6))
print("=" * 100)
