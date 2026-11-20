# -*- coding: utf-8 -*-
"""QUEUE_1120.md 追加 §7.10.15：v357 发前证伪 + v358 武装。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
n0 = len(t)

SEC = u"""
### §7.10.15 2026-11-20 07:40–07:57 · `v357-boxskip` **发前证伪撤炮** ⇒ 第 153 炮换成 `v358-gmask`（`GatherMask` 压实）

**① 撤炮（07:40，作业 `pwsh-762202a49b7646f5` 被杀，`build/_arm153.log` 从未生成 ⇒ 未发射、未烧额度）**

`v357-boxskip` 的机制 = 「进逐块扫描前先算球心到**本块坐标包围盒**的距离，`> rtest` 就跳过」。
离线模型（`build/_boxmodel.py` + `build/_boxmodel2.py`）给了两条：

| 检验 | 结果 |
|---|---|
| 等价性（盒距离 > r ⇒ 块内零命中） | **成立**，6 分布 × 7 个 r × 200×nblk 格里 **漏命中 = 0** |
| 收益 | **恒为 0**：块是 `[b·NB,(b+1)·NB)` **下标连续**分块，2048 个均匀随机点的包围盒 ≈ 整个域 ⇒ 跳过率 **0.000** |

实测包围盒（N=16384, D=3, E=12.9）：`mn[0]≈[0.001,0.010,0.002]`、`mx[0]≈[12.898,12.894,12.891]` ⇒ 盒 = 全域。
N 从 16384 扫到 1e6、D=2/3、邻居数目标 1/4/32 全部同结论 ⇒ 模型给 **0.35–0.48×（亏）**，而预算表还要 3N 次标量读。

**硬推论（本轮最值钱的一条）**：只要点是**下标序**而非**空间序**，任何"按块的坐标范围/层次裁剪"都无收益。
裁剪要先有**空间置换**，而置换装不进 UB 的大 n（`M·K≤4e6` + 第 152 炮时序反解 ⇒ c4/c5 `n ≥ 15200`）
⇒ **裁剪路线对 c4/c5 关闭**。全文 = [`ops/radius/v357-boxskip/NOTES.md`](../ops/radius/v357-boxskip/NOTES.md) §7。

**② 第 153 炮改成 `v358-gmask`（07:44 装好、07:43:19 门禁 PASS、07:57:00 武装）**

- kernel 92876 B / md5 `89A1B2A62281D3530BD210EBED8244BA`；`build/_syn342.py` ⇒ `rc=0 core=57926 B`；
  `pre_submit.py` ⇒ `RESULT: PASS 可以提交`（8 文件，105432 B）。
- 血统 = 第 152 炮**只换压实方式**：`nw(≤64)` 个掩码字的标量扫 → **官方 265 行 L152–L157 逐字形态**
  `GatherMask(sel, ixs, mask_u32, true, nvu, {1,1,0,0}, selv)`；`ixs` 恒等表用**标量 `SetValue`** 造（不碰 `CreateVecIndex`）。
- 动机（成本结构，第 152 炮读数校准）：每查询掩码读次数 = `n/32`（**与 NB 无关**），命中不足 K 的稀疏查询必须读满
  ⇒ 标量侧与向量侧（9 指令 × 2048 lane）同量级 ⇒ **c3–c6 剩余成本的大头在这段标量环上**。
- UB 布局**零改动**（`ixs` 落在第 152 炮保留未删的 `oIX`；`sel` 复用 `oTT` 的 int32 视图）。
- 判决表写在 `v358-gmask/NOTES.md` §5，其中 **任一格 507035/RE ⇒ `GatherMask` 定罪**（第 146–151 六连崩真凶），此路永久封闭。

**③ 顺带清掉一处台账隐患**：`v357-boxskip/NOTES.md` 里原本引用了第 152 炮的 sid `6aff85a7…`
（`shots.py collect()` 按"包内搜 24 位十六进制 + 目录名 sorted 先到先得"认炮 ⇒ 会把它改名到 v357 名下）。
本包从未发射、已把该 sid 替换为「(sid 见台账)」。**纪律复述：包内 NOTES 只写自己那一炮的 sid。**
"""

if '§7.10.15' not in t:
    t = t.rstrip('\n') + '\n' + SEC
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('QUEUE %d B -> %d B' % (n0, len(t.encode('utf-8'))))
