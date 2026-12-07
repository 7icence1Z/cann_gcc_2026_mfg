# -*- coding: utf-8 -*-
"""v2397 用：把 c6 序言两条标量直方图的账算死（纯算术，不跑 NPU）。

来源（`ops/radius/v2335-us4-fma/op_kernel/radius.cpp`，行号已核对）：
  L4241-4244  q0r/q1r/q0/q1, p0/p1, npt, nq
  L4240       qa = kAln ? (kk 偶 ? 2 : 4) : 1
  L4219-4220  kW = ((k&7)!=0), kAln = ((k&3)!=0)
  L4264       haloG = false  ⇒ useHalo = false ⇒ cidBase = 0
  L4510       cidCache = (npt + nq <= pcap - cidBase)
  L4540-4554 点直方图：for st: pblk 步（len = min(rem, pblk)）
  L4558-4573 查询直方图：同上
  L4549-4553 内层 4 次 UB 标量访问（cidA 读 / cAcc 读 / cAcc 写 / cidP 写[cidCache 时]）
  L3624 pblk = 512；L3618 pcap = 4096（DD=2）
"""
import io
import math

N = 5184          # c6 判题 n
M = 15232         # c6 判题 m
KK = 17
NK = 40           # 判题 blockDim(ms 格 blockDim=40)
PB = 512          # pblk
PCAP = 4096       # pcap

kW = (KK & 7) != 0
kAln = (KK & 3) != 0
qa = ((2 if (KK % 2 == 0) else 4) if kAln else 1)

rows = []
for bid in range(NK):
    q0r, q1r = M * bid // NK, M * (bid + 1) // NK
    q0 = (q0r // qa) * qa
    q1 = M if bid == NK - 1 else (q1r // qa) * qa
    p0, p1 = N * bid // NK, N * (bid + 1) // NK
    npt, nq = p1 - p0, q1 - q0
    cache = (npt + nq) <= (PCAP - 0)
    rows.append((bid, npt, nq, cache))

npt_t = sum(r[1] for r in rows)
nq_t = sum(r[2] for r in rows)
iters = [r[1] + r[2] for r in rows]
caches = [r[3] for r in rows]
trips_p = [math.ceil(r[1] / PB) for r in rows]
trips_q = [math.ceil(r[2] / PB) for r in rows]

print('==== c6 (n=%d m=%d k=%d) 序言标量直方图账 ====' % (N, M, KK))
print('kW=%s kAln=%s qa=%d  pblk=%d  pcap=%d  useHalo=False(cidBase=0)' % (kW, kAln, qa, PB, PCAP))
print('Σnpt=%d（==n %s）  Σnq=%d（==m %s）' % (npt_t, npt_t == N, nq_t, nq_t == M))
print('npt/核: min=%d max=%d 均值=%.2f' % (min(r[1] for r in rows), max(r[1] for r in rows), npt_t / NK))
print('nq /核: min=%d max=%d 均值=%.2f' % (min(r[2] for r in rows), max(r[2] for r in rows), nq_t / NK))
print('cidCache 命中核数 = %d/40  ⇒ 内层标量访问 = %d 次/迭代（4）或 3 次（若逃）'
      % (sum(1 for c in caches if c), 4 if all(caches) else 3))
print('点循环 trip 数/核: %s' % sorted(set(trips_p)))
print('查询循环 trip 数/核: %s' % sorted(set(trips_q)))
print('内层总迭代/核: min=%d max=%d 均值=%.2f  (Σ/40 = %.2f)' % (min(iters), max(iters), sum(iters) / NK, sum(iters) / NK))
print('内层总迭代（全体 40 核）= %d' % sum(iters))
print('每核标量 UB 访问 = 迭代×4 = %.0f 次' % (sum(iters) / NK * 4))
print()

SC = 4                    # 每次迭代的 UB 标量访问数（cidA 读 + cAcc 读 + cAcc 写 + cidP 写）
CYC_PER_ACC = 7.4         # 本仓口径：UB 标量访问 7.4 cycle（半径 v867 注释）
CHAIN = 143.0             # 依赖链口径：每个依赖 op 143 cycle
MEAS = [333265.0, 337500.0]   # 每核实测 cycle（本仓探针 / 主控给的读数）
it_core = sum(iters) / NK

print('每核实测 cycle：%s' % MEAS)
for meas in MEAS:
    lo = it_core * SC * CYC_PER_ACC
    mid = it_core * 3 * CYC_PER_ACC
    ch2 = it_core * 2 * CHAIN
    ch3 = it_core * 3 * CHAIN
    ch4 = it_core * 4 * CHAIN
    print('  在 %.0f cycle/核 下：' % meas)
    print('    纯吞吐 4×7.4 = %8.0f cycle = %5.1f %%   （主控口径 3×7.4：%8.0f = %5.1f %%）'
          % (lo, 100 * lo / meas, mid, 100 * mid / meas))
    print('    依赖链 2×143 = %7.0f = %5.1f %%   3×143 = %7.0f = %5.1f %%   4×143 = %7.0f = %5.1f %%'
          % (ch2, 100 * ch2 / meas, ch3, 100 * ch3 / meas, ch4, 100 * ch4 / meas))
print()

# ---- 反解表：直方图占 X %% ⇒ c6 应该是多少 µs / 多少分 ----
TB6 = 31.061
BASE_US = 187.5
CY_US = MEAS[1] / BASE_US      # cycle / µs（每核）


def score(t):
    return 100.0 / (1.0 + math.log(t / TB6) / math.log(1.5))


print('cycle/µs = %.1f（= %.0f cycle/核 ÷ %.1f µs）' % (CY_US, MEAS[1], BASE_US))
print('基线 c6 = %.1f µs ⇒ 单格分 %.2f；删掉占比 X 的直方图后：' % (BASE_US, score(BASE_US)))
print()
print('| X %% | c6 µs | 省下 µs | cycle/核(应剩) | c6 单格分 | 相对基线 +分 | 折均分(+分/8) |')
print('|---:|---:|---:|---:|---:|---:|---:|')
for x in [5, 10, 14, 20, 30, 40, 43, 50, 52, 60, 65, 79, 87]:
    t = BASE_US * (1 - x / 100.0)
    s = score(t)
    print('| %d | %.1f | %.1f | %.0f | %.2f | %+.2f | %+.2f |'
          % (x, t, BASE_US - t, MEAS[1] * (1 - x / 100.0), s, s - score(BASE_US), (s - score(BASE_US)) / 8.0))
print()
print('反解（从判题读回的 c6 µs 推 X）：')
for t in [40, 60, 70, 80, 90, 110, 130, 150, 160, 170, 180]:
    x = 100.0 * (1 - t / BASE_US)
    print('  c6 = %6.1f µs ⇒ X = %5.1f %%  （每迭代 %.0f cycle）' % (t, x, x / 100 * MEAS[1] / it_core))
