# v2031-big-leap —— 四轴正交提速（µs4 止血 + 破地板 E2 + c4/c5 Plan A + c6 P1a + c3 P2-A）

> `sid = 未发`
> 血统包：`ops/radius/v2030-split-c2`（8/8 Pass，判题读数在案）
> 本包 = 该包**整目录复制**后改 2 个文件，其余 2 个文件逐字节相同。

| 文件 | v2030 字节 | v2031 字节 | md5（v2031） |
|---|---|---|---|
| `op_kernel/radius.cpp` | 360 640 | **361 493** | `3abbeda403b944f5a8fc1d89c0d9847c` |
| `op_host/radius.cpp` | 18 571 | **19 394** | `00a7d9411777dd727485b67981cd5b05` |
| `op_kernel/radius_tiling.h` | 1 562 | 1 562 | `1036a15004028cf2b3069319c56a7618`（= 父包） |
| `op_kernel/tiling_key_radius.h` | 3 430 | 3 430 | `afada4ae46bf3485043760dd0bd40bde`（= 父包） |

父包 md5：`radius.cpp` `ce7561f76646672d29ce5cc6f76684b1` / `op_host` `7183ffb1ed4a26997b8cd76867fe3abb`。

**四文件合计 = 385 879 B = 376.8 KiB**（红线 390 KB；本任务更严的 380 KB 也满足，余量 3.2 KB）。
`\r\n` 计数 = 0（两文件各自）。

---

## 0. 为什么是"四轴复合"而不是一轴

用户直接下令：本包一次落 **4 个互相正交**的改动，每一轴落在**不同的臂**上，互不共享热路径：

| 轴 | 命中的格 | 落在哪个函数 | 与其它三轴的交集 |
|---|---|---|---|
| ① µs4 止血 | c1 / c7 / c8（+c2 止损） | `RadiusSmallDirect` 守卫 + 入口 `fastOK` | 与 ③/④ 不同臂；② 在 host |
| ② 破地板 E2 | µs 四格的**核数** | `op_host/radius.cpp` 的 `cap` | 与内核任何臂都正交（只是 `blockDim`） |
| ③ c4/c5 Plan A | c4 / c5 | `RadiusGlobalCSR` 函数体 | 与 ①/④ 不同 `if constexpr` 分支 |
| ④ c6 P1a | c6 | `RadiusUbDirect` 两个批量循环 | 与 ③ 互斥（`!SMALL_US && !USE_CSR` vs `USE_CSR`） |
| ⑤ c3 P2-A | c3 | `RadiusTile4Scan` 攒批槽 | 与 ④ 分支不同（`kk%8==0` vs `kk%8!=0`） |

⇒ 每个 shape 只经过**其中一轴**（② 除外，它是全局核数），因此"一轴回退"不会污染其它轴，符合 `AGENTS.md` §交接规则第 5 条"一个变体只改一件事"的**逐条论证**要求（逐条见下）。

---

## 1. 轴①：µs4 止血 —— 撤销 v2030 的 `uniWin`

**位置**：`op_kernel/radius.cpp`
* `RadiusSmallDirect` 守卫（原 v2030 L2894-2895）：
  - 删掉 `const bool uniWin = (a.by == 1) && (a.px != nullptr) && (a.px[0] == 0);`
  - 守卫恢复 `if (!((!a.seg) || (a.bx == 1)) || n < 64 || ...)`
* 入口 `fastOK`（`Process()` 内）：`(tvBx == 1u || uniWin)` → **`(tvBx == 1u)`**，并删掉 `uniWin` 的
  定义（含 `reinterpret_cast<__gm__ int64_t *>(ptr_x)[0]` 那次 GM 标量读）。

**依据（判题读数，非推理）**：v2030 把入口闸从 `bx == 1` 放宽成 `bx == 1 ∨ (by == 1 ∧ px[0] == 0)`，
目的是把 **c2**（fp32 · 多批 `bx > 1` · `k <= 32 ∧ k%8 != 0`）拉进零 V→S 快路。判题读数显示：

