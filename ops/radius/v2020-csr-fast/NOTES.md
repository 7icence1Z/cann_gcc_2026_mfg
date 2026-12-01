# v2020-csr-fast —— 无全局 `poolBad` 的 40 核全局 CSR 流式命中臂

> **状态：六门全绿（本地语义门禁），未发炮。** 全部性能数字都是 `[UNVERIFIED]`，本机无 NPU、无判题额度。
> 包内 sid：**未发**。

## 1. 血统（唯一变量）

| 角色 | 包 | `op_kernel/radius.cpp` md5 |
|---|---|---|
| **基线（整目录复制）** | `ops/radius/v2019-c2logn-us4clean` | `5cbd35c20aa2f9057be445389ac5b1a0` |
| 机制来源（只搬 `RadiusGlobalCSR` 臂） | `ops/radius/v2013-global-csr` | `f67841de34a05ff87d9abcb0f5d19125` |
| 本包 | `ops/radius/v2020-csr-fast` | `89189ae74ccc638496ef249780024228` |

与 v2019 的 diff：**纯新增 562 行、删除 0 行**（`difflib` 逐行核；`op_kernel/radius.cpp` 343 806 B）。
v2019 的 c2 `O(log n)` 倍增建表、`SmallDirect` 死码清理、c6 512 档继承等**一个字节都没动**；
v2013 的 c4/c5 `RadiusGlobalCSR` 臂被移植进同一段 `[CORE-BEGIN]..[CORE-END]`，并升级了阶段 5。

**唯一机制变量 = 阶段 5 的候选池算法 + 池容量门**（`op_kernel/radius.cpp` L4246–L4760 新块）：

1. **删除全局 `poolBad` 门**（v2013 L4454：`neig * align8(mxTot) > pcap`）——
   它只要全场**有 1 个最挤格**超限就整包回退；c5（27 邻格 × Poisson 最大格 `mxTot ≈ 90–120`
   ⇒ `27*120 = 3240 > 2048`）必然命中，c4（9 邻格、`mxTot > 224` 即回退）在判题数据上大概率命中。
2. **取消全池 j 序归并 + 4 次 `Gather` 重排**（v2013 的 `ox/oy/oz/oj` + `ordB`，省 80 KB UB），
   改为：池按**格主序**铺一次 → 每查询向量算 `d2` → `CompareScalar` → `GatherMask` 抽出**真实命中的 j**（nh 个）
   → 对这 nh 个 j 做「升序插入 + 满 K 后与末位比较剪枝」取前 K 个。输出恒为 **j 升序**，
   与「全局扫描序 first-K」逐字节一致（含 `nh > K` 的稠密格、含跨格命中、含 `ignore_same_index` 剔除 `j == qi`）。
3. **`pcap` 2048 → 4096**（省下的 80 KB 正好翻倍池容量；UB 段末 172 544 B ≤ 188 KB，`static_assert` 守住）。
4. **单格精确 `sumPts = Σ align8(cTot[nb]) > pcap` 时只降级该格的查询为标量全扫**（j 升序、first-K 严格），
   **不整包回退、不减少 `SyncAll` 次数**（仍是 40 核一律 7 次 `SyncAll`、全部无条件执行，死锁契约与 v2013 相同）。
5. **`a.m` 上限 40000 → 131072**（已有 `o + 32 <= 8*m*k` 精确容量守卫兜底）。
6. 顺手修掉 v2013 阶段 4 的**重复写** bug：`if (DD == 3) { pSZ[dst] = vz; }` 写两次 → 删掉重复的一行。
7. `CompareScalar` / `GatherMask` 的 `count` 硬要求 **64 lane 对齐**（v2013 注释 L988）⇒ 池按 8 lane 对齐铺、
   再把末段 `[used, al64)` 补毒到 64 对齐（`al64 = (used+63)&~63`，`al64 > pcap` 时落逐格标量兜底）。

为什么不是已封方向：`CLOSED_LINES` 只关了**块级 AABB 预筛 / 一维 F2 桶 / 标量 qgrid** 三种具体实现；
本包是**已有 40 核全局 CSR 臂的容量门与阶段 5 重写**，不是那三种。`--parent` 那条 WARN 无关（本包是独立新包）。

## 2. 六道门禁（全部本地跑完，读数逐字）

