# -*- coding: utf-8 -*-
# [scost] 只读计算：把 COST_MODEL.md 里每个数算一遍，防手算错
import math

F = 1.803e9          # Hz
CY = F / 1e6         # cycle per us
TBEST = [7.087, 5.350, 50.449, 203.301, 125.519, 112.717, 7.107, 5.177]
V373 = [22.340, 15.937, 92.935, 1554.194, 1024.237, 592.768, 22.053, 14.697]
V390 = [24.877, 18.867, 145.512, 3134.665, 2182.443, 475.959, 20.540, 13.403]
V381 = [None, None, 130.752, 3117.332, 2163.023, 469.022, None, None]

print("1 us = %.1f cycle   (CY)" % CY)

def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

print("\n== 第 1 项：一阶差分（v390 = 只改步长 2048->512）==")
print("case        T(2048)    T(512)     Delta     Delta/T   D/3(fix13)")
fix13 = {}
for i in (2, 3, 4, 5):
    T, T5 = V373[i], V390[i]
    d = T5 - T
    fix13[i+1] = d / 3.0
    print("c%-2d  %10.3f %10.3f %10.3f  %8.4f  %10.3f" % (i+1, T, T5, d, d / T, d / 3.0))

print("\n== v381 vs v390：只差一个造表长度（ntab 2048 vs 512）==")
for i in (2, 3, 4, 5):
    print("c%-2d  v381=%9.3f  v390=%9.3f  差=%6.3f us" % (i+1, V381[i], V390[i], V390[i]-V381[i]))
print("预测（4.9 ns/SetValue, 2x1536 次）= %.2f us" % (2*1536*4.9e-3))

print("\n== 第 3 项：c4 三项分解（E=160000 -> K=64 -> m=2500 -> m_c=62.5, B=64）==")
A_US = 15.0
for K in (64, 80, 100, 128, 160):
    E = 160000
    m = E / K
    mc = m / 40.0
    B = 64
    pairs = mc * B
    T = V373[3]
    lane = T - A_US - fix13[4]
    per_pair = lane * CY / pairs
    floor = 2048 * 7 / 64.0
    lanes = mc * 131071
    print(" K=%3d m=%7.1f m_c=%6.2f 对数=%7.0f lane=%8.1f us  /对=%7.1f cyc  floor=%6.1f 比=%5.2f  满扫 lane floor=%7.1f us  /tbest=%5.2f"
          % (K, m, mc, pairs, lane, per_pair, floor, per_pair/floor, lanes*0.109375/CY, lanes*0.109375/CY/TBEST[3]))

print("\n== c4 的 7 instr 地板 & 与 tbest 的分解 ==")
mc, B = 62.5, 64
pairs = mc * B
lanes = mc * 131071
floor_us = lanes * 0.109375 / CY
print("对数=%.0f  lane=%.0f  7instr 地板=%.1f us  (T/tbest=%.3f)" % (pairs, lanes, floor_us, V373[3]/TBEST[3]))
print("  T/地板 = %.3f  地板/tbest = %.3f  积 = %.3f" % (V373[3]/floor_us, floor_us/TBEST[3], V373[3]/TBEST[3]))
print("  分解: A=%.0f  ①+③=%.1f  ②=%.1f  和=%.1f" % (A_US, fix13[4], V373[3]-A_US-fix13[4], V373[3]))
lane_us = V373[3]-A_US-fix13[4]
print("  ② 超出 7instr 地板 = %.1f us (%.1f%%)" % (lane_us-floor_us, 100*(lane_us-floor_us)/V373[3]))
print("  c4 每对总价 = %.1f cyc； ③ = %.1f cyc/对  (假设 ①≈0)" % (V373[3]*CY/pairs, fix13[4]*CY/pairs))

print("\n== c5：同法（假设 B=64, 无提前退出）==")
mc5_grid = [x/2 for x in range(60, 122)]
lane5 = V373[4]-A_US-fix13[5]
print(" ①+③(c5) = %.2f us = %.0f cyc" % (fix13[5], fix13[5]*CY))
print(" ②+其余  = %.2f us" % lane5)
for mc_ in (38, 40, 45, 50, 55, 60):
    pp = lane5*CY/(64*mc_)
    print("   m_c=%4.1f (m=%6.0f)  m_c*B=%6.0f 对  lane/对=%7.1f cyc (D=3 地板=320, 比=%4.2f)  ①+③/对=%6.1f"
          % (mc_, 40*mc_, 64*mc_, pp, pp/320.0, fix13[5]*CY/(64*mc_)))

print("\n== c6 ==")
print(" Delta = %.3f us = %.0f cycle  (负号)" % (V390[5]-V373[5], (V390[5]-V373[5])*CY))
print(" 单查询最大 lane 节省 = (2048-512)=1536 lane = %.1f cyc" % (1536*7/64.0))
print(" 若 ①+③ 全靠 3x(D/3) 解释，Δ 应为正；要 Δ<0 须 c_f < 1536*7/64/3 = %.1f cyc" % (1536*7/64.0/3))
print(" 若 c_f 取 0：m_c >= %.0f  (m >= %.0f)" % (abs((V390[5]-V373[5])*CY)/(1536*7/64.0), 40*abs((V390[5]-V373[5])*CY)/(1536*7/64.0)))
print(" 造表差 6.94 us -> 2*(ntab-512)*r = 6.94us, r=4.9ns => ntab = %.0f" % (512 + 6.94e-3/2/4.9e-3*1000))

print("\n== 判据：两条路线的投影（[MODEL] 预测，不是读数）==")
print(" c4 现状 %.1f us, 分项 ②=%.0f ③=%.0f A=%.0f" % (V373[3], lane_us, fix13[4], A_US))
pre = lanes*3/64.0/CY                     # 1 轴 3 条指令预筛（全量）
surv = 0.025*lanes*7/64.0/CY              # 幸存 2.5% 走 7 条
print(" 路线1 低精度粗筛: lane=%.0f us (3instr 全量 %.0f + 2.5%% 幸存 %.0f), 总=%.0f us, 加速=%.2fx, 分=%.2f"
      % (pre+surv, pre, surv, A_US+fix13[4]+pre+surv, V373[3]/(A_US+fix13[4]+pre+surv),
         sc(A_US+fix13[4]+pre+surv, TBEST[3])))
bld = 131071*7/CY
print(" 路线2 标量建格(7cyc/点)=%.0f us => 总=%.0f us, 加速=%.2fx  (前提: 必须先有更便宜的重排)" % (bld, V373[3]+bld, V373[3]/(V373[3]+bld)))
bldv = 131071*1/CY
frac = 0.045
print(" 路线2' 向量建格(1cyc/点)=%.0f us + 只扫 %.1f%% 点 => 总=%.0f us, 加速=%.2fx, 分=%.2f"
      % (bldv, 100*frac, A_US+bldv+frac*(fix13[4]+lane_us), V373[3]/(A_US+bldv+frac*(fix13[4]+lane_us)),
         sc(A_US+bldv+frac*(fix13[4]+lane_us), TBEST[3])))
print(" 当前 c4 分 = %.2f" % sc(V373[3], TBEST[3]))

print("\n== 探针 P2（tile=1024）预测：块数线性 => T(1024) = T(2048) + D/3 = %.1f us" % (V373[3]+fix13[4]))
print("   若读到 ~1554 => 块数不线性计价，527 us 必须撤回")