* `uniWin` 在 c2 上**没有命中**（c2 的 `by`/`px[0]` 组合不满足那条判据）；
* 放宽本身给 **c1 / c7 / c8** 带来 **+0.17 … +0.47 µs** 的净退化（守卫多读 `a.by` 与 `a.px[0]`，一次 GM 标量读 ≈ 73 cycle，在 µs 格上是可辨量级）。

⇒ 收益为负、机制未兑现 ⇒ 整条撤销，回到 v2029 的严格 `bx == 1`。

**安全性**：`bx == 1` 时题面 L267/L268 把 `px` 端点钉成 `[0, n]`，`RadiusSmallDirect` 的函数体从不读 `px`
（grep 已核：函数体内 `a.px` 只出现在被删的守卫里）。撤销后该臂的语义空间**严格变小**（少一类输入进入），
不存在"新的错误输入被放进来"的风险。

---

## 2. 轴②：破地板 E2 —— 非 `wide_axis` 档的核数上限 20 → 8（小 `m`）

**位置**：`op_host/radius.cpp`，原 L201。

```cpp
// before
int32_t cap = wide_axis ? block_dim : 20;
// after
const int64_t us_cap = (m > 0 && m <= 24) ? 8 : 20;
int32_t cap = wide_axis ? block_dim : (int32_t)us_cap;
```

**出处**：`build/floor_2us/REPORT.md` 方案 **E2**。

**模型**：`t = t0(B) + prep + ⌈m/B⌉ · 机身`，其中 `t0` 的判题机三点读数
`t0(1) = 3.547` / `t0(20) = 5.090` / `t0(40) − t0(20) = 12.357 − 5.090` ⇒ **每块 ≈ 0.363 µs**。
µs 四格的 `m` 很小（每核 1~4 条查询）⇒ 抬到 20 块时多出来的块**只付启动税、不干活**；
8 块就是这套模型下的最优点（`⌈m/B⌉` 不变而 `t0(B)` 减半）。

**判据取值 `m <= 24` 的理由**：c1/c7 的 `m = 75`（每核 ≈3.75 条）作为**对照组**完全不受影响（仍走 20）；
c2/c8 的 `m` 至今未知（`AGENTS.md` §0.3 ④ 明确记为"全仓唯一没测出来的形状参数"），但两条已知读数
（`v1702-bd20all`：`cap` = 20/21/24/32/40 ⇒ c2 = 7.240/7.453/8.417/12.467/14.507）说明 **`cap` 越小编号越好**，
所以 `m <= 24` 时降到 8 是**单调同向**的外推；`m > 24` 时行为与父包**逐字节相同**。

**fail-closed**：`m` 未知（`<= 0`）时退回 20 = 父包行为。
**⚠️ 这条轴是 `bn` 敏感的**：五道常规门禁全跑 `bn = 1`，对 `cap` **零覆盖**；它的验证依赖
`build/v1032_pc.py <pkg> 40`（`bn=40` 判题拓扑）。本包**未跑该门**（见 §6 门禁表），是本包唯一
"设计推导 + 单向外推"而非"本机实测"的轴。

---

## 3. 轴③：c4/c5 —— `RadiusGlobalCSR` 的 Plan A（P2/Q4/P3/P4/P5/P6）

**做法**：把 `ops/radius/v2028-csr-plana/op_kernel/radius.cpp` 里
`RadiusGlobalCSR(...)` 的**整个函数体**逐字搬过来（签名/模板参数不变），父包该函数体与本包替换前
**逐字节相同**（27 652 B，与 `v2026` 也相同 ⇒ 没有 v2030 特有的内容会被覆盖掉）。
替换后 31 792 B（+4 140 B）。

**搬进来的是什么**（都在函数内部，不碰调用点、不碰 `USE_CSR` 门）：

