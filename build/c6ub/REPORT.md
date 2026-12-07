# c6ub —— c6 的"同一把尺子"：臂归属 + 每核向量指令条数（**结论：不建包**）

日期 2026-12-05 · 只读测量 · 未改任何既有包/既有脚本 · 未发炮
父包 `ops/radius/v2571-yub`（4 文件 394 711 B，头寸 4 649 B / 上限 399 360 B）：

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 366 099 | `C362617B95B74B3378008A3432FB4F86` |
| `op_host/radius.cpp` | 23 620 | `B1388428C26C362B432E9D82A2A81A3F` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 | `AFADA4AE46BF3485043760DD0BD40BDE` |

`CRLF=0`、裸 `CR=0`（四文件逐一核过）。

---

## 0. 一句话结论

**假设不成立，不建 `v2578-c6ub`。** 三个理由，每条都有读数：

1. `cycle/条` 在**任何**合法口径下都不落 400–600（见 §3：46.4 / 76.5 / 62.1 / 287.1）。
2. 处方要改的东西**在 c6 的 UbDirect 臂里已经不存在**：逐核 `getgm=0`、`dcc=25`（点集每核只搬一次），
   内层循环零 GM 读 —— 这是**实测**，不是读源码推的。
3. UbDirect 臂已经跑在机器价上：9.63 M lane/核 ÷ 296 626 cycle/核 = **32.4 lane/cycle**
   （本仓紧凑循环实测 28.6 lane/cycle，理论峰 64）⇒ 6× 在该臂里**算术上不可能**。

真正的瓶颈（逐臂不同，见 §5）：`n<4096 ∧ k%8≠0` 是**纯字节量**（无 GM 读可删）；
`n≥4096`（`n` 落在 4096~8191 就一定是它）是**每查询 60 条标量 get/set + 1.7 道屏障**，
即本仓已立项的 `q-vs`（每查询 V→S）线，**与点集摆在哪无关**。

---

## 1. 为什么先得钉臂：平台口径下 `n≥4096` 一步就到 CSR

`op_host/radius.cpp` **L104–112**（逐字）：

```
const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                        ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                        (n >= 4096) && (n <= 16777216) &&
                        (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
                        ((((f16d2 && (k >= 16)) || (k >= 32)) &&
                          (k <= 2048) && ((k & 7) == 0)) ||
                         ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                          (k >= 9) && (k <= 31))) &&
                        (r > 0.0f) && (r * r <= 3.402823466e38f);
```

`csr_shaped` 有 `n >= 4096` 这个硬合取项 ⇒ **判题机上 `n∈[4096,8192)` 的 c6 一律 `USE_CSR=1` ⇒ `Process()`
先调 `RadiusGlobalCSR`，`RadiusUbDirect` / `RadiusTile4Scan` 一次都不会被调用。**
`n∈[4096,8192)` 且 k=17（fp32/D=2/9≤k≤31）与 k=32（`k&7==0 ∧ k≥32`）两条都命中。

⇒ c6 只剩两种可能：**A. `n<4096`（UbDirect 或 Tile4Scan）**；**B. `4096≤n<8192`（CSR）**。

## 2. 尺子：探针与三处本地口径修正

脚本：`build/c6ub/probe_ub.py`（建 TU + 11 个形状 + 逐核快照）、`build/c6ub/rerun.py`（复用已编译
可执行体，打印完整 stderr）。全部只读 `ops/`，只往 `build/c6ub/_out/` 写。

插桩口径（三把尺子同时读）：
- `g_n_vec`：**向量 API 调用次数**（一个调用点算一条，**不含** repeat/份数）；
- `g_n_lane`：每条 op 实际铺的 lane 数（= repeat 口径，`count`/`calCount` 之和）；
- `g_n_get + g_n_set`：`LocalTensor::GetValue/SetValue` 次数（UB 标量 ≈7.4 cycle）；
- `g_n_get_gm`：**GM** 标量读次数（≈73 cycle）；`g_n_dcc`：`DataCopy` 发起次数。

三处必须改的本地口径（**不改则读数是夹具假象**）：

1. **拆 `bn==40` 的 CSR 捷径**：`run_suite.py` 的 `DRVFIX` 在 `bn==40 && !seg` 时 40 线程并发直接
   `RadiusGlobalCSR` 并 `return`，其余臂一次不跑。本探针把该条件改成 `if (false)`，落回
   `for (bid…) RadiusRunRange<DD,FP16>(av[bid]);`（= 真机 `USE_CSR=0` 时的 `Process` 路由），
   并逐核取计数器快照。
2. **把 `x`/`y` 拷进 64 B 对齐缓冲**。`drv.cpp` L63–64 的 `x`/`y` 来自 `std::vector<uint8_t>`，
   **只保证 16 B 对齐**；而 `RadiusUbDirect` 的门是 `(a.x & 31) != 0 → return false`、
   `RadiusTile4Scan` 的门是 `a.x`/`a.y` 都要 32 B 对齐 ⇒ **臂归属变成"分配地址抽奖"**。
   这是本次发现的新盲点，实例见 §4：同一形状对齐前后**臂都变了**。
