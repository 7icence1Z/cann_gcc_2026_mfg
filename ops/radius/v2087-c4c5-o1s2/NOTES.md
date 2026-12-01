# v2087-c4c5-o1s2 —— c4/c5 Stage 5 查询铺宽（`TbB` 4 → 8）

> 本包由 `t16-c4c5-batch` 在 lead 改靶之后**从干净的父包整目录复制**后重做；
> 不含任何 `v2084-c4c5-batch` 的改动（那份是另一路的 `nh` 排空批化 + `TOP-1c`，本包一行都没抄）。

## 1. 血统（逐字节可复核）

| 文件 | 字节 | md5（= 父包同值） |
|---|---|---|
| `op_kernel/radius.cpp` | 父 251,421 → 本包 251,987 | 父 `44E286F74326B895D7503961BCE630D6` |
| `op_kernel/radius_tiling.h` | 1,562 | `1337561687C56A50C35BCB28A1CBDA5A` |
| `op_kernel/tiling_key_radius.h` | 3,430 | `1036A15004028CF2B3069319C56A7618` |
| `op_host/radius.cpp` | 19,091 | `AFADA4AE46BF3485043760DD0BD40BDE` |

父包 = `ops/radius/v2072-t11-combo`（4 文件全部 md5 相同 ⇒ 复制无漂移）。
四个文件合计 **276,070 B < 399,360 B**；全包 `\r\n == 0`（LF only）。

## 2. 唯一变量：Stage 5 批宽 `TbB` 上限 4 → 8（`op_kernel/radius.cpp`）

| 位置 | 改动 |
|---|---|
| L4177–4181（`const int32_t as/laneB/TbB`） | `if (TbB > 4)` → `if (TbB > 8)` |
| L4191–4193（批内 `nb` 兜底） | `if (nb > 4)` → `if (nb > 8)` |
| L4231（批内数组） | `nk2[4]/nkA[4]` → `nk2[8]/nkA[8]` |
| L4194（探针，`#ifdef RADIUS_PROBE` 编译期剔除） | 新增 `RadiusProbeHook(12, nb-1)` |

**容量为什么安全（不是"看着够"）**：

* 宽 op 的 lane 数 `w = nb*as`，而 `TbB = pcap/as` ⇒ 由构造 `w ≤ pcap`；
  `u.dd`/`u.tmp` 各 `pcap` lane（DD2 4096 / DD3 2048）、`u.msk` `mskB = 512 B = 4096 bit ≥ w`。
* `row32` 容量 2048 lane、`row64()` = `u.hits` 的 int64 视图 = `pcap/2` lane；
  两条都由既有 `rowBo = (pcap/2)/kk8` 夹住（`nb*kk8 ≤ pcap/2 ≤ 2048`）⇒ **新夹子不需要**，
  这正是原来 `nb≤4` 上方就有的那道保护，本包只是把**策略上限**从 4 抬到 8。
* 掩码偏移 `(tq*as)/32 ≤ 7*256/32 = 56 < 512` B。
* c5（DD==3）的 `as = 1792 > pcap/2 = 1024` ⇒ `TbB` 恒 1，**本包对 c5 是 in-place no-op**（见 §5）。

## 3. 为什么不是已封方向

没碰：`RadiusSmallDirect` / `RadiusUbDirect` / `RadiusTile4Scan` / `op_host` / tiling 头；
没碰 `nh` 排空（v2084 那条）、没碰 `cid` 单平面（`TOP-1c`，且见 §5 的精确性反证）；
没碰造表、blockDim、屏障族、写端攒批、空槽预填、`NB`/`pblk`、`qblk`、UB 布局（`static_assert` 全部原样）。

## 4. 预期增益与预登记判据（**全部 `[UNVERIFIED]`，本机无 NPU**）

* 机制：批宽 4 → 8 ⇒ 每条宽 op 一次覆盖 8 条查询，**每查询的宽 op 固定开销与 `PIPE_V` 屏障数减半**。
* ⚠️ **lane 上的算术总量不变**（`w` 随 `nb` 等比放大）⇒ 收益只来自"每 op 固定价 × op 数"，
  按 `docs`/`v2072` 定价 `[UNVERIFIED]` 估算 **c4 −1.5 ~ −4 µs（−0.3 ~ −0.9 %）**，**c5 ≈ 0**。
  即 **本包不是"30–100 µs 大步子"**，理由见 §5 —— 那两条被点名的大步子在本族里**不成立**。
* 预登记判据（判题机）：
  1. **c4 `≤ 439.0 µs` 且 c5 逐字节不动（`|Δ| < 0.5 µs`，`TbB` 恒 1 的结构推论）**；
  2. 8/8 Pass，且 `r ∈ {0.1, 0.126, 2.0}` 三密度不退化；
  3. 反证条件：c4 **> 441 µs** ⇒ 铺宽无效（固定价不是瓶颈）⇒ 回滚，不再抬批宽。

## 5. 被点名的两条"大步子"为什么在本族不成立（本包的副产物，含数值）

### 5.1 `c5 TbB ≥ 2`（"查询铺进 lane" 在 c5 上）—— **结构性锁死**