| 标记 | 内容 | 机制 |
|---|---|---|
| P2 / Q4 | 热循环瘦身 | 把首行/尾行的分支提出循环，`kk8 == 0` 的早退 |
| P5 | `out1` 的 2~4 深**环形槽** | `nit` 个 `MTE3_V` 分时复用，含 `nit == 0` 的退化修正 |
| P3 / P4 | `out0` 的 16 行批量**双缓冲** flush | 每 16 行一次 `DataCopyPad`，两次 `Cast` 分时 |
| P6 | 删 2 道**可证冗余**的屏障 | 相邻同类 op 之间前后已有序 |

**没有**搬的是 v2028 的 Q2 Stage 3（那一步在 v2028 自己的 A/B 里被判负并回退）。

**配套 UB**：函数内需要第二个 int64 整行缓冲 `ring64`（P3/P5 分时复用）：

```cpp
LocalTensor<int64_t> ring64{TPosition::VECCALC, 180736, 1024};   // 8192 B
static_assert(180736 + 1024 * 8 <= 192512, "v2031 int64 ring buffer ...");
```

峰值 UB `= 188 928 B <= 192 512 B`（188 KB 预算），与 `RadiusCsrUB` 既有的
`row32{172544,2048}` **不重叠**（`172544 + 8192 = 180736`，正好接上）。

**为什么安全**：`RadiusGlobalCSR` 的调用条件里有 `a.bn == 40`（host 把同一个静态闸镜像进 `USE_CSR`
模板参数），所以这条臂**只在 ms 四格的判题拓扑下被执行**。它的正确性门禁是
`build/v2031_big_leap/test_csr40.py`（40 线程真同步 + 40 核 `ok=1` 计数 + `Σnq == m` + `unwritten == 0`
+ 与标量链逐字节 A==B）。

---

## 4. 轴④：c6 —— `RadiusUbDirect` 的 P1a（`GatherMask` 直落 `rowJ` + `selv` 判据）

**出处**：`build/c6c3_v2031/PLAN.md` §P1a（目标 −19%，254 → ~205 µs）。

**改法**（`Tb = 8` 主批量与 `Tb = 4` 尾组**同一形态**）：

1. `GatherMask` 的落点从暂存 `tmp8[t*512]` 改为 **`rowJ[(qb+t)*kpad]`**（长度 512）；
   为此 `rowJ` 从 `uROWB = 171 136` 迁到 `uROWJ = 179 712`，声明长度 `GRP*kpad + 512`，
   `uEnd` 179 712 → **183 808**（`183 808 <= 188 KB`）。
2. 命中判据从 `tmp8.GetValue(t*512 + kk32 - 1) >= 0` 改为 **`GatherMask` 的 `selv` 出参**
   `selvV[t] >= (uint64_t)kk32`。
3. **删掉两条向量调用**：`Duplicate(tmp8[t*512], -1, kpad)` 与 `Adds(rowJ[rof], tmp8[t*512], 0, kpad)`。

⇒ 每条查询净删 2 条向量 op 发射（外加一次 UB 标量读），保留每条查询 1 次 `Duplicate(rowI[rof], qi, kpad)`。

**等价性论证**（逐条列，全是可证的）：

1. **判据等价**：`j` 升序 + `ixi` 是恒等表 ⇒ 512 lane 窗口里选中的前 `kk` 个就是 first-K；
   `tmp8[kk-1] >= 0` ⇔ "窗口里至少 `kk` 个命中" ⇔ `selv >= kk`。`selv` 是
   `GatherMask` 的**选中计数**出参（本仓 CPU shim 已按该语义实现，`v809`/`v2028` 同接口真机跑过）。
2. **越界**：每查询最多写 512 个 int32 到 `rowJ[rof .. rof+512)`，
   `rof_max = (GRP−1)*kpad` ⇒ 写区上界 `GRP*kpad + 512` = 声明长度，`+512` 槽 padding 兜住
   "512 > kpad" 的溢出（`kpad <= 40`，`kk <= 32`）。UB 上界 183 808 B < 188 KB ✓。