3. **计数器全换 `__atomic_fetch_add`**（CSR 档并发时才有意义；顺序档数值不变）。

`build/c6_arm_census.py`（冻结）本身还有 3 处缺陷，本会话在 `build/c6ub/run_arm_census.py` 里
**内存中**绕过、未改一个字节：`ARMS` 3 元组被当 4 元组解包；`YR` 锚点在 v2571 命中 2 次；
`RadiusChainBatch<float>(...)` 命中 2 次而 `build_exe` 只接受唯一锚点。

## 3. `cycle/条` 推导（判题 c6 = 185.391 µs，1.6 GHz）

`185.391 µs × 1.6 GHz = 296 626 cycle/核`（父包 188.368 µs ⇒ 301 389）。分母 V 必须与分子同口径：

| 形状（D=2 f32 m=15232 bn=40 r=6） | 臂（本地实测） | V=调用数/核 | lane/核 | Σnq | Σ处理 nq |
|---|---|---|---|---|---|
| n=1960 k=17 | UbDirect | **6 391.2** | 9 627 194 | 15 232 | 15 232 |
| n=1960 k=31 | UbDirect | 6 391.2 | 9 648 643 | 15 232 | 15 232 |
| n=1960 k=32 | Tile4Scan | **3 879.6** | 5 440 363 | 15 232 | （Tile4 自算 qchunk） |
| n=754 k=32 | GridScan | **4 778.1** | 1 764 552 | 15 232 | — |
| n=5184 k=17（repo 探针，CSR 臂） | **CSR** | **1 033.1** | — | 15 200 | — |
| n=8000 k=17（本地强制 RunRange） | UbDirect | 36 095.6 | 26 050 366 | 15 232 | 15 232 |

`296 626 ÷ V`，三种分母口径：

| 臂 | 每调用条数 (cyc/条) | 每 64-lane repeat | 每 512-lane op | 实际吞吐 |
|---|---|---|---|---|
| UbDirect (n=1960,k=17) | **46.4** | **1.97**（硬件 1.2） | **15.8**（硬件 18–28） | **32.4 lane/cycle** |
| Tile4Scan (n=1960,k=32) | 76.5 | 3.49 | 27.9 | 18.3 lane/cycle |
| GridScan (n=754,k=32) | 62.1 | 10.8 | 86.1 | 5.9 lane/cycle |
| CSR (n=5184,k=17) | **287.1** | — | — | 2.7 调用/查询，60 标量/查询 |

**"指令数"是总量还是含重复次数**：两者都量了。UbDirect 一次调用平均铺 1 506 lane
（≈29.4 个 64-lane repeat，≈2.94 个 512-lane op），所以
"6 391 条/核"与"150 425 个 64-lane repeat/核"是同一堆工作的两种记法，**除出来的 46.4 与 1.97 不能混用**。
判据 400–600 只在"把一次调用当一条指令"这一口径下发问，而该口径给 **46.4**。

⇒ **没有任何口径落进 400–600。** UbDirect 的真实价（1.97 cyc / 64-lane，15.8 cyc / 512-lane）
**贴着或优于本仓的紧凑循环价**，说明它的时间就是算术本身。

## 4. 臂归属（本地实测，`ALIGN x=64 y=64` 之后）

`ARMQC` / `ARMNQ` / `PNQ` 原文（n=1960 k=17）：

```
ALIGN x=64 y=0 o0=64 o1=64
ARMQC qc=0 ub=40 t4=40 gs=0 vg=0
ARMNQ qc=0 ub=15232 t4=15232 gs=0 vg=0
```

（`ub` 与 `t4` 都进说明 UbDirect 先 return false、Tile4Scan 接管；`gs=0` ⇒ Tile4Scan 返回 true。
`gs≠0` 才是 GridScan 赢。）

| 形状 | 臂掩码 | 解读 |
|---|---|---|
| n=1960 k=17 / k=31 | `2` | **只进 UbDirect ⇒ UbDirect 赢** |
| n=754 k=17 | `2` | UbDirect 赢（旧口径下这里是 GridScan，**对齐后翻案**） |
| n=1960 k=32 / k=8 | `6` | UbDirect 被 `(kk&7)==0` 拒 ⇒ **Tile4Scan 赢** |
| n=754 k=32 | `14` | n<1024 被 Tile4 拒 ⇒ **GridScan 赢** |
| n=300 k=17 | `14` | n<512 被 UbDirect 拒 ⇒ GridScan |
| n=8000 k=17 | `2` | 本地强制 RunRange 时 UbDirect；**平台上 n≥4096 是 CSR，此路不存在** |

⚠️ 对齐前（沿用冻结 census 的驱动）同一个 n=1960/k=32 读到 `gs` 赢、n=754/k=17 也读到 `gs` 赢
—— 那是 `std::vector` 16 B 对齐造成的假象。**凡用 `drv.cpp` 做的臂普查，结论都要先过 64 B 对齐这一关。**

## 5. 反证：处方要删的"每查询 GM 点读"在 UbDirect 里不存在