| # | 门 | 命令 | 结果 |
|---|---|---|---|
| 1 | 预检 | `_prefire_check.py ops/radius/v2020-csr-fast` | `[WARN] … (0 err / 0 warn)`、`RESULT: PASS` |
| 2 | 向量套件 | `_suite_vec.py v2020-csr-fast` | **29/29 PASS**（0 个用例不一致） |
| 3 | cells 套件 | `_suite_cells.py v2020-csr-fast` | **8/8 PASS** |
| 4 | seg 套件 | `_suite_seg.py v2020-csr-fast` | **13/13 PASS** |
| 5 | 判题拓扑 | `v1032_pc.py v2020-csr-fast 40` | **8/8 PASS**（`bn=40` 真并发） |
| 6 | CSR 40 线程 | `v2020_csr/test_csr40.py` | **14/14 PASS**（含 `ok=40/40`、`nqsum==m`、`unwritten==0`） |

> ⚠️ 门 1–4 全是 `bn=1` ⇒ `RadiusGlobalCSR` 的 `a.bn != 40` 门直接回退，新臂**一次不跑**（AGENTS §0.5 ⑳）。
> 真正验证新臂的是门 5 与门 6；门 6 用真 `std::thread × 40` + 宿主栅栏造出 `HostSync40`，跑完整条 7 道屏障流水。

### 门 6 逐用例读数（`build/v2020_csr/test_csr40.py`）

```
c4like-sparse-d2          n=4096  m=1024 d=2 k=64  r=0.06 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
c4like-sparse-d2-ign      n=4096  m=1024 d=2 k=64  r=0.10 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
dense-d2-hgtk-ign         n=4096  m=1024 d=2 k=64  r=0.40 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
dense-d2-k128             n=4096  m=1024 d=2 k=128 r=0.40 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
c5like-sparse-d3-f16      n=4096  m=1024 d=3 k=64  r=0.20 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
dense-d3-f16-hgtk         n=4096  m=1024 d=3 k=64  r=0.40 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
sparse-d3-fp32-ign        n=6144  m=1536 d=3 k=64  r=0.20 A==B True ok=40/40 nqsum=1536/1536 unw=0/0 PASS
c5scale-d3-f16            n=16000 m=2048 d=3 k=64  r=0.20 A==B True ok=40/40 nqsum=2048/2048 unw=0/0 PASS
c5scale-d3-fp32-dens      n=16000 m=2048 d=3 k=64  r=0.25 A==B True ok=40/40 nqsum=2048/2048 unw=0/0 PASS
dense-r050-d3-f16         n=4096  m=1024 d=3 k=64  r=0.50 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
overfull-cell-hot-d2     n=10000  m=1024 d=2 k=64  r=0.06 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS   ★单格 >4096 点
overfull-cell-hot-d3     n=10000  m=1024 d=3 k=64  r=0.20 A==B True ok=40/40 nqsum=1024/1024 unw=0/0 PASS   ★单格 >4096 点
r0-allminus               n=4096  m=1024 d=2 k=64  r=0.00 A==B True ok=0/40  nqsum=1024/1024 unw=0/0 PASS
degenerate-bigr           n=4096  m=1024 d=2 k=64  r=8.00 A==B True ok=0/40  nqsum=1024/1024 unw=0/0 PASS
RESULT: PASS   (14 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + 每核 ok 计数一致)
```

**两个 ★ 超挤用例**的构造：`hot=1` 时后 7/8 的点集塞进中心 `[-0.012,0.012]^dd` 小盒（≈8 750 点落进同一格），
每 4 条查询有 1 条也落在热盒里 ⇒ 精确 `sumPts` 远超 4096 ⇒ 走阶段 5 的**逐格标量兜底**。
读数 `ok=40/40` 证明 40 核**全部留在 `RadiusGlobalCSR`**（不是整包回退），`A==B True` 证明与 golden 逐字节相同。

**退化档**（`r0-allminus` / `degenerate-bigr`）是 `ok=0/40` 的一致回退：`ok=0` 是本核**全部**回退，
40 核必须同值（缺一即死锁）；两者 `A==B True` + `unwritten==0` 证明回退链本身正确。

## 3. 预期增益与预登记判据（全部 `[UNVERIFIED]`）

**判据（发炮前预登记，事后照此判）**：

- **c4**：`t < 400 µs` ⇒ 机制兑现（v2013 读数 `460.366 µs`、基线 `456–466 µs`）；`t` 仍 ≥ 430 µs ⇒ 机制未兑现。
- **c5**：`t < 180 µs` ⇒ 机制兑现（v2013 `215.644 µs`、基线 `213–219 µs`）；仍 ≥ 200 µs ⇒ 未兑现。
- **反证**：若 c4/c5 任一指回基线档且 `c3` 偏离 `67.468 ± 1 µs`，先查判题机窗口与 `n` 分箱，不要当成「CSR 无效」。

