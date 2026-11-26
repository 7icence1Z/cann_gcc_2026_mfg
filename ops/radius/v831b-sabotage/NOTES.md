# v831b-sabotage —— 破坏性反证包（**故意让门禁 FAIL**，不许发炮）

## 0. 指纹

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v810-rowdma2-nof2`（只读） |
| 血统内核 md5 | `90E5445CA0792DA1BBB4E034989BDB11` |
| 本包内核 md5 / 字节 | `826116EF799C42DEE16032E784B81EC9` / 131788 B |
| 生成器 | `build/cloud24_mk831b.py` |
| 判题 sid | **未发炮（永不发）** |

## 1. 唯一变量

`op_kernel/radius.cpp` L992 同位置：`(int64_t)512` → **`(int64_t)32`**（其余逐字节同血统）。

## 2. 为什么它 FAIL（**实测机制，不是推演**）

实测（下面 §3 的原始输出）：`_suite_vec` **1/29 FAIL**（`ign-d2-n1025`），
`cloud24_mk831_c6ab.py` 的 4 个 c6 形状用例里 **3/4 FAIL**（全是 `segGate` 为真的那三个）。
真实机制：

1. `NB = 32` ⇒ `mkw = LocalTensor<uint32_t>(oMK, NB>>5)` = **0 个字**（L1321），
   而 `al = ((valid+63)/64)*64 = 64` ⇒ `nseg = al>>5 = 2` 段 ⇒ 分段压实按 2 段读掩码，
   **读的是零长度张量** ⇒ 段内命中丢失 ⇒ 分段压实路（判题 c6 若 `m` 大就是它）**必错**。
2. "整块压实"路（`segGate` 假，本地 29 例中 `m ≤ 97` 全是它）**对块宽逐位不敏感**：
   毒值 `Duplicate(c0[pf], 1e30, pfl)` 写在 `Gather` **之前**、且 `GatherMask` 按 `maskCount = nvu` 截断
   ⇒ `pfl = al - pf = 64` 只是把 `[nvu, 64)` 铺成毒值（正是 lsc 的本意），`[0,32)` 随后被 `Gather` 写回真值
   ⇒ 该路仍**逐字节正确**，28 例 PASS。
3. 为什么 `ign-d2-n1025` 例外：它是 29 例里**唯一**同时 `ign=True ∧ same=True`（`m = n`）的用例，
   自剔除路径把整块压实的边界情形压到最紧 ⇒ 掩码/计数一错就立刻在落盘上显形。

⇒ **结论（收窄的口径）**：本反证证明"c6 档分支在本地确实被跑到"（这是 v831-c6 那两条 PASS 有价值的前提），
同时证明"块宽在 ≥64 且 64 对齐时语义自由"（所以 v831-c6 的 512→256 是安全的）。
它**不**证明"任何错常数都会 FAIL" —— 恰恰相反，把一个 64 对齐、≥64 的常数改错，本机门禁**看不见**。

## 3. 判据与原始输出（预登记）

- 判据：`_suite_vec.py v831b-sabotage` 必须 `RESULT: FAIL`，且不一致用例必须属于
  `d=2 / fp32 / k<64 / n≥256 / 单批`（c6 档在本地套件里的替身）⇒ **满足**（`ign-d2-n1025`: d=2, k=16, n=1025）。
- 若它反而 PASS ⇒ 说明 c6 档分支在本地根本到不了 ⇒ v831-c6 的 PASS 必须判为**无效证据**。

```
python -X utf8 -B build\_suite_vec.py v831b-sabotage
  ign-d2-n1025           A==B: False  首个差异 @ offset 1101
  RESULT: FAIL   (1 个用例不一致 / 共 29)

python -X utf8 -B build/cloud24_mk831_c6ab.py
  A==B（包内 标量链 vs 向量臂） : FAIL  (3/12 不一致  v831b-sabotage: c6like-seg-sparse,c6like-seg-dense,c6like-seg-tail1)
  B==B（跨包 与 v810-rowdma2-nof2 逐字节）   : FAIL  (3/8 不一致  ...同上)
```