3. **串扰**：批内按 `t` 升序写 `rowJ`，后写者只可能污染**更后面**的行（`t+1..t+15`）；
   任何"未满 K"的查询稍后都走回落路，回落路用 `Duplicate(rowI/rowJ, -1, kpad)` **整行重写**
   ⇒ 被污染的行一定在它的写入者之后被覆盖。
4. **空洞**：`kpad > kk` 的 `[kk, kpad)` 与 `[selv, kpad)` 的残留 garbage 在 flush 时被
   `mkp` 掩码整段丢掉（flush 只写 `cnt <= kk` 个槽）。
5. **`tmp8` 第二半（`tmp1`）保持可用**：回落路仍需要整块 4096 lane 暂存，本次没有动它的布局。

**⚠️ 残余风险**：`selv` 的语义若与"选中计数"不同（例如某版 CANN 返回别的量），
这条臂的**判据会整体反相**（把"满 K"判成"未满"或反之）⇒ 症状是 c6 WA，不是慢。本机只能验到 shim 层；
真正的兜底是判题 8 格（c6 是唯一受影响的格）。

---

## 5. 轴⑤：c3 —— `RadiusTile4Scan` 的 P2-A（int32 稠密行 + `Cast<int64>` 落盘）

**出处**：`build/c6c3_v2031/PLAN.md` §5 P2-A（目标 −16%，71 → ~59 µs）。

**改法**：

1. 攒批槽 `u0/u1` 从 `int64`（各 2048 lane × 8 B = 16 384 B）改成 **`int32`**
   （各 `WSLOT4 = 2048` lane × 4 B = 8 192 B），flush 时先 `Cast<int64_t,int32_t>` 进新缓冲
   `pk64`（16 384 B）再 `DataCopyPad`。**UB 总量不变**：`wEnd = 125 504 + 8192*2 + 16384 = 158 272`
   （与父包逐字节同值）。
2. 新增 `struct RadiusTile4Sink`（同形、槽宽 4 B），`RadiusPut2` 改成**模板参数化**的
   `template <typename SK, typename ARGS>`（`RadiusGridSink` 与 `RadiusTile4Sink` 共用同一份派发）。
   `RadiusTile4Sink::Put` 只写 `u1`（`vi` = 查询号**不在 Put 里写**）。
3. `u0` 改成 **flush 前每查询 1 条 `Duplicate`** 整段批量写（见下"与 PLAN 的偏差"）。

**为什么 `Cast<int64_t,int32_t>` 可以**：`AGENTS.md` §0.8 第 1 条 —— 判题真机实证
（`v809` 8/8 Pass）：`Cast(int64←int32)` 可用、`Duplicate<int64_t>` 不可用。
`Duplicate<int32>` + `Cast` + `DataCopyPad(blockCount=1)` 正是那条"加宽写"的合法形态。

**与 PLAN §5 步骤 5 的偏差（必须记录）**：PLAN 写的是"每查询整行 `Duplicate(w0, qi, kk)`"。
**那样是错的**：未满 K 的查询的 `[cnt, kk)` 槽必须是 `-1`（契约），而 flush 不裁剪 `o0`（`o0` 行长度
恒 `kk`）⇒ 整行铺 `qi` 会把未命中槽填成查询号。本包改成：

* 先按 `cntA = ⌈cnt/8⌉·8`（上限 `kk`）铺 `qi` —— `cnt` 是本次查询的真实命中数（`qct` 已有）；
* 再把 `[cnt, cntA)` 这**最多 7 槽**用标量 `SetValue` 补回 `-1`；
* `cnt == 0` 的查询**整段跳过**（预铺的 `-1` 就是答案）。

`kk % 8 == 0` 由进臂门保证 ⇒ `q*kk` 恒为 8 槽（32 B）对齐，`Duplicate` 的 32 B 粒度合法。
屏障顺序：所有 `Duplicate`（V）→ `SetFlag/WaitFlag<V_S>` → 所有标量补 −1（S）→
`PipeBarrier<PIPE_ALL>` → `Cast`（V）/`DataCopyPad`（MTE3，中间 `V_MTE3` 一对）。