**依据（设计账，不是实测）**：

- c5：`n ≈ 60000, m ≈ 5100, k=64, C=1000` ⇒ 每查询候选从 `n=60000` 降到 `27 × 60 ≈ 1620`（≈37× 少算距离）；
  v2013 的 `poolBad` 对 c5 **几乎必然成立**，所以 `460/215 µs` 的持平**恰恰与"它整包回退了"自洽**——
  本包删掉该门后 c5 才会第一次真正跑 CSR。
- c4：`n ∈ [16384,24576), m` 未知（AGENTS §0.3 的 `n` 分箱），`C=1024, G=32` ⇒ 2D 只有 9 邻格；
  但 `poolBad` 是**最坏格**判据，只要一个格 `mxTot > 224` 就回退；本包改为逐格判据后不再受最挤格牵连。
- 阶段 5 省掉的固定开销：每格一次 `O(pool)` k 路归并（v2013 最坏 `pool × 27` 次标量比较）
  + 4 次 `Gather` 重排全部删除；改为**每查询只对真实命中 nh 个 j 做插入选择**（稀疏档 nh 小）。

**已知性能风险（必须诚实记账）**：

1. **选择是每查询的标量循环**：稠密档（nh ≫ K）虽用「满 K 后末位剪枝」把大多数命中降为 1 次比较，
   最坏仍可能 `nh × K` 次 shift。判题 c4/c5 是稀疏档（命中率 10–20%）⇒ 预期 nh 小；**未在真机验证**。
2. **阶段 5 的 `out1` 写回与阶段 6 的 `out0` 填充仍是逐命中/逐槽标量 GM 写**，本轮**没有**向量化
   （`Duplicate<int32>`+`Cast(int64←int32)`+`DataCopyPad` 那条路要按行重排 `(i,id)` 对，
   正是 `v838` 已判负 +8.4 µs 的形态，见 AGENTS §0.7(d)）⇒ 明确留给下一炮，**本条不作为本包卖点**。
3. `a.m > 131072` 才回退：`m ∈ (40000,131072]` 的 shape 首次进 CSR，容量由 `o+32 <= 8*m*k` 精确守卫。
4. 池的 `sumPts` 上限 4096 lane：c5 单格 `cTot ≳ 151` 就会落逐格标量兜底（40/40 仍进 CSR，只是该格慢）。
   ⇒ 若判题 c5 有超挤格且它正好是本核瓶颈，收益会被这笔标量账吃掉一部分；**这是本包最可能兑现不足的地方**。

## 4. 与 v2013 的逐条差异（便于审阅）

| 项 | v2013 | v2020 |
|---|---|---|
| `pcap` | 2048 | **4096** |
| `ox/oy/oz/oj` + `ordB` | 有（64 KB + 16 KB） | **删**（省 80 KB） |
| 阶段 5 池序 | 全池 k 路归并成 j 序 + 4×`Gather` | **不重排**，格主序直接算 d2 + `GatherMask` 取命中 j，再升序插入取前 K |
| 全局 `poolBad` | 有（最坏格判据 ⇒ 整包回退） | **删**；逐格 `sumPts > pcap` 只降级该格查询为标量全扫 |
| `a.m` 上限 | 40000 | **131072** |
| 阶段 4 重复写 | `pSZ[dst]=vz` 写两次 | **删重复行** |
| `CompareScalar` count | `(produced+63)&~63` | `al64=(used+63)&~63`，末段补毒 |
| `SyncAll` 次数 | 7（5 阶段 + #1b/#2b 封口） | **7（不变，全部无条件执行）** |
| UB 段末 | 147 968 B | 172 544 B（≤ 188 KB，`static_assert` 守） |

## 5. 复现命令

```powershell
python -B build/_prefire_check.py ops/radius/v2020-csr-fast
python -B build/_suite_vec.py   v2020-csr-fast
python -B build/_suite_cells.py v2020-csr-fast
python -B build/_suite_seg.py   v2020-csr-fast
python -B build/v1032_pc.py     v2020-csr-fast 40
python -B build/v2020_csr/test_csr40.py
```

> ⚠️ 本包由 `build/_make_v2020.py` 生成（它会 `rmtree+copytree` 重建目录，然后从 `build/_v2020_notes.md`
> 拷回本文件）。**手改 NOTES.md 会被下一次生成覆盖**；要改就改 `build/_v2020_notes.md`。