`as = (al64+255)&~255`，`al64 ≈ 27 邻格 × ((h+7)&~7)`；c5 实测 `al = 1728, as = 1792`，
`pcap(DD3) = 2048` ⇒ `TbB = 2048/1792 = 1`。
要 `TbB ≥ 2` 必须 `as ≤ 1024` ⇒ `al ≤ 1024` ⇒ 每格 `≤ 37` lane ⇒ `h ≤ 37` ⇒ 格数 ≈ `n/h ≈ 1660`
**超过 `ccap = 1024`**（9 张 `ccap` 表 + `hblk` 别名布局全部要重推，`static_assert` 一串会连锁失败）。
⇒ c5 的 `TbB=1` **不是旋钮没拧，是容量方程无解**；只有"细格 + 抬 `ccap` + 重做 UB 别名"（BLUEPRINT §7 第 5 行）能解，
那是**一次 UB 布局重写**，不是一步改动。

### 5.2 `c5 O1-S2-only` —— **BLUEPRINT 自己算出的 +0.18，且是排序树重写**

`BLUEPRINT.md` §3.6：c5 `−22.8 µs = −11.5 %`；按 §0.2 边际 `0.016/1%` ⇒ **+0.18 均分**，
低于 `AGENTS.md` §0.6 的 **+0.5 发炮判据**；且需要新的 1,536-lane 三层 `MrgSort` + 21-bit 精确键 +
`§3.8` 的五条安全项（`bn=40`、跨阶段置换续存、游程）⇒ 风险/收益比同 `§7` 第 3 行的"不建议单发"。
**本机没有任何编译/运行 NPU 能力**，这种体量的新原语组合在本机会话里无法"跑满门禁"到可发状态。

### 5.3 顺带：`TOP-1c` 的"RINT/ROUND"公式本身**不可能**逐字节等价（已证）

平面里存的是**小数** `(x-mn)*iv`；原路径是**逐轴截断** `(int32_t)px + (int32_t)py*gx + (int32_t)pz*gxy`，
而 `Cast(合成后的 cid, RINT/ROUND)` 是**先合成再圆整**。反例：`cx=2.7, cy=0.2, gx=32`
⇒ 原式 `2 + 0 = 2`，合成式 `round(2.7+0.2*32) = round(9.1) = 9`。
⇒ 任何 cid 平面化改动必须用**逐轴截断**（`CAST_TRUNC`/`(int32_t)`，不是 RINT/ROUND）。本包没做这条。

## 6. 本包的门禁（34 用例 · 40 线程真同步）

```text
python -X utf8 -B build/_prefire_check.py ops/radius/v2087-c4c5-o1s2 --parent=ops/radius/v2072-t11-combo
python -X utf8 -B build/v2087_gate/gate_v2087_csr.py
```

结果见 §7（门禁跑完回填）。

## 7. 门禁读数（本机 CPU 门禁，全部为语义/机制证据，**不是性能证据**）

* `build/_prefire_check.py --parent=v2072-t11-combo` ⇒ **`RESULT: PASS（可发）`，0 err / 0 warn**，差分 10 行。
* unit `RadiusCsrPrefixVec`：**160 组 bad=0 → PASS**。
* **34 用例 × 40 线程 CSR 矩阵（`build/v2087_gate/gate_v2087_csr.py`）⇒ `GATE PASSED`**：

```text
RESULT: PASS   (34 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环关闭(T9)
                + cid 缓存双向 + 向量前缀和 40/40)
每个用例：A==B: True，ok=40/40（退化用例 r0-allminus / degenerate-bigr /
k2048-d3-degrade / kW-k*-nofit 仍按契约走 fail-closed，ok=0/40 是设计行为），
nqsum == m 全 34 例逐例精确相等（如 halo-c4-real 22272/22272、c5-d3-f32 5120/5120）。
均衡分区回归：AFTER max_q == ceil(m/40) 全 27 例成立。
```

* **机制证据（AGENTS §9 ⑳ 要求，`nb>4` 是否真跑）**：
  `build/v2087_gate/_mech.py` 把探针 12 换成"只数**批宽 ≥ 5** 的批"再跑同一驱动
  （`_run_matrix_mech.py`，debug 内核 `_dbg/kern_nb5.cpp`，**不改包内文件**）：
  `halo-c4-real = 3054 批`、`kW-k31-n4k-m8k = 901 批` 的批宽落在 5–8；
  `c5-d3-f32-n61k = 0`、`d3-k128 = 0`（`as=1792`/`512 ⇒ TbB=1/4`）—— **与 §5.1 的结构推论逐例一致**。
* 交付面：4 个文件合计 `op_kernel 251,987 + host 19,091 + tiling 1,562 + key 3,430 = 276,070 B`
  （< 399,360 B 上限）；整包 `\r\n == 0`。
* 设备侧性能：**`[UNVERIFIED]`**（本机无 NPU/CANN，`_devlab.py ping` 恒坏）⇒ §4 的三条预登记判据必须由判题机裁决。


## 8. sid

`sid: 未发`