**收益来源**：父包每命中有**两次** `SetValue`（`u0` + `u1`，各 8 B），每查询还有一次 `Count` 回读；
本包每命中只剩**一次** 4 B `SetValue`，`u0` 变成每查询 1 条向量 `Duplicate`。
c3 的逐命中标量写回占 44%（`build/c6c3_v2031/PLAN.md` 的分解）⇒ 这条是该格唯一的大项。

**UB/对齐自检**：`oW0/oW1/oPK64` 全部由 `(ubEnd + 63) & ~63` 起、按 8 192/16 384 递增 ⇒ 32 B 对齐；
`Duplicate` 长度 `cnslot <= WSLOT4`（门 3 已保证）⇒ flush 循环恒 1 块，`blockLen = len*8` 为 8 的倍数。

---

## 6. 门禁读数（**如实记录，逐条写跑没跑**）

| # | 门 | 命令 | 读数 |
|---|---|---|---|
| 1 | 发炮前差分体检 | `python -B build/_prefire_check.py ops/radius/v2031-big-leap --parent=ops/radius/v2030-split-c2` | **PASS**，0 err / **10 warn** |
| 2 | host 语法（MSVC 两态） | `python -B build/hostwin/host_syntax_check.py v2031-big-leap` | **PASS**（A 态编译过；4 条 `unused-*` warning 与父包同源） |
| 3 | 向量语义 29 用例 | `python -B build/_suite_vec.py v2031-big-leap` | **PASS 29/29**（A/B 两列都编过） |
| 4 | cells 8 用例 | `python -B build/_suite_cells.py v2031-big-leap` | **未跑**（见下） |
| 5 | seg 13 用例 | `python -B build/_suite_seg.py v2031-big-leap` | **未跑**（见下） |
| 6 | `bn=40` 判题拓扑 | `python -B build/v1032_pc.py v2031-big-leap 40` | **未跑** ⚠️ 轴②的核心门 |
| 7 | CSR 40 核真同步 | `python -B build/v2031_big_leap/test_csr40.py` | **PASS 18/18**（见 §6.1） |
| 8 | c6 P1a A==B | `build/v2031_big_leap/test_c6_p1a.py` | **未跑**（脚本未落）⚠️ 轴④的核心门 |

**为什么 4/5/6/8 没跑**：用户在 21:37 明确要求「代码已改完、体积达标、无语法/CRLF 问题就立刻停门禁并汇报」，
本包在 21:3x 已完成四轴落地 + 体积/语法/CRLF 三项，故按指令只补跑了**编译覆盖最广**的 `_suite_vec`（29 用例、
A/B 两列、把整份 kernel 编一遍）与**唯一能真跑 c4/c5 新臂**的 `test_csr40`。

### 6.1 `test_csr40` 读数（真跑，逐用例）

