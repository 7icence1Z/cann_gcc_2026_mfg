# -*- coding: utf-8 -*-
"""给 v2073 门禁追加第 29 个用例：`n = 28673`（UB 恰好占满 192 512 B 的那个点）。

为什么值得一条用例：
  * `build/v2073_gate/ub_sweep.py` 的全整数穷举给出：本包在 `n = 28673`（`nblk = 15`）上
    `wEnd == 192512`，**正好等于 188 KB 硬顶**；
  * 而父包 `v2071` 的 `WSLOT4 = 2048`（写槽 32 768 B）比本包多占 16 384 B ⇒ 同一个 `n` 上
    父包 `wEnd > 192512` ⇒ 它会 **decline** 到 `RadiusGridScan`；
  * 也就是说这个点是"**本包新接受、父包拒绝**"的边界点 ⇒ 它同时验证
    ① 恰好占满 UB 不越界（1 个字都可能踩坏别的区）；② 新接受的形状与父包走另一条臂时输出仍逐字节相同。
"""
P = 'build/v2073_gate/gate_v2073_c3.py'
t = open(P, encoding='utf-8').read()

anchor = ("    # 截断/并列：lat=4 点阵（间距 0.5、每查询 ~37 个等距候选、same=1 ⇒ 大量 d2 并列）\n")
add = ("    # 硬顶：`n = 28673` 上本包 `wEnd` 恰好 == 192 512 B（父包在该点会 decline 到 GridScan）\n"
       "    ('c3-k8-n28673-cap',    28673,  800, 2,  8, 0.050, 1, 0, 0, 0, -1, 0, 1),\n")
assert t.count(anchor) == 1
t = t.replace(anchor, add + anchor)
open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('added case 29')
