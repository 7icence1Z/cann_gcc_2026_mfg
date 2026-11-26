# v830-bseg —— cells 臂「建候选」段：压实只搬下标，坐标回取

**血统**：整目录复制自 `ops/radius/v810-rowdma2-nof2`（纪录包，内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`、131379 B），
只改 `op_kernel/radius.cpp` 一处。本包内核 md5 **`86D173F54213E3F792221383E88591B3`**、**133302 B**（基线 131379 B，差 +1923 B）。
**状态：未发炮。** 无 sid、无真机读数；下表的 µs 全是 `[UNVERIFIED]` 推算。

## 唯一变量（具体到行）
`op_kernel/radius.cpp` **L1634–L1665**（基线对应 L1634–L1645），函数 `RadiusCellGroup<DD,FP16>`：

| | 旧 | 新 |
|---|---|---|
| 压实指令 | `DD+1` 次 `GatherMask`，每次吃 `len`(≤2048) 个源 lane | `1` 次 `GatherMask`（下标，`len` lane）＋ `DD` 次 `Gather`（坐标，`count` lane） |
| 每 slab gather lane（DD=2） | `3·len` = 6144 | `len + 2·count` ≈ 2048+2·25 = 2098 |
| 每 slab 全载荷 gather lane（含 `RadiusCellLoad` 的 DD 次解交错 `Gather`） | `5·len` = 10240 | `2·len + len + DD·count` ≈ 6194（**−40%**） |
| 新增算术 | — | `Adds`/`Muls`/`Cast` 各 1 条，全是 `count` lane（≈25） |

机制：命中的**全局下标**本来就已经攒在 `u.work`（`serial + st`）里并被压进 `packed(3)`，
所以「lane → 坐标」的映射不必让硬件再按 2048 lane 压一遍 —— 用刚压出的下标算出字节偏移，
再用 `Gather` 只取 `count` 个元素。`packed(0..DD-1)` 的内容与旧写法**逐字节相同**（同序、同下标），
`RadiusCellExact` 与下游一个字不改。

## 为什么不是已封方向
- 不是「写回」族（§0.5 第 4 条 / `v649`/`v650`）：一个字都不碰标量 GM 存。
- 不是「造表向量化」（§0.5 第 1 条 4/4 RE）：新写的 3 条向量指令全是 **float** 域；
  唯一的 `Cast<float→int32>` 是 §12.7 已真机跑过的形态（`v817` 8/8 Pass、precision 全 1）。
- 不是「屏障/flush」（§0.5 第 3 条）：`PIPE_ALL` 条数不变（仍是 2 条/slab），flush 策略不动。
- 不是「网格/空间索引/query-tile」：仍在 cells 臂原位置、扫描序不变。
- 不是「盒测试算术瘦身」：那条我算过，省 4 条 V 指令/slab ≈ 64 cycle / 14.5k cycle per slab ⇒ 0.4%，**不值得发一炮**（见下）。

## 预期增益（全部 `[UNVERIFIED]`，写法=依据+反证条件）
成本模型：`DECOMP_1124.md` 判题密度下 **建候选 = 26%**；判题 c4 `659.090 µs`（v819 同炮读数）⇒ 建候选 ≈171 µs。
`RadiusCellGroup` 的价几乎全是 gather lane（5·len/slab，DD=2 ⇒ ≈1.4 cycle/lane，反解 14.5k cycle/slab）。
压实段 lane 体积 −66%（6144→2098）⇒ 建候选 −40% ⇒
- **c4 `659.090` ⇒ 约 `590 µs`（−10%，`[UNVERIFIED]`）**
- **c5 约 `312.7` ⇒ 约 `290 µs`（−7%，`[UNVERIFIED]`）**
- **c6 不动**（`armWorth` 恒负，c6 根本不进 cells 臂，§12.4）；µs 四格不动（m≤97 ⇒ 不进臂）。
反证条件：若真机 c4 未降到 <620 µs，说明「建候选 26%」或「gather lane 单价」估错，本机制作废。

## 预登记判据（先写死，按它回滚）
1. **`build/_suite_vec.py` 必须 `RESULT: PASS (0 / 29)`**；**`build/_suite_cells.py` 必须 `RESULT: PASS (0 / 8)`**。
   两个套件只证**语义**（A 列标量链 vs B 列向量臂逐字节相等），**不证并发/对齐/性能**，
   也**不许**把 PASS 说成"真机可用"。本机没有 NPU/CANN，编译与计时都做不了。
2. **反向验证必须先成立**：兄弟包 `ops/radius/v830b-sabotage`（同生成器 `--sabotage`，只把 lane 映射写坏 `+8`）
   必须让 `_suite_cells.py` **FAIL**。若它 FAIL 不了 ⇒ 这条新分支在本地门禁里没被执行 ⇒ 本包 PASS 是假读数，
   整包**作废**（`v814` 的教训，§12.5）。
3. 发炮读数口径：只认 **c4/c5 的 µs**（`_read_shot.py` 当场那套）。若 c4 没到 **<620 µs** ⇒ 回滚，不叠加第二发。
4. 判题读数若 **Runtime Error** ⇒ 立刻回滚（最可疑点按顺序：`Gather` 的 `srcBaseAddr=0` 形态、
   `Cast<float→int32>` 的新位置、`Gather` 目标 `count` 非 8 的倍数）。

## 已知残差 / 不能自证的点
- 本包**没有**任何真机/判题读数（`[UNVERIFIED]`）。
- `count` 的判题真值没有实测：c4 用 `n/nc = 20000/80 = 250` 候选/格，c5 用 `61440/40 = 1536` 候选/格；
  按 slab 摊 ⇒ 25 / 51。若实际 `count` 远大于此（命中率 10~20% 是判题口径），收益按比例缩水。
- `Adds`/`Muls` 每 slab 多 2 条 `PIPE_V`，对 gather-bound 段应可忽略，但**没测**。
