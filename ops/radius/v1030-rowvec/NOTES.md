# v1030-rowvec —— c6 写端重构：行直出（一次压实 → 两片 Cast → 8 行一冲）

**状态：本地 A/B 门禁红（4/29），禁止发炮。** 设计正文在 `build/c6own/DIAG.md` §4，失败定位在本文末。

## 血统
- 父包 `ops/radius/v940-c2vec`，`op_kernel/radius.cpp` md5 `3FDCDA816CE866E4E122719D2524F237`（140 436 B）
- 本包 `op_kernel/radius.cpp` md5 `670F2B64FD152D76E6DACEDB3107A09F`（140 939 B，+503 B）
- 只动 `RadiusGridScan<DD,FP16>`（即 `RadiusRunSegVecF32` 里 `n≥256` 的 c6 臂）；c1/c2 与 c3/c4/c5/c7/c8 走别的臂。

## 唯一变量（三处必须一起改，逐字位置见 DIAG §4.6）
1. 把 `#if defined(FPGATE_LAND)` 的 `Cast(LocalTensor<int64_t>, const LocalTensor<int32_t>&, RoundMode, int32_t)`
   等两个本地重载，从 `RadiusCellGroup` 之前**再往前搬到 `RadiusGridScan` 定义点之前**。
   原因：模板体里的非限定调用看不见定义点之后的名字（ADL 也救不了）。这是第一次编译失败的唯一原因。
2. `NB` 派发加一档：`rowVec ? 2048 : (c6Shape ? 512 : (int64_t)GrdChunk<DD>::NB)`；
   `rowVec = c6Shape && 256 ≤ n ≤ 2048 && 4 ≤ k ≤ 48 && (k & 3) == 0`，`c6Shape = (DD==2 && !FP16 && k<64)`。
3. 查询循环里、`segGate` 分叉**之前**插入 `if (rowVec) { ...; continue; }`：
   每查询 1 次 `Duplicate(-1)` + 1 次 `GatherMask`（`src0` = 元素号表 ⇒ 压实结果就是全局点号），
   再 `Cast` 成两片 int64 输出平面，每 8 行一次 `DataCopyPad`（`blockCount=1`，`blockLen=nrow*kk*8` 字节）。
   零新增 UB：表借 `raw`（解交错后已死）、行暂存借 `oRAW+NB*4`、`selo` 借 `tt`。

## 为什么不是已封方向
已闭的是「QMc 收窄窗口」「空槽预填吃比例」「只换一种批量 `DataCopy`」（v381/382/383/384、v604/606/608、v649/650）。
本包是把「每命中两次标量 GM 存 + `rsvdCnt` 回读」整段换成「一次向量压实 + 一次 DMA」，
即 AGENTS §0.1 ③ 那条「把 V→S 从每查询一次降下来」的 c6 具体形态。

## 预期增益与预登记判据 [UNVERIFIED]
- 依据：DIAG §2 的逐段账 1041 cyc/查询 = 385.6 µs（实测 385.774 µs，差 0.05%），其中「段压实 + 逐命中标量链」≈75~80%；
  本臂把这两段一起删掉 ⇒ 380~450 cyc/查询 ⇒ **140~190 µs（2.0~2.7×）**，c6 分数 15.01 → 20.6~23.1。
- 预登记判据：① c6 ≤ 330 µs = 命中；② 330 < c6 ≤ 385.774 = 部分兑现，逐段复核；③ 与基线差 < 0.5 µs = 门没开，先钉 `n`。
- 反证：c6 > 330 µs 而其余七格不动 ⇒ DIAG §2 的「逐命中链 ≈40%」分解是错的。

## sid
未发（本地门禁未过）。

## 本地门禁实况（2026-11-25）
| 门 | 结果 |
|---|---|
| `build\_suite_vec.py v1030-rowvec` | **FAIL 4/29**：`n256-d2-k8` / `n1025-d2-k8` / `n2048-d2-k8` / `ign-d2-n1025` —— 恰好是本臂的**全部**形状 ⇒ 本臂**确实被执行**（覆盖证据，但仍须补变异门） |
| `build\freesmall-tabfloat\lint_aicore_cast.py` | OK（0 err / 1 file） |
| `build\_prefire_check.py` | PASS（0 err / 0 warn） |
| `build\_golden_cmp.py` / 变异覆盖证明 | 未跑（A/B 已红，无意义） |

### 失败定位（给接手人省两天）
- 症状：`out` 整片 `-1`，即本臂**一行都没写进 GM**；A 列（标量链）同 shape 有正确命中。
  用 `python -B build\c6own\probe_out.py v1030-rowvec n1025-d2-k8` 直接打出 A=`0 -1 -1 …` / B=`-1 -1 …`。
- 已排除：① `Cast(int64←int32)` 的符号扩展 —— 改成标量 int32 逐字写 `(v, v<0?-1:0)` 两半，**4 个 FAIL 逐字节相同**；
  ② 表构造 idiom —— float 倍长 `Adds` 与逐元素 `SetValue` 同样失败；
  ③ 「只差一列/尾槽」—— B 全 `-1`，不是局部错。
- 关键一击：把行内容**硬编码**成 `1000+t`（完全跳过 `GatherMask`）后 **B 依旧全 `-1`** ⇒ 不是压实错、不是表错，是**行没落地**。
  而 `DataCopyPad(GlobalTensor<int64_t>, LocalTensor<int64_t>, DataCopyExtParams)` 的 shim 是 `n = blockLen/sizeof(T)`
  的逐元素拷（`shim2dt.h` L425-429，语义正确），所以嫌疑在「冲刷分支进没进」或「`qrow` 的槽号语义」。
- 下一步三条（按代价排）：
  1. 在 `qb==7||q==nq-1` 分支里放一个可观测标记（写进一个已存在的 UB 槽再读回），先确认该分支**到底进没进**；
  2. 改用文件里已验证的冲刷写法（`gw0[sbase+f]` + 同一套 `cp`），不要自己新造 `GlobalTensor`；
  3. 重新确认 `qrow` 语义：本地 `nslot = m*kk = 264 ≤ WSLOT` ⇒ 走 **burst** 通道，槽号可能是**窗口相对**而非全局
     （c6 判题机 `nslot = 667*32 = 21344 > WSLOT` 走非 burst ⇒「本地红、真机对」不能排除，但也**不能**据此发炮）。
