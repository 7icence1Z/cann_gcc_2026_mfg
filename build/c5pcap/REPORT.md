# c5「if 无 else 静默降级」—— 路线排除、分块实现、**bug 定位与修复**、强制覆盖证据

生成：2026-12-04 22:0x ｜ 作者：c5chunk（子代理）｜ **未发炮**（本会话无发炮权）
｜ 起点：`build/c5pcap/radius_chunk_attempt.cpp`（c5pcap 的失败实现，344 632 B）
｜ 交付：`ops/radius/v2484-c5pcap`

> **一句话：** 父包在 c5 的 94 % 查询上因 `al64 > pcap` 静默退回逐查询标量全量扫。
> c5pcap 的分块实现思路是对的，**错在行缓冲只按批内下标 `tq` 存在、跨子块被后面的查询覆写、非末块又不落盘**
> ⇒ `pCN` 只续了「命中数」，没续「K 榜内容」。改成「整格 qn 行一次性投毒 + 行下标 `(q+tq)` + 末块统一落盘」后，
> **强制覆盖 323 cell / 844 次子块执行全部 golden PASS**，默认路径逐 cell 等价，四道门全绿。

## 1. 三条路线的结论（不变）

- 路线 ①（抬 `pcap`/`nmax`）：**算术判死**（UB 越界，且 `hblk aliases ppx..ppj` 的 static_assert 会先炸）。
- 路线 ③（降 `al64`，`C=729`）：**已判负**（`v2479-c5v8` 判题 c5 = 197.001，反证命中）。
- 路线 ②（**UB 内分块**）：本目录 `radius_chunk_attempt.cpp` 已写完整，**慢在正确性**，本节给定位与修复。

## 2. bug 的一句话定位（**错在任意 `chg>=1` 的子块入口**）

**`u.row32` 行缓冲按「批内下标 `tq`」索引、每批处理完就丢；多子块时第 0 块攒下的 K 榜被同一块里
后续批次的查询覆写，且 `if (chLast)` 只在末块落盘 ⇒ 除"末块最后一个批次"外，每条查询的命中全丢。**

逐行证据（c5pcap 版 `radius_chunk_attempt.cpp`）：
- L5312 `LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];` —— 行号绑 `tq`（批内位置），不绑查询；
- L5262 `if (chg == 0) { Duplicate(u.row32, -1, nb * kk8); }` —— 每批只投毒 `nb` 行；
- L5315 `int32_t cnt = (chg == 0) ? 0 : (int32_t)pCN[qi];` —— `pCN` 只续**计数**；
- L5401 `if (chLast) { ... }` —— 非末块整段不写回。
- 精确边界：第 1 块的第一批查询取到的 `rw` 内容是"第 0 块最后一批查询的命中"，不是自己的。

## 3. 修法（`v2484-c5pcap`，唯一变量）

1. **行缓冲绑「格内查询下标」**：`rw = u.row32[(q + tq) * kk8]`（`op_kernel/radius.cpp` L5290/L5319）；
2. **整格投毒一次**：`if (chg == 0) Duplicate(u.row32, -1, qn * kk8);`（L5154–L5159，`qn <= 2048/kk8`）；
3. **落盘源偏移**：`Cast(u.row64(), u.row32[q*kk8], …)`（L5410）、`RADIUS_ROWSCAL(..., (q+tq)*kk8, …)`（L5418）、
   `DataCopyPad(gST, u.row32[(q+tq)*kk8], …)`（L5421）；
4. **96-lane 排序臂只准首块**：`if (qsArm && (chg==0) && (nhx>0) && (nhx<=96))`（L5323）——它把 `cnt` 从 0 重算，
   后续块必须走「追加」标量插入；
