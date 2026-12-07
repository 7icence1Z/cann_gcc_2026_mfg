# -*- coding: utf-8 -*-
# [scost] 只读计算 v2：口径 = v391-fillprobe 那发（对 c4 是构造性 no-op）作基线
import math
CY = 1803.0
TB = 203.301           # brief 的 tbest(c4)
T4 = 1565.207          # v391 的 c4（该发对 c4 no-op）
T4_512 = 3134.665      # v390
T5 = 1023.353
T5_512 = 2182.443
A = 15.0
D = T4_512 - T4
F13 = D / 3.0
print("c4: T=%.3f  D=%.3f  D/T=%.4f (%.1f%%)  D/3=%.3f" % (T4, D, D/T4, 100*D/T4, F13))
print("    ①+③/T = %.1f%%   ② = %.1f = %.1f%%   A=%.0f" % (100*F13/T4, T4-A-F13, 100*(T4-A-F13)/T4, A))
lanes = 8.193e6
lane4 = T4 - A - F13
rho = lane4*CY/lanes
print("    lane=%.1f us, lanes=%.3f e6, rho=%.4f cyc/lane (roofline D2 7instr=0.1094 -> %.2fx)"
      % (lane4, lanes/1e6, rho, rho/0.109375))
print("    理想 lane=%.1f us ; tbest=%.1f ; T/tbest=%.3f" % (lanes*0.109375/CY, TB, T4/TB))
print("    T = tbest %.0f + 多扫点 %.0f + 算得慢/固定 %.0f" % (TB, lanes*0.109375/CY-TB, T4-lanes*0.109375/CY))

print("\n== lead 问的方程表：T(2048)=B1*(c_over+2048*c_lane), T(512)=4*B1*(c_over+512*c_lane) ==")
print("  => c_over = D/(3*B1);  c_lane = (T/B1 - c_over)/2048*1803  [cyc/lane/块]")
print(" B1 | n 所在区间        | c_over us | c_lane cyc/lane | tau=c_lane/mc(62.5) | /0.1094")
for B1 in (1, 2, 4, 8, 16, 32, 44, 64, 128):
    co = D/(3.0*B1)
    cl = (T4/B1 - co)/2048.0*CY
    tau = cl/62.5
    nlo = (B1-1)*2048
    print(" %3d | (%6d,%6d] | %9.2f | %14.1f | %19.3f | %6.0fx"
          % (B1, nlo, B1*2048, co, cl, tau, tau/0.109375))
print(" 反解: tau>=0.1094(roofline) 需 B1>=%.1f (n>%d，超出 n<131072 上限 ⇒ 不可能)"
      % (D/(3.0*1)*0, 0))
print(" 解 B1: tau = ((T/B1)-(D/(3B1)))/2048*1803/62.5 = %.4f/B1 => B1 = %.2f/tau"
      % (((T4-D/3.0)*CY/2048.0/62.5), ((T4-D/3.0)*CY/2048.0/62.5)))

print("\n== c5（v391 已证满槽）==")
D5 = T5_512 - T5
print(" T=%.3f D=%.3f D/3=%.3f  lane=%.3f" % (T5, D5, D5/3.0, T5-A-D5/3.0))
for k5 in (64, 80, 100):
    print("  若 k5=%d: m_c5*64*rho3 = lane5 => 若 rho3 = rho*10/7 = %.4f => m_c5 = %.1f"
          % (k5, rho*10/7.0, (T5-A-D5/3.0)*CY/(131071*rho*10/7.0)))

print("\n== c4 的 k 可选集（E=160000 的约数，k>=64，tau<=4x roofline）==")
for k in (64, 80, 100, 128, 160):
    mc = 4000.0/k
    tau = rho*k/64.0/mc
    print("  k=%3d m=%6.0f m_c=%6.2f  rho=%.4f (=%.2fx roofline)  E=m*k=%d"
          % (k, 160000.0/k, mc, rho*k/64.0, rho*k/64.0/0.109375, 160000))

print("\n== 标量命中环 vs 块内 lane ==")
for gv in (10, 20, 30, 50):
    hit = 4000*gv/CY
    print("  GetValue=%2d cyc => 命中环 %5.1f us (%.1f%%) ; 相对理想 lane %.0f 的 %4.1f%%"
          % (gv, hit, 100*hit/T4, lanes*0.109375/CY, 100*hit/(lanes*0.109375/CY)))
print("  RadiusPut 本体的上界：v388 砍掉 37.5%% 的调用后 c4 +0.6%%（噪声内）=> <=~10 us")
print("  每块对照：lane/块 = 62.5*2048*7/64 = %.0f cyc = %.1f us ; 命中环/块 = 4000/64*gv"
      % (62.5*2048*7/64.0, 62.5*2048*7/64.0/CY))

print("\n== 探针预测 ==")
print(" P-线性(tile=1024): T(1024) = T + D/3 = %.2f us （若 ~%.0f 则块数不线性，523us 必须撤回）"
      % (T4+F13, T4))
print(" P-粗筛: rho->0.0505 (只砍指令) => lane=%.0f, T=%.0f, %.2fx, 分 %.1f (+%.2f 均分)"
      % (lanes*0.0505/CY, A+F13+lanes*0.0505/CY, T4/(A+F13+lanes*0.0505/CY),
         100/(1+math.log((A+F13+lanes*0.0505/CY)/TB)/math.log(1.5)),
         (100/(1+math.log((A+F13+lanes*0.0505/CY)/TB)/math.log(1.5))-16.57)/8))
cut = 0.0505+0.10
print("        保守(只砍一半): rho=%.3f => T=%.0f, %.2fx, 分 %.1f (+%.2f)"
      % (cut, A+F13+lanes*cut/CY, T4/(A+F13+lanes*cut/CY),
         100/(1+math.log((A+F13+lanes*cut/CY)/TB)/math.log(1.5)),
         (100/(1+math.log((A+F13+lanes*cut/CY)/TB)/math.log(1.5))-16.57)/8))
print(" 现状 c4 分 = %.2f" % (100/(1+math.log(T4/TB)/math.log(1.5))))
for B1 in (64, 44, 33):
    print(" B1=%d: tau=%.3f => 每点慢 %.2fx" % (B1, (((T4-D/(3.0*B1))/B1)*CY/2048.0/62.5), (((T4-D/(3.0*B1))/B1)*CY/2048.0/62.5)/0.109375))