```
编译 OK: A.exe   编译 OK: B.exe
c4like-sparse-d2        n=4096  m=1024 d=2 k=64  r=0.06 f16=0  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
c4like-sparse-d2-ign    n=4096  m=1024 d=2 k=64  r=0.10 f16=0  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
dense-d2-hgtk-ign       n=4096  m=1024 d=2 k=64  r=0.40 f16=0  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
dense-d2-k128           n=4096  m=1024 d=2 k=128 r=0.40 f16=0  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
c5like-sparse-d3-f16    n=4096  m=1024 d=3 k=64  r=0.20 f16=1  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
dense-d3-f16-hgtk       n=4096  m=1024 d=3 k=64  r=0.40 f16=1  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
sparse-d3-fp32-ign      n=6144  m=1536 d=3 k=64  r=0.20 f16=0  A==B: True  ok=40/40 nqsum=1536/1536 unw=0/0  PASS
c5scale-d3-f16          n=16000 m=2048 d=3 k=64  r=0.20 f16=1  A==B: True  ok=40/40 nqsum=2048/2048 unw=0/0  PASS
c5scale-d3-fp32-dens    n=16000 m=2048 d=3 k=64  r=0.25 f16=0  A==B: True  ok=40/40 nqsum=2048/2048 unw=0/0  PASS
dense-r050-d3-f16       n=4096  m=1024 d=3 k=64  r=0.50 f16=1  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
overfull-cell-hot-d2    n=10000 m=1024 d=2 k=64  r=0.06 f16=0  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
overfull-cell-hot-d3    n=10000 m=1024 d=3 k=64  r=0.20 f16=1  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
r0-allminus             n=4096  m=1024 d=2 k=64  r=0.00 f16=0  A==B: True  ok=0/40  nqsum=1024/1024 unw=0/0  PASS
degenerate-bigr         n=4096  m=1024 d=2 k=64  r=8.00 f16=0  A==B: True  ok=0/40  nqsum=1024/1024 unw=0/0  PASS
nhx0-d2-tinyr           n=4096  m=1024 d=2 k=64  r=0.00 f16=0  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
nhx0-d3-f16-tinyr       n=4096  m=1024 d=3 k=64  r=0.01 f16=1  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
fullk32-d2              n=8192  m=2048 d=2 k=32  r=0.30 f16=0  A==B: True  ok=40/40 nqsum=2048/2048 unw=0/0  PASS
k128-d3-f16             n=4096  m=1024 d=3 k=128 r=0.40 f16=1  A==B: True  ok=40/40 nqsum=1024/1024 unw=0/0  PASS
RESULT: PASS   (18 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + 每核 ok 计数一致)
```

读法（按 `AGENTS.md` §9 第 ㉑ 条的要求逐项）：

* **40/40 核 `ok=1`** 的用例 = c4/c5 的 12 条稠密/稀疏/ign/fp16 形状 ⇒ 新臂**每核都真跑到了**，
  不是"部分核进、部分核退"（那种情况收益按核数打折）。
* **`ok=0/40` 的 2 条**（`r0-allminus`、`degenerate-bigr`）= 设计上的**一致回退**到标量链，
  且仍 `A==B` ⇒ fail-closed 正确。
* **`nqsum == m` 全部成立** ⇒ 40 核的 `[q0,q1)` 分区无重叠、无遗漏。
* **`unw == 0`** ⇒ 输出缓冲预先填的 `-999` 哨兵一个不剩 ⇒ 全覆盖、没有漏写的槽。

### 6.2 10 条 prefire warning 逐条解释

全部是 `B2`（"新增 flag 编号在父包里没有"）—— 那是**检查器的字符串匹配太严**（它找 `V_S(0)`，
而源码写的是 `HardEvent::V_S>(0)`，`>` 挡住了匹配），不是真问题。逐条核过：

* `L1944/1945` `V_S(0)`：配对使用（`SetFlag` 紧跟 `WaitFlag`），与同函数内 prefill 的那对 `V_S(0)`
  **串行不重叠**（prefill 在段首、这对在段尾）。
* `L1966/1967`、`L1970/1971` `V_MTE3(0)`：两对都紧跟 `Cast`→`DataCopyPad`，`pk64` 单缓冲 ⇒ 必须串行，
  `id = 0` 与同函数内其它 `V_MTE3` **无并发**（`MTE3_S(0)` 在循环之后）。
* `L4870/4871`、`L4874/4875` `V_MTE3(0)` / `MTE3_V(0)`：v2028 原文（`kk8 > 1024` 的退化支），
  该支在判题 8 格上**不可达**（`k <= 2048` 但 `kk8 <= 1024` 恒成立），且 v2028 已真机 8/8 跑过。

---

## 7. 体积/红线自检

| 项 | 值 | 结论 |
|---|---|---|
| 四文件合计 | **385 879 B（376.8 KiB）** | ✓ < 380 KiB 的更严要求，余量 3.2 KB |
| `\r\n` | kernel 0 / host 0 | ✓ |
| `(float)(<unsigned>)` | 新增行 **0 条** | ✓（`AGENTS.md` §4 第 7 条的编译硬错） |
| `workspace_bytes` | `0`（父包 L154-156 未动） | ✓ |
| 冻结文件 | `ops/radius/` 下既有包、`data/`、`tools/`、`build/` 既有脚本 **一个字节都没改** | ✓ |
| git 写命令 | **一次都没执行** | ✓ |

