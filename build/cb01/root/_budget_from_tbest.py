# -*- coding: utf-8 -*-
"""从 tbest 反推对手的 cycle 预算：ms 三格到底还能不能做全量扫描。"""
F = 1.803e9      # Hz
CORES = 40
L_F32, L_F16 = 64, 128
TB = {'c4': 85.356, 'c5': 67.390, 'c6': 38.860}
V  = {'c4': 584.988, 'c5': 266.638, 'c6': 385.774}
FP16 = {'c4': False, 'c5': True, 'c6': False}
DD   = {'c4': 2, 'c5': 3, 'c6': 2}
M    = {'c4': None, 'c5': 5.1e3, 'c6': 52028.0}   # 只有 c6 是实测；c5 是 v438 的 ≈5.1e3

def ops_per_point(dd):
    # sub x dd, mul x dd, add x (dd-1), compare x 1
    return 2*dd + (dd-1) + 1

print('=== 每格在 tbest 时刻，全部 40 核总共能发多少个 cycle ===')
for k in TB:
    tot = CORES * TB[k]*1e-6 * F
    print('  %s  tbest=%8.3fµs  ⇒ 总预算 %10.0f core-cycle' % (k, TB[k], tot))

print('\n=== 若做「朴素全量扫描」，n 的上限是多少（超出即物理不可能）===')
for k in ['c6','c5','c4']:
    L = L_F16 if FP16[k] else L_F32
    P = ops_per_point(DD[k])
    budget = CORES * TB[k]*1e-6 * F
    if M[k] is None:
        for m in (3000, 4500, 6000):
            nmax = budget * L / (m * P)
            print('  %s  m=%-6d P=%d L=%3d ⇒ n ≤ %8.1f' % (k, m, P, L, nmax))
    else:
        nmax = budget * L / (M[k] * P)
        print('  %s  m=%-6.0f P=%d L=%3d ⇒ n ≤ %8.1f' % (k, M[k], P, L, nmax))

print('\n=== c6 已知 n 的四个候选值下，朴素全扫超预算几倍 ===')
budget6 = CORES * TB['c6']*1e-6 * F
P6 = ops_per_point(2); L6 = L_F32
for n in (1740, 2713, 5000, 7681):
    need = M['c6'] * n * P6 / L6
    print('  n=%-6d 需要 %10.0f cycle  ⇒ 超预算 %5.2f×  ⇒ 必须剪掉 ≥ %5.1f%% 的点-查询'
          % (n, need, need/budget6, 100*(1 - budget6/need)))

print('\n=== c6 机身拆分（FACTS §63: 587 = 57 候选 + 530 命中）===')
body = 587.0; cand = 57.0; hit = 530.0
t  = V['c6']*1e-6*F*CORES / 1300.7     # 每查询 cycle
print('  实测 每查询 = %.1f cycle（V=385.774µs，m/40=1300.7 查询/核）' % t)
print('  对手 每查询 = %.1f cycle（tbest=38.860µs）' % (TB['c6']*1e-6*F*CORES/1300.7))
print('  ⇒ 只把候选段 57 清零：机身 %.0f → %.0f，比值 %.2f× → %.2f×' %
      (body, body-cand, V['c6']/TB['c6'], (body-cand)/body*(V['c6']/TB['c6'])))
print('  ⇒ 32 个标量 GM 存换成 UB 存（省 32×(8.5-7.4)=35.2）：勉强')
print('  ⇒ 要接近 tbest，530 的命中段必须降到 ~%.0f cycle = 16 命中 %.2f cycle/命中' %
      (body*TB['c6']/V['c6'] - cand, (body*TB['c6']/V['c6'] - cand)/16))