n=1960 / k=17 / UbDirect，逐核（40/40 一致）：

```
核  arm  nq  pq   vec   lane   scal  getgm dcc  bar
0   2    380 384  6444  9707960 29424 0     25   3673
1   2    381 384  6444  9707900 29424 0     25   3673
```

- **`getgm=0`（40/40）**：内层循环**零 GM 标量读**；
- **`dcc=25`**：整核 380 条查询只发起 25 次 `DataCopy`（点集 CH=4096 分块 = 1 次 + 落盘 pad），
  **点集每核只搬一次**，不是每查询一次；
- `scal≈29 000/核`（76/查询）全是 UB 标量（7.4 cycle），不是 GM 标量（73 cycle）。

⇒ "把点集搬进 UB、让内层零 GM 读"在 UbDirect 臂里**已经是现状**（父包 `uEnd=183808` 的 8 槽表就是它的
UB 布局，见 `radius.cpp` L3168–3185，未改动）。处方在该臂无操作可做。

## 6. 真因（分臂，逐条带读数）

**A. `n<4096 ∧ k%8≠0` ⇒ UbDirect（已知 6 391 条/核，32.4 lane/cycle）**
时间 = 9.63 M lane 的算术，已到紧凑循环价。6× 只能靠**减少 lane**（空间剪枝 / 换算法族），
不是搬运。旁证：`v2431-c6sort` 删掉 10% 向量指令 + 全部逐命中标量排序 + 每查询一道 `PIPE_ALL`
只值 **−0.65%**。

**B. `4096≤n<8192` ⇒ CSR（repo 探针 `build/c6stage_probe_out/c6s_c6-n5184-m15232-k17-f32.log`）**

```
STAT dc=98282 get=451028 set=465268 vec=41325
ST2 gath=411 dcCalls=477 sf=3683 wait=3714 bar=25568 getGM=0 wrmCalls=0
```

÷40 核、÷15 200 查询 ⇒ **每查询 2.7 条向量调用、60.1 次标量 get/set、1.68 道屏障**，
`getGM=0`。287 cyc/条 的真相是**每查询串行标量链**（V→S 回读计数 / 逐命中取下标 / 空槽填），
即 §0.2 里已立项的 `q-vs` 线。GlobalCSR 本来就是 `DataCopy` 分块搬点，
**点集摆位与它无关**。

**C. `n<4096 ∧ k%8==0 ∧ n≥1024` ⇒ Tile4Scan（3 880 条/核，18.3 lane/cycle）**
有 ~1.6× 的价差空间，但构成是 `GatherMask 30.1% + Duplicate 30.4% + Adds 19.8%` 与
**每核 51 400 次标量**（135/查询）；同样不是"点集在 GM"造成的。

**D. n≈8000 被算术反证**：本地强制 UbDirect 时需 36 096 条/核，
`296 626 ÷ 36 096 = 8.2 cyc/条`，低于 512-lane op 的 18 cycle 下限 ⇒ **不存在**这种 c6 形状；
n=8000/k=32 走 Tile4Scan 时 0.54 cyc / 64-lane repeat，同样低于硬件 1.2。
⇒ 将 `n≈8192`、点集 64 KB 当 c6 的 UbDirect 形状，与实测时间预算**互相矛盾**。

## 7. 判定

| 判据（派工原文） | 实测 | 结论 |
|---|---|---|
| 400–600 cyc/条 ⇒ 建包 | 46.4 / 76.5 / 62.1 / 287.1（四种口径/四臂） | **不成立** |
| 5–20 ⇒ 指令数问题 | 46.4（API 调用口径）最接近，但拆到 repeat 只有 1.97 | 也不是"条数太多"：UbDirect 的条数就是距离工作量 |
| 内层是否已纯 UB ⇒ 是则报不建 | `getgm=0`、`dcc=25`、点集每核 1 次 | **已纯 UB ⇒ 不建** |

**不建包。** 若后续仍要打 c6，正确的两个方向（都不是 UB 摆放）：
① CSR 臂（n≥4096 那半个 c6 分箱）把每查询 60 条标量 + 1.7 道屏障压下来 —— 已有 `q-vs` 立项；
② Tile4Scan 臂把 30% 的 `GatherMask` + 30% 的 `Duplicate` 与 135 标量/查询降下来。
两条都必须**先钉住 c6 的 n 与 k**（目前只有 `n<8192` 是判题机读数），否则炮打空气。

## 8. 复现

```
python -X utf8 -B build\c6ub\probe_ub.py v2571-yub          # 编译 ~130 s，11 形状
python -X utf8 -B build\c6ub\rerun.py  v2571-yub n1960-k17-r6 n1960-k32-r6 n754-k32-r6
python -X utf8 -B build\c6ub\run_arm_census.py v2571-yub    # 臂普查（含 n≥4096 的 CSR 分箱）
```

产物：`build/c6ub/_out/_tu_c6ub_v2571-yub.cpp`（打过补丁的 TU）、`_c6ub_v2571-yub.exe`、
`*_b40_c6ub.txt`（逐形状输出，全部与 golden 逐字节 PASS）。