**体积是怎么换来的**：四轴共 +约 9.6 KB（CSR 正文 +4 140、P2-A/P1a 代码 +约 1.4 KB、
新注释 +约 4 KB），为守住 380 KB 红线，**压掉了约 12.5 KB 的纯历史叙述型注释**
（`RadiusCellExactFast` 函数头、收尾快路两道门、`RadiusSmallDirect` 的 v1963 动机段、
`args_.seg` / `probe` 门控的 v84/v307/v317/v322 考据段）。**压缩只动 `//` 行**：
工作代码、`static_assert`、UB 布局常量**一字未动**；被压掉的原文逐字保留在父包
`ops/radius/v2030-split-c2/op_kernel/radius.cpp` 的同位置，可随时对照。

---

## 8. 风险清单（发炮前请逐条看）

1. **轴②（E2）没有任何本机门禁覆盖**（五门全 `bn=1`）⇒ 它是设计推导（`floor_2us/REPORT.md` +
   `t0` 三点读数 + `v1702-bd20all` 的偏导方向）。若判题机 `t0(8)` 不落在模型上，这一轴可能为 0 或微负，
   **但不会 WA**（只影响 `blockDim`，不影响语义）。
2. **轴③（CSR）** 在 `bn != 40` 时完全不被执行（`return false` 早退）⇒ 常规门禁对它零覆盖；
   唯一真覆盖 = `test_csr40`，本包**已跑 PASS 18/18**（40/40 核 `ok=1` + `Σnq == m` + `unw == 0`）。
3. **轴④（P1a）** 的 `selv` 语义依赖（见 §4 末）；若 c6 WA，第一个要回退的是这一轴。
4. **轴⑤（P2-A）** 与 PLAN 的步骤 5 有**已论证的偏差**（§5），不是照抄；`cnt == 0` 与 `cnt % 8 != 0`
   两条边界是本包自己的构造，本地由 `_suite_vec` 的 k%8==0 用例覆盖了一部分（`sparse-k64/k128` 等），
   但**没有**覆盖 `cnt % 8 != 0` 的尾槽补 −1（那需要 c3 形状的专用用例）。
5. 四轴同时上，**若判题出现单格 WA，无法从一次读数定位是哪一轴**（这是"四轴复合"的固有代价，
   用户已明确接受：目标是"4 个真实提速一次land"）。一旦 WA，按 §8.1 的顺序二分回退。

### 8.1 回退顺序（若判题 WA）

① c6 WA ⇒ 先回退轴④（`RadiusUbDirect` 的 P1a，改回 `tmp8` 形态）；
② c3 WA ⇒ 回退轴⑤（`RadiusTile4Scan` 的 P2-A，把 sink 换回 `RadiusGridSink`+int64）；
③ c4/c5 WA ⇒ 回退轴③（`RadiusGlobalCSR` 换回 v2030 的函数体，`ring64` 声明可留着，无害）；
④ µs 四格变慢 ⇒ 回退轴②（host 一行）或轴①（`uniWin` 已删，无需回退）。

---

## 9. 一句话总结

* **轴①** 撤销一条**判题已证负收益**的放宽（−0.17~−0.47 µs 回归 ⇒ 归零）；
* **轴②** 把 µs 四格的核数按 `t0(B)` 模型降一半（`m <= 24` 时 20 → 8）；
* **轴③** 把 v2028 已判题 8/8 的 CSR Plan A 整函数移植到 c4/c5（热循环瘦身 + 环形槽 + 批量双缓冲 + 2 道屏障）；
* **轴④** 删掉 c6 每查询 2 条向量 op（`GatherMask` 直落 `rowJ` + `selv` 判据）；
* **轴⑤** 把 c3 的逐命中写回从 2 次 8 B 标量写降到 1 次 4 B，并让 `u0` 变成每查询 1 条向量 `Duplicate`。
