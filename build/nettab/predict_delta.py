# -*- coding: utf-8 -*-
"""v2561-nettab: Δ 预登记（四步计分：t/tbest -> /ln1.5 -> +1 -> 100/）。

模型（唯一依据 = 本包要检验的判题读数「造表成本按 op 条数计价」）：
    每个造表向量 op（`Adds`/`Cast`）      ≈ 0.10 µs   [判题机实测：v2556(12 op) vs v2557(18 op) 归一同 c2 后 6 op = 0.60 µs]
    每条 `SetValue`（S pipe, 7.4 cycle）  ≈ 0.0037 µs
    每道 `PipeBarrier<PIPE_V>`（1.04 cycle）≈ 0.0005 µs
每核 prep 的净值：c1(nvu=448, DD=3) 删 6 `Adds<int32>` + 8 `SetValue<int32>`，加 1 `Cast` + 1 barrier
                  c7(nvu=1025, DD=3) 删 8 `Adds<int32>` + 8 `SetValue<int32>`，加 1 `Cast` + 1 barrier
                  c2/c8(DD=2) 代码路径逐字节不变 ⇒ Δ=0
"""
import math

TBEST = [5.130, 4.450, 30.554, 77.606, 58.199, 30.931, 5.197, 4.507]
L15 = math.log(1.5)
BASE = {'c1': 6.854, 'c2': 6.674, 'c7': 7.287, 'c8': 7.024}
IDX = {'c1': 0, 'c2': 1, 'c7': 6, 'c8': 7}
CELLS = ['c1', 'c2', 'c7', 'c8']
DELADDS = {'c1': 6, 'c2': 0, 'c7': 8, 'c8': 0}
P_OP, P_SETV, P_BAR = 0.10, 0.0037, 0.0005


def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / L15)


def dmu(c, f=1.0):
    if DELADDS[c] == 0:
        return 0.0
    return f * (-P_OP * DELADDS[c] + P_OP * 1.0 - P_SETV * 8 + P_BAR * 1)


def table(f=1.0):
    out = []
    for c in CELLS:
        tb, t0 = TBEST[IDX[c]], BASE[c]
        d = dmu(c, f)
        t1 = t0 + d
        s0, s1 = sc(t0, tb), sc(t1, tb)
        out.append((c, t0, t1, d, s0, s1, s1 - s0, (s1 - s0) / 8.0))
    return out


rows = table()
print("%-3s %8s %8s %8s %10s %10s %9s %9s" % ('cell', 't0', 't1', 'd_mu', 'score0', 'score1', '单格d分', '均分d分'))
for r in rows:
    print("%-3s %8.3f %8.3f %+8.3f %10.3f %10.3f %+9.3f %+9.3f" % r)
print("Δ均分合计（c1/c2/c7/c8；c3-c6 判为不动）= %+.3f" % sum(r[7] for r in rows))
print()
print("敏感度（op 单价换成 0.06 / 0.14 µs，兑现率折算同一件事）：")
for f, tag in ((0.6, '×0.6'), (1.0, '×1.0'), (1.4, '×1.4')):
    print("   op 单价 %s ⇒ Δ均分 %+.3f ，c1 %+.3f µs / c7 %+.3f µs"
          % (tag, sum(r[7] for r in table(f)), dmu('c1', f), dmu('c7', f)))
print()
print("窗口项（预登记：c2 若漂 > +3%，四格 µs 一律按 c2 比值 k 归一后再比）：")
for k in (1.00, 1.03, 1.06):
    s = 0.0
    for c in CELLS:
        tb = TBEST[IDX[c]]
        t0 = BASE[c] * k
        t1 = (BASE[c] + dmu(c)) * k
        s += (sc(t1, tb) - sc(t0, tb)) / 8.0
    print("   k=%.2f ⇒ Δ均分 %+.3f" % (k, s))
