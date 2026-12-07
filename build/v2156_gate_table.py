# -*- coding: utf-8 -*-
import io, math, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

B   = 40                 # 判题 c6 核数（AGENTS §4(b)：ms 三格 = 40）
T0  = 3.547 + 20*0.0     # 不算，直接用下式
T0B = 12.357             # t0(40) 判题机实测（3.547 + 20*0.363*... 实测点 6b08453f）
PREP= 1.381
CPQ_VS  = 1240           # 每查询固定的 V->S + 掩码压实
CPQ_BLK = 329            # 每个 512-lane 块访问（1317 cycle / 2048 lane * 512）
F       = 2000.0         # MHz
SV_GAIN = 480            # 省下一个 512 块
BUILD   = 50             # 建表 cycle/点

def nu_of(n):  return (n + 511)//512
def t_pred(n, m, nu=None):
    nu  = nu or nu_of(n)
    nq  = (m + B - 1)//B
    cyc = CPQ_VS + nu*CPQ_BLK
    return T0B + PREP + nq*cyc/F

def gate(n, m, sv, nu=None):
    nu = nu or nu_of(n)
    nq = (m + B - 1)//B
    need = n*BUILD/(SV_GAIN*sv) if sv > 0 else 1e18
    return nq, need, (nq >= need), (nq*sv*SV_GAIN)/(n*BUILD)

print('='*112)
print('【一】把测得的 190.7 µs 反解成 m（唯一能自洽的那一档），再看门')
print('      T = t0(40) 12.357 + prep 1.381 + ceil(m/40)*(1240 + nu*329)/2000 µs')
print('='*112)
print('  n      nu   每查询cycle  每查询µs   反解 nq   ⇒ m      (m 取整到 40 的倍数)')
for n in (512,1024,2048,4096,6144,8192):
    nu = nu_of(n); cyc = CPQ_VS + nu*CPQ_BLK
    nq = (190.7 - T0B - PREP)*F/cyc
    print('  %-6d %-4d %-12d %-10.3f %-8.1f %-6d'
          % (n, nu, cyc, cyc/F, nq, int(round(nq))*B))

print()
print('='*112)
print('【二】按上表反解出的 m，逐个 n 算门（稀疏判题数据 ⇒ sv 取 3 档：nu-1 最乐观 / nu/2 / 2）')
print('='*112)
print('  n      nu   m(反解) nq    sv=nu-1: 比值 判定        sv=nu/2: 比值 判定      T_pred   190.7?')
for n in (512,1024,2048,4096,6144,8192):
    nu = nu_of(n); cyc = CPQ_VS + nu*CPQ_BLK
    nq = int(round((190.7 - T0B - PREP)*F/cyc))
    m  = max(1, nq)*B
    row = '  %-6d %-4d %-7d %-5d' % (n, nu, m, nq)
    for sv in (max(1,nu-1), max(1,nu//2), 2):
        _, need, ok, ratio = gate(n, m, sv, nu)
        row += '  %-6.2f %-10s' % (ratio, ('TRUE' if ok else 'false'))
    row += '  %-8.1f %s' % (t_pred(n, m, nu), 'YES' if abs(t_pred(n,m,nu)-190.7) < 8 else 'no')
    print(row)

print()
print('='*112)
print('【三】lead 点名要的格子：n=4096/8192, m=4000/8000/16000, bn=40（sv=nu-1 最乐观）')
print('='*112)
print('  n      m      nq    sv   nq*sv*480     n*50      比值   判定    T_pred(µs)  与190.7 µs 相容?')
BAD = []
for n in (4096, 8192):
    nu = nu_of(n); sv = nu-1
    for m in (4000, 8000, 16000):
        nq, need, ok, ratio = gate(n, m, sv, nu)
        tp = t_pred(n, m, nu)
        comp = 'YES' if abs(tp-190.7) < 0.25*190.7 else 'NO(%.0f× 于实测)' % (tp/190.7)
        if abs(tp-190.7) >= 0.25*190.7: BAD.append((n,m,tp))
        print('  %-6d %-6d %-5d %-4d %-13d %-10d %-7.2f %-6s %-11.1f %s'
              % (n, m, nq, sv, nq*sv*SV_GAIN, n*BUILD, ratio, 'TRUE' if ok else 'false', tp, comp))

print()
print('='*112)
print('【四】关键判决：门在"能被 190.7 µs 解释"的 m 上到底开不开')
print('='*112)
for n in (512,1024,2048,4096,6144,8192):
    nu = nu_of(n); cyc = CPQ_VS + nu*CPQ_BLK
    nq = int(round((190.7 - T0B - PREP)*F/cyc))
    m  = max(1,nq)*B; sv = max(1,nu-1)
    _, need, ok, ratio = gate(n, m, sv, nu)
    verdict = ('开（余量 %.0f%%）' % ((ratio-1)*100)) if ok else ('**关**（差 %.0f%%）' % ((1-ratio)*100))
    print('  n=%-5d nu=%-3d m≈%-6d nq=%-4d sv=%-3d 比值=%.2f  ⇒ %s'
          % (n, nu, m, nq, sv, ratio, verdict))