5. **开闸加容量闸**：`qn <= 2048/kk8`（行缓冲容量）且 `qn <= qblk`（单 qp 块）（L5000–L5005）。
   不满足就**保持父包行为**（标量链）：只换机制、不改契约。c5（kk=64 ⇒ kk8=64）⇒ `qn <= 32`。
   **兜底 `rowPersist`**：`al64 <= pcap` 但 `qn > 2048/kk8` 的格（c3 这类 `m` 很大的格可能撞上）**行下标退回父包 `tq`**、
   投毒退回每批 `nb` 行（三目，L5270/L5290/L5319/L5410/L5418/L5421）⇒ 与父包逐字面量等价，既不丢父包向量臂、
   也不会写出 2048 槽之外。本机 c5/c4/c6 全部门禁走的是 `rowPersist=true` 支（`qn` 小），兜底支不被覆盖但**它就是父包代码**。
6. **零额外 UB**：行缓冲就是既有的 `u.row32`（L3696，2048 int32）；`row64()` = `u.hits` 的 int64 视图，
   一批 `nb*kk8 <= 1024` int64（`nb <= rowBo = 16`）⇒ 不越界。新增唯一向量写 `Duplicate(row32, -1, qn*kk8)`
   长度是 32 B 的整数倍、基址 32 B 对齐 ⇒ 不触 32 B 写粒度红线。

## 4. 强制覆盖证据（**核心**；`AGENTS §9-⑳`）

命令与读数（`python -B build/c5pcap/probe.py`，`--forcegrid=7` 把 DD==3 的格边长放大到 span/7 ⇒ `al64` 远超 `pcap`）：

| 包 | 强制覆盖 c5-judge 用例 | 分块臂执行计数 | 标量全量扫臂 |
|---|---|---|---|
| **父包 `v2474-t4tab`** | golden PASS | 无分块臂（0） | **4359 / 5120 查询（85.1 %）** |
| **本包 `v2484-c5pcap`** | **golden PASS** | **armVec=379 cell（其中 `al64>pcap`=323）/ chunk=844 次 / chunk2=465 次** | **0** |

- `csr-c5-d3k64-f16`（本仓现成 CSR 小形态，`al64<=pcap`）：两包均 golden PASS，本包 `chunk2=0`（单块路径不动）。
- 同一份输入、同一套 golden：父包把 4359 条查询交给标量链，本包让 323 个 cell 走 844 次子块向量臂、标量链归零
  ⇒ **这是"机制真的跑起来"而不是"旧路自比旧路"的证据**。
- 默认路径等价：`run_suite` 34/34 PASS；`harness_uslean32 --bns=40` 102/102 PASS（逐核 `ok=40/40`、`Σnq==m`）；
  `real_shape_bn40` 全部 PASS。四门全部 `RESULT: PASS`。

## 5. 未发炮 / 性能口径

判题读数：**无**（本会话无发炮权）。预登记与 [UNVERIFIED] 性能档见
[`ops/radius/v2484-c5pcap/NOTES.md`](../../ops/radius/v2484-c5pcap/NOTES.md) §3：
**兑现 ≤150 µs（+0.65）/ 强兑现 ≤110 µs（+1.85）/ 反证 ≥188 µs 或 |Δ|≤3 %**。
本地真实形状（half=400）`al64` max=1024 ⇒ 分块臂 0 次，**收益前提是判题 c5 的 `al ≈ 2176 > 2048`**（`AGENTS.md` §0.1 真机事实）。

## 6. 留档

- 实现（本包源）：`ops/radius/v2484-c5pcap/op_kernel/radius.cpp`（345 566 B，LF，CRLF=0，md5 `0FC1BC16249E9461AFF354B8AC223321`）
- 生成脚本：`build/c5pcap/mk_v2484.py`（从 `radius_chunk_attempt.cpp` 打 8 处补丁，可复现）
- 探针：`build/c5pcap/probe.py`（未改；`--forcegrid=K --new=1` 强制覆盖分块臂并报执行次数）
- 失败实现：`build/c5pcap/radius_chunk_attempt.cpp`（保留，供对照）
