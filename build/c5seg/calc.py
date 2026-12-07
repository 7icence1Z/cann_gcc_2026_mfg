# -*- coding: utf-8 -*-
# c5 账本：只做算术，不碰任何既有文件。输出纯 ASCII，供 REPORT.md 抄。
GHz = 1.803e9
def cyc(us): return us * GHz / 1e6      # us -> cycles at 1.803 GHz (1 us = 1803 cycles)
def us_of(c): return c * 1e6 / GHz

t_me, t_t0, t_best = 193.203, 12.357, 58.754
m, bn = 5100, 40
al, Gs, C = 960, 24, 576          # c5 池宽（模型）/ 格数 / 格容量
n = 61440
cells_pc = C / bn                  # 每核格数
nq_pc = m / bn                     # 每核查询数
qn_cell = nq_pc / cells_pc         # 每格查询数
pts_cell = n / C                   # 每格点数
pool = 9 * pts_cell                # 3x3 邻域池（模型）

wall = cyc(t_me); t0c = cyc(t_t0); body = wall - t0c
pq = body * bn / m
best_body = cyc(t_best - t_t0); best_pq = best_body * bn / m

print("cells/core %.2f  nq/core %.2f  qn/cell %.2f  pts/cell %.2f  pool %.1f" % (cells_pc, nq_pc, qn_cell, pts_cell, pool))
print("wall %.1f  t0 %.1f  body %.1f  pq %.1f" % (wall, t0c, body, pq))
print("best_body %.1f  best_pq %.1f  ratio %.3f" % (best_body, best_pq, pq / best_pq))

# ---- 桶（每查询）----
FLOOR = 73.0
nb = min(16, 4096 // al); nb = max(1, nb)          # TbB = pcap/as
print("TbB nb =", nb)
pool_fill_desc = 3 * cells_pc / nq_pc              # 池面 x/y/j
qblk_desc = 3 / nq_pc                              # 查询块 3 面（qblk=128 覆盖全核 127 条）
rowwrite = 1.0                                     # 整行 DataCopyPad 1/查询
issue = (pool_fill_desc + qblk_desc) * FLOOR
writeback = rowwrite * FLOOR
scan = 2 * FLOOR + (FLOOR + FLOOR + FLOOR) / nb    # 2 Adds(al) + Mul/Add/Compare 按批摊
compress = FLOOR                                   # GatherMask 1/查询
assembly = 2 * FLOOR / nb                          # Duplicate(-1) + Cast，按批摊
sortcell = 20 * FLOOR / qn_cell                    # 整池排序 ~20 op/格
scalar = 120.0
barrier = 10.0
buckets = [("发射(池装填+查询块 DMA)", issue), ("扫描(距离算术+比较)", scan),
           ("压实(GatherMask)", compress), ("整行装配(Duplicate+Cast)", assembly),
           ("写回(整行 DataCopyPad)", writeback), ("池排序(RadiusSortPoolG,每格)", sortcell),
           ("标量(UB/GM 逐命中与查询侧)", scalar), ("屏障/同步", barrier)]
named = sum(v for _, v in buckets)
for k, v in buckets: print("  %-34s %7.1f  %5.1f%%" % (k, v, 100 * v / pq))
resid = pq - named
print("named %.1f (%.1f%%)  resid %.1f (%.1f%%)" % (named, 100 * named / pq, resid, 100 * resid / pq))
dep = 6 * 31
print("dep layers 6*31=%d -> named%% %.1f  resid%% %.1f" % (dep, 100 * (named + dep) / pq, 100 * (pq - named - dep) / pq))

# ---- 四步法 ----
def score(t, tb):
    import math
    r = t / tb; s = 100.0 / (1 + math.log(r) / math.log(1.5))
    return r, s
def four(t, tb, tag):
    r, s = score(t, tb)
    print("  %-26s t=%8.3f  ratio=%.4f  ln=%.5f  /0.405465=%.4f  +1=%.4f  100/=%.3f 单格 %+.3f 均分 %+.3f"
          % (tag, t, r, __import__("math").log(r), __import__("math").log(r)/0.405465,
             __import__("math").log(r)/0.405465+1, s, s - score(t_me, t_best)[1],
             (s - score(t_me, t_best)[1]) / 8))
print("score ladder (tbest=%.3f):" % t_best)
four(t_me, t_best, "现状")
def t_of(tag_body_pq):
    return us_of(t0c + tag_body_pq * m / bn)
four(t_of(resid), t_best, "全部具名构件归零")
four(t_of(resid + sortcell + scalar), t_best, "只删池排序+标量")
four(t_of(pq - issue), t_best, "发射归零(可实现的cap)")
# 发炮门：+0.5 均分 => 单格 +4.0
import math
s_now = score(t_me, t_best)[1]
t_door = t_best * math.exp((100.0/(s_now+4.0) - 1) * math.log(1.5))
print("发炮门(+0.5均分): 单格 %.3f -> %.3f ; t <= %.2f us (%.2f%%)"
      % (s_now, s_now + 4.0, t_door, 100*(t_door/t_me - 1)))
del_cycle = (cyc(t_me) - cyc(t_door)) * bn / m
print("  需删 cycle/查询 = %.1f" % del_cycle)
print("  占机身 %.1f%% / 占具名 %.1f%%" % (100*(del_cycle*m/bn)/body, 100*del_cycle/named))
