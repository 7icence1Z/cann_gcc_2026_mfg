# v2048-csr-fast —— `RadiusGlobalCSR` 的结构性提速（阶段 1/2/4）

> 血统：整目录复制自 `ops/radius/v2045-csr-v4/`。**只改了 `op_kernel/radius.cpp`**，
> `op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` 与父包**逐字节相同**（未动一个字节）。
> 本包**未发**（无 sid）。

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp`（本包） | 353 645 | `F35FD3402F7ADA8706775E4CADCE455D` |
| `op_kernel/radius.cpp`（父包 v2045） | 341 825 | `4D74132E01DDE19E9698D1A16718E88D` |
| `op_host/radius.cpp` | 18 571 | 同父包 |
| 其它两个头 | 1 562 / 3 430 | 同父包 |

**上传四文件合计 377 208 B < 390 000 B**（余量 12 792 B）；`\r\n` 计数 = **0**（LF-only）；
`workspace = 0` 未动；全程无 `(float)(<无符号表达式>)`（新代码里的浮点常量只有 `(float)(gn[d] - 1)`，
`gn` 是 `int32_t`）。

---

## 1. 唯一变量：三条**互相独立但同源**的取证都指向"阶段 1/2/4 的标量 UB 密集访问"

任务书列的四条瓶颈里，阶段 5 的每查询标量链**本包不碰**（见 §6 的账：它占 c4 的 97 %）。
本包只动阶段 1/2/4，且每一处都只用**本仓真机跑过**的原语（`Gather` / `Cast(int32←float)` /
`Adds<int32>` / `Add<int32>` / `Muls/Maxs/Mins(float)` / `Duplicate`）。

### (1) 阶段 1：bbox 从"全量标量扫"改成"8 段 × 16 点抽样"（`kernel.cpp` L~4455–4485）

原实现：按 `pblk=512` 切块，对**每个点**做 2–3 次 `raw.GetValue`（UB 标量读 7.4 cycle）再比值。
实测量级：c4 512 点/核 ≈ 11.7 k cycle，c5 1 536 点/核 ≈ 46 k cycle —— 纯为了求一个 `max(span/G, r)`。

现在：把 `[p0,p1)` 等分 8 段，每段相对 `p0` 再 16 对齐、用 `RadiusCsrLoadPts` 一次 DMA 进 16 点、
只对这 16 点做标量比。**抽样为什么安全（本包的核心论证）**：

* bbox 的唯一用途是 `cellSize_d = max(r, span_d/G)` 与 `gn_d = ceil(span_d/cs_d)`；
* `RadiusCsrCid` 把每维夹到 `[0, gn)`，`cs_d >= r` ⇒ 任意两点若 `|Δ| <= r` 则 `|Δ|/cs <= 1`，
  取整后格号差 `<= 1`，而"夹取"是 1-Lipschitz ⇒ 夹完仍 `<= 1` ⇒ **阶段 5 的 ±1 邻域必含全部命中**；
* ⇒ **任何 bbox（哪怕完全错）都不破坏语义**，错的 bbox 只会把 `cs` 撑大、让池更挤（走 `bad`/兜底），
  正确性由入口的 `bad` 门（`span<=0 || gn<=2` 就 40 核一致回退通用臂）兜住。
* 抽样口径是**等距 8 段**（不是"只扫前缀"）⇒ 均匀/分块输入都不会系统性低估；
  最坏低估 1 个间隔的点，即 span 少算 `span/8` 量级的一小段。
* 尾段不足 16 点直接 `continue` ⇒ 永不读 `a.x` 之外，且 `len=16` 是 `bulk` 的整数倍（fp32 unit=8 / fp16 unit=16）
  ⇒ **走不到标量尾**。

### (2) 阶段 2 点直方图：格号改成"`Gather` 解交错 + 逐维 float 夹取 + `Cast(CAST_FLOOR)`"

新增三个函数（`RadiusCsrGatherTab` / `RadiusCsrCidPlanes` / 见 §5 的未接线那条）：

* `RadiusCsrGatherTab<DD>`：用 `Adds<int32>` 倍长造 `0..pblk-1`，再翻倍出 `i*DD*4` 的**字节偏移表**
  （`Gather` 的 `srcOffset` 是字节域 —— 本仓 L4161 的 `off8`/`pbase∈{0,4}` 已实证）。
* `RadiusCsrCidPlanes`：三张 `Gather`（base 0/4/8 字节）摊成三张 float 平面 →
  逐维 `Adds(-mn)` → `Muls(iv)` → `Maxs(0)` → `Mins(gn-1)` → `Cast(CAST_FLOOR)` 出 int32 平面。
  **与标量 `RadiusCsrCid` 逐位同值**：先 `Maxs(0)` 消掉负值 ⇒ `floor == 截断`；上界是精确整数 `gn-1`。
  夹取放在 **float 域**做的理由：本仓 `Maxs/Mins` 只有 float 形态真机跑过；`Muls<int32>` 判题 RE（v365），
  int32 向量乘在 AIV 上不可用 ⇒ 乘加留给标量（每点 3 次 int 读 + 2 乘加）。
* 每块 18 条向量 op（≈512 lane）≈ 一条 0.5 cycle/lane = 摊到每点 < 1 cycle。
* D=2 的第三维 `gn[2]=1`、不 Gather z 平面。

### (3) 阶段 2 顺手缓存格号 → 阶段 4 直接读（本包收益最大的一块）

阶段 4 对**同一批点、同一批标量**把整条 `RadiusCsrCid` 再算一遍，只为拿一个 `cid`。
现在阶段 2 把 `cid` 存进 `u.dd`（点在前 `npt` 槽、查询接在 `nq` 槽），阶段 4 一次 `GetValue` 取回。

* 门：`npt + nq <= pcap`（DD=2 `pcap=4096`、DD=3 `2048`）。
  判题形状：c4 每核 512+640=1 152 ✓、c5 每核 1 536+128=1 664 ✓；装不下就走**原来的标量重算**（`!cidCache`）。
* `u.dd` 在阶段 1/2/4 期间没人用，且**阶段 3 不碰 `u.dd`**（本轮已核实）⇒ 缓存在阶段 3 之后依然有效。
* 阶段 4 点/查询两条循环都改成 `cid = cidCache ? cache.GetValue(...) : (标量重算)`；
  `!cidCache` 分支里改用同一套 `RadiusCsrCidPlanes`（不再走 3 次 `raw.GetValue`），
  且它已被 b8 用例实际跑到（`n=102400,m=8192,d=3`：2 560+205 点 ⇒ 超 `pcap` ⇒ `cidCache=false`）。

---

## 2. 门禁结果（全部本机跑过）

| 门 | 结果 |
|---|---|
| `build/hostwin/host_syntax_check.py ops/radius/v2048-csr-fast` | **PASS**（A 态；B 态开关行不存在，该门对 CSR 包只查 A 态，与父包同） |
| `build/_prefire_check.py ... --parent=ops/radius/v2045-csr-v4` | **PASS**（0 err / 0 warn；差分 191 行） |
| `build/_suite_vec.py v2048-csr-fast` | **A 列编译 OK**（29 用例的语义列）；B 列 `MrgSort` 未声明 → 见下 |
| **`build/v2048_csrfast/test_csrfast.py`（bn=40、40 线程真同步、A/B 逐字节）** | **RESULT: PASS，38/38 用例** |
| 四文件字节数 / CRLF | 377 208 B / `\r\n` = 0 |

**`_suite_vec` 的 B 列失败是父包就有的，不是本包引入**：对 `v2045-csr-v4` 原样跑同一条命令，
报的是同一处 `MrgSortSrcList` / `MrgSort` 未声明（该 shim 没拼 `shim_sort32.h` 的排序实现）。
CSR 包的语义门是下面这条 bn=40 套件（它自带 `SORT_STUB` 拼装 + `Cast(int32←float)` 等重载）。

### bn=40 CSR 门禁（判题拓扑 `blockDim=40`，A=标量 golden / B=`RADIUS_HAVE_VEC` 本包路径）

`RESULT: PASS  (38 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + 每核 ok 计数一致)`

任务书钉死的两个形状（**都是 `ok=40/40`**）：

| 用例 | 形状 | 读数 |
|---|---|---|
| `c4real-d2-f32-n20k` | n=20480 m=25600 d=2 k=64 **fp32** r=0.10 | `A==B: True`、`ok=40/40`、`nqsum=25600/25600`、`unw=0/0`、`viol=0`、`sort32=448`、`mrgsort=2226`、`spok=400` |
| `c5real2-d3-f16-m5k` | n=61440 m=5120 d=3 k=64 **fp16** r=0.10 | `A==B: True`、`ok=40/40`、`nqsum=5120/5120`、`unw=0/0`、`viol=0`、`sort32=2016`、`mrgsort=16582`、`spok=958` |

* `ok=40/40` = 40 个核全部真进 CSR 臂（不是"退回去自比自"）；
* `spok>0` + `sort32/mrgsort>0` ⇒ 阶段 5 的排池路**真跑了** ⇒ 阶段 1/2/3/4 的产物确实被下游消费；
* `viol=0` = 格违规计数 0（命中点没有被分区漏掉）、`unw=0/0` = 输出无未写槽。

**这两条是本包的机制证据**：抽样 bbox 若把 `span` 抽坏，`viol` 或 A/B 的字节差会立刻非零；
格号若错一位，`c4like-sparse-d2-ign`（`sort32=299`）这类用例会整池错位。

---

## 3. 循环账（**全部 `[UNVERIFIED]`：本机无 NPU，只有模型+单价，没有真机读数**）

单价来源：AGENTS §0.7 第 5 条（UB 标量访问 **7.4** cycle、GM 标量读 73、掩码字扫描 15.5）。
时钟标定：c4 `446 µs` 与"每查询 ≈1 240 cycle × 640 查询/核"自洽 ⇒ **1 cycle ≈ 0.56 ns，1 µs ≈ 1 785 cycle**。

| 改动 | 每核省 | c4（DD=2, 446 µs） | c5（DD=3, 202 µs） |
|---|---|---|---|
| 阶段 1 抽样 bbox | 8.5 k / 41 k cycle | −4.8 µs（−1.1 %） | **−23 µs（−11 %）** |
| 阶段 2 向量格号（点侧） | −7.4 cycle/pt（向量化解交错省 41，缓存写回付 7.4） | −2.1 µs | −6.4 µs |
| 阶段 4 读缓存（点侧） | −19 cycle/pt | −5.4 µs | −16.4 µs |
| 阶段 4 读缓存（查询侧） | −19 cycle/查询 | −6.8 µs | −1.4 µs |
| **合计（模型）** | | **≈427 µs（−4.3 %）** | **≈155 µs（−23 %）** |

* **反证条件**（真机不兑现就先查这三条）：① c5 的省时若 < 10 µs ⇒ 说明 `Gather`/`Cast` 在真机不是 1 cycle/lane 级、
  或 `Cast(int32←float, CAST_FLOOR)` 走了慢路（本仓只实证过 `CAST_ROUND` 编译能过）；
  ② c4 若几乎不动（≤2 %）⇒ 与模型一致（阶段 1/2/4 在 c4 只占 ~5 %），**不是负结果**；
  ③ 任一格 `Skipped`/WA ⇒ 先查 `RangeError`（`u.spA`/`u.row32`/`u.hits` 的三段视图越界）。
* **语言诚实**：真机判题**没跑过**（本机无 NPU/CANN），上表是模型账；只有"语义逐字节相同"是本机实证。

---

## 4. 目标达成情况（诚实结论）

* **c4 446 → <250 µs：本包做不到，且不是"差一点"**。c4 每核 512 点、640 查询，
  `446 µs ≈ 640 查询 × 1 240 cycle` ⇒ 阶段 1–4 合计只占 **≈5 %**（≈22 µs），
  **97 % 是阶段 5/6 的每查询标量链**。要 <250 µs 必须把"每查询 ≈1 240 cycle"砍到 <700，
  那是任务书第 4 条（阶段 5 的屏障/`GetValue` 复用）加上 `q-vs` 那条线，**本包没有碰**。
* **c5 202 → <130 µs：模型给 ≈155 µs（−23 %），仍差约 16 %**；缺的那一块同样是阶段 5 的每查询链。
  若真机 `Gather`/`Cast` 比模型更快（现在按 1 cycle/lane 估），有机会贴近 130。

---

## 5. 试过但**已整块回滚**的一条（负结果，留证）

阶段 3 的"两条 C 步标量前缀和 → 4 条向量前缀和"（`Cast(CAST_ROUND)` + Hillis-Steele 9 步、
`s=1/2/4` 用 `Gather` 做右移、`s>=8` 用 `Adds`+`Add`；乒乓缓冲 `u.hits`，索引表 `u.row32`/`u.spA`）。
两版都过编译，但 **bn=40 门禁 35/38 失败**（第一次是 `Gather` 偏移用错域，改成 `4i-4s` 后仍 35/38）
⇒ 已回滚到当前 md5。**根因未查清**（嫌疑：`Gather` 在 shim 里的 `srcOffset` 语义、
或 `LocalTensor::operator[]` 叠加视图形参在双层视图下的地址、或 `Cast(CAST_FLOOR/ROUND)` 走 shim 的差异）。
函数 `RadiusCsrPrefixExcl` **保留在文件里但没有调用**（inline 死码，不进产物），下一炮可直接接线调试。
预计收益（若接通）：c4 −8 %、c5 −17 %；**接线前必须先过 bn=40 那 38 条**。

---

## 6. 为什么不是已封方向

* 不碰 `blockDim` / kernel 类型 / 屏障数量 / 写端形态（AGENTS §0.5 已闭的那一族）；
* 不引入任何未在真机出现过的原语：`Gather`（L4161）、`Cast(int32←float, CAST_ROUND)`（L2032/L2218/L3022）、
  `Adds/Add<int32>`（v719 / L4163）、`Muls/Maxs/Mins(float)`（全仓多处）、`Duplicate(float)`；
  **没有**用 `Muls<int32>`、`int↔float Cast`、`CreateVecIndex`、`ArithProgression`、`ReduceMax/Min`、
  `Mins<int32>`、`Cast(float←int32)`、`Duplicate<int64_t>`；
* 唯一一处"新枚举值"是 `RoundMode::CAST_FLOOR`（shim 的枚举里就有，来自同版本头文件），
  但**本仓只实证过 `CAST_ROUND` 在真机编译通过** ⇒ 这是一条 `[UNVERIFIED]` 的编译面风险，
  万一 910B4 不认该值，是"编译不过"而不是"算错"（fail-closed）。**发炮前若要消掉这条风险**：
  把两处 `CAST_FLOOR` 换成 `CAST_ROUND` 也能得到同一结果（先 `Maxs(0)`，值恒 ≥0，
  ROUND 与 FLOOR 只在 .5 的边界不同，而 `(x-mn)*iv` 恰为 .5 时两种取整差 1 格 —— 那会破坏
  `RadiusCsrCid` 的 `(int32_t)` 截断语义）⇒ **不要换**，要么保留 FLOOR，要么整块不用。

---

## 7. 唯一没做的自查（说清楚边界）

`build/_suite_vec.py` 的 B 列（`RADIUS_HAVE_VEC`）在本仓 shim 下**父包就编不过**（缺 `MrgSort`），
所以"29 用例语义"这一门对 CSR 包**只验了 A 列**；CSR 语义证据 = §2 的 bn=40 38 用例
（A/B 逐字节 + 每核 ok 计数 + 全覆盖 + `viol=0` + `unw=0/0`）。
设备侧（编译通过与否、真机快多少）**本机做不了**，不做任何 `[VERIFIED]` 声明。
