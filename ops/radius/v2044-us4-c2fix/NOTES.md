# `v2044-us4-c2fix` —— µs4 档 c2 环序臂「对齐修复 ＋ 瘦身」独立验证包

> **血统**：`ops/radius/v2032b-csr-sortpool-fix`（A，8/8 Pass、均分 37.89）为底，
> 只把 `ops/radius/v2040-us4-slim`（B）里的**多批环序臂**按"两条 32 B 定理"修好后再并入。
> 生成器：`build/v2044_us4/make_v2044.py`（读 A/B 逐字锚点，14 条 A 锚点断言 + 12 条构后不变量断言）。
> 本包与 `v2043-combo-t3` **互相独立**（不引用其任何改动，也不被其引用）。

## 0. 四个文件（硬约束：< 390 KB、LF-only）

| 文件 | 字节 | md5 | 相对 A |
|---|---|---|---|
| `op_kernel/radius.cpp` | 357 620 | `e0bf0f58ca757f8ae8df5bdebed0c158` | + 环序臂 ＋ 2 处对齐修复 ＋ 1 处瘦身 |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | 逐字节同 A |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | 逐字节同 A |
| `op_host/radius.cpp` | 18 571 | `7183ffb1…`（见 `build/v2044_us4/make_v2044.py` 输出） | 逐字节同 A |
| **合计** | **381 183** | | 上限 399 360（自设 385 000） |

`CRLF = 0`（生成器显式 `newline='\n'`）。判题机上跑的是 `SMALL_US == true` 的实例
（host `SMALL_US = wide_axis ? 0 : 1` ⇒ µs 四格），本包只改这个实例的内容，**ms 实例逐字节不变**。

## 1. 唯一变量：c2 走 `RadiusSmallDirect` 的零 V→S 快路

c2 画像（`v1951-shape-ruler` 解码，spin=4 读数）：`bx > 1`、fp32、`D = 2`、`n = 448`、`k ≤ 32`、`k % 8 != 0`，
`m(c2) > 20`（`v1702-bd20all`）。基线在 c2 上走 `RadiusRunSegVecF32` → 逐批回 `RadiusGridScan<DD,false>`，
每查询一次 V→S；本包把 c2 段成批喂给 `RadiusSmallDirect`（零 V→S、`GatherMask` 压实、魔数链造 `o0`），
点数据按**环序**装进 UB：后缀 `[rb, n)` 接前缀 `[0, rb)`，`rb = px[min(b, bx-1)]`（与标量链/`RadiusRunSegVecF32` 同式）。

## 2. `v2042-combo-t2` 的 c2 Runtime Error 的两个根因（本包全修）

`v2040-us4-slim` 的环序臂未被真机验证就并进 T2，判题机 **c2 `ACL error 507015`**。逐条查证：

### Bug #1 —— 无 Pad 的 `DataCopy` 读后缀：GM 基址非 32 B 倍数

```cpp
DataCopy(raw, gx[(uint32_t)(rbR * (int64_t)DD)], sa8);   // v2040 原样
```
`gx + rbR*DD` 的字节偏移是 `rbR*DD*4`。`D = 2` 时它是 `8*rbR` B ⇒ **只要 `rbR % 4 != 0` 就不是 32 B 倍数** ⇒ `507015`。

⚠️ 任务简报建议的修法 `DataCopyPad(blockLen = nSufR*DD*4)` **本身非法**：`DataCopyPad` 的 `blockLen` 必须 32 B 对齐
（`FACTS.md` §12.26 律 1），`nSufR % 4 != 0` 时它照样炸，只是把 `507015` 换成另一种实现定义错误。
**本包采用的修法 = 运行期闸（fail-closed）**：

```cpp
if (rbR > 0 && ((rbR * (int64_t)DD) & (int64_t)7) != 0) { return false; }
```
⇒ 不可证合法的形状**一个字节都不写**、回落父包 `RadiusRunSegVecF32` ⇒ 最坏情况 `t_c2 == 基线`。
（可证合法的条件是 `rbR % 4 == 0`，与 `x` 坐标的分布无关，判题 c2 的 `rb` 完全可能落在合法侧。）

### Bug #2 —— `Adds` 的 UB 偏移非 32 B 倍数（`507035` 那类）

`v2040` 把后缀补齐到 **8 个 float**（`(sa + 7) & ~7`），于是
`gapR < 8` ⇒ `pL = nSufR + gapR/DD` **只保证 `pL % 4 == 0`**，而 `Adds(ixf[pLu], ixf[pLu], …)` 的 UB 偏移是 `pL*4` B
⇒ `pL % 8 != 0` 时非 32 B ⇒ 向量核异常。

**修法**：补齐粒度改成 **8 个点 = `8*DD` 个 float**（D=2 时 16 个 float）：

```cpp
const uint32_t padp = 8u * (uint32_t)DD;
const uint32_t sa8  = (sa + padp - 1u) & ~(padp - 1u);
gapR = sa8 - nSufR*DD;                 // < 8*DD，且是 DD 的倍数
pL   = nSufR + gapR / DD;              // ⇒ pL % 8 == 0 ⟺ pL*4 B 是 32 B 倍数
```
连带三件事一次修好：① `sa8*4` 是 32 B 倍数（后缀 `DataCopy` 长度合法）；② 前缀段落点 `sa8*4` 合法；
③ `pL = sa8/DD` 是 8 的倍数 ⇒ 恒等表第二处 `Adds` 偏移合法。代价：`nvu ≤ n + 7 ≤ 2039`（`NB = 2048`，仍有余量），
被杀掉的垃圾点用 `GRID_FAR` 投毒（`d2 = FAR` ⇒ `CompareScalar(LE)` 必假 ⇒ 不改判决）。

### 附带收紧：③「逐查询裁剪写」的 `kk % 4 == 0` 闸（`rowW`）

多批臂的窗口起点 `qs0` 由 y 批边界决定，**不再保证** `qs0*kk*8 % 64 == 0`，所以父包"64 B 接缝"那道
decline 不能再用（否则 c2 永不进臂），改成三支：

```cpp
const bool seamBad = ((p0 & 63) != 0) || ((p1 & 63) != 0);
const bool rowW    = (kk8 != kk) && ((kk & 3u) == 0u) && seamBad;   // ③ 逐查询裁剪写
if (seamBad && !rowW) { return false; }                            // 不可证合法 ⇒ decline
```
③ 的每条写基址是 `p0 + r*kk`（字节 `r*kk*8`）、长度 `kk*8` ⇒ **两者都是 32 B 倍数 ⟺ `kk % 4 == 0`**，
这就是 `rowW` 里那道 `(kk & 3u) == 0u` 的来源（`v2040` 没有它 ⇒ 这是本包对其唯一的**收紧**）。

## 3. 唯一瘦身：fp16 的 y 解码改成一条向量 `Cast`

`RadiusHalf2Float` 是逐点标量调用（每个 y 元素一次 `GetValue` + 手工 IEEE 解码）。本包在多批/单批**共同的**
y 落盘点插一条 `Cast(LocalTensor<float> rawYf, LocalTensor<half> rawYh, CAST_NONE, ynd)`，之后
`yy0[t] = rawYf.GetValue(yb)` 取代原来的逐点解码。

- **为什么 bit-exact**：`RadiusHalf2Float` 是完整的 IEEE-754 binary16 解码器（含次正规数归一化、inf/nan 尾数处理），
  与硬件 `Cast(CAST_NONE)` 的半→单转换逐位同结果；NaN 载荷即便有差异，也只可能影响
  `CompareScalar(d2, r2, LE)` 的"是否 NaN"判定，而两条路都给出 `LE == false` ⇒ 判决不变。
- **不带的瘦身**：`v2040` 的 S1/S2/S2'/S3/S5（`PIPE_ALL` → `SetFlag/WaitFlag` 等）**全部不带**。
  理由：`v2040` 自己的 A/B 读数在 c1 上是 `7.120` vs 基线 `7.030` µs ⇒ 净负；且 S2 的 V→MTE3 依赖对
  本包的环序臂不成立（环序臂的 `PIPE_ALL` 是跨段数据依赖的唯一屏障）。**本包不赌**。
  全包净减约 1.2 KB（部分被 ③ 支的新代码抵掉）。

## 4. 对齐审计（`build/v2044_us4/test_c2_align.py`，**10 295 条严格断言**）

本机所有 shim **都不实现 32 B 规则**（`v2042` 就是这样五门全绿上真机炸掉的），
所以这道门不跑内核，而是把 kernel 的派生量用 Python 重算、对**每一个落到 GM/UB 的偏移**逐条断言。

* **Part 0 · 源码锚点 25 条**：每条公式都在 `op_kernel/radius.cpp` 里逐字存在（防"审计模型与代码漂移"）。
* **Part 1 · 读段 `n × rbR`**（`engagement 275 / decline 628`，`n ∈ [64, 2048]` 共 23 档 × `rbR` 全扫）：
  - 合法余数集**按定理**断言，不是按观测放宽：`rbR % 8 ∈ {0, 4}`（`rbR % 4 != 0` 一律 decline，
    且 `{1,2,3,5,6,7}` 六类**都被真实拒过**），`nSufR*DD % 8 ∈ {0,2,4,6}`；
  - 后缀 `DataCopy`：GM 基址 `rbR*DD*4`、长度 `sa8*4` 双 32 B；前缀 `DataCopy`：UB 落点 `sa8*4`、长度 `pb8*4` 双 32 B；
  - `sa8 ≥ sa`（前缀不覆盖后缀数据）、`gapR < 8*DD`、`gapR % DD == 0`、`pL*DD == sa8`、`pL % 8 == 0`；
  - 两处 `Adds` ＋ 倍长建表的写界：`sf8 ≤ NB`、`pL + ceil8(nvu-pL) ≤ NB`、`sp + ceil8(cnt) ≤ NB`；
  - 容量：`nvu ≤ n+7 ≤ 2039`、`al ≤ 2048`、`nvu8 - nvu ≤ 7`（`GatherMask` 垃圾不越 7 lane）、
    `al*4` 与 `as*4` 均 32 B（⇒ 每批向量 op 的 `t*asw` 基址与 `al` 长度恒合法，与环序无关）。
* **Part 2 · 写段 `kk × seamBad`**（`kk ∈ {1..64}` 共 23 档）：
  ① `kk8 == kk` ⇒ `DataCopyPad` 长度 `tot8*8`、`Cast` 长度 `tot8*4`、`tot8 ≤ 1024`；
  ② 压实 ⇒ `gdma*8` 长度、`gdma % 4 == 0`、标量尾 ≤ 3、`gdma8 ≤ 1024`；
  ③ `rowW` ⇒ 每个 `r` 的 GM 基址 `r*kk*8` 与长度 `kk*8` 双 32 B、UB 源 `r*kk8*4`、不越写；
  **`kk%4!=0 ∧ seamBad` ⇒ 必 decline，不可能出现非法写**（13 类反例全扫过）。
* **Part 3 · 多批分块**（`b × s × kk`，22 个组合）：`cap = min(1024/kk, 16)`、`t ≤ 16`、`tot8 ≤ 1024`、
  `ynd = nq*DD ≤ YN = 384`、环序 GM 基址双 32 B。
  （y 批 DMA 是 `DataCopyPad` **读**向 —— 父包每个 µs 格都在用且 8/8 Pass ⇒ 该方向不对齐是合法域；
  真正受限的只有无 Pad 的 `DataCopy` 与 `DataCopyPad` 的**写**向。）

## 5. 机制触发证明（**这道门是本包最容易被骗的地方**）

`RadiusSmallDirectSeg` 是 fail-closed 的 ⇒"输出与基线逐字节相同"在**臂进了**和**臂没进**两种情况下都成立。
所以纯 A/B 全绿对机制零信息。两枚毒化探针（只在 `build/v2044_us4/` 下，不进 `ops/`、不参与提交）：

| 探针 | 毒化点 | 命中含义 |
|---|---|---|
| `_probe_entry` | 形状闸之后、内层调用之前 | **臂被考虑**（形状资格） |
| `_probe` | 三支落盘之前（所有对齐闸都已过） | **真的会写 GM** |

实测（`build/v2044_us4/suite_c2ring.py`，111 次对拍）：

* 冻结 69 例套件对环序臂**几乎零覆盖**：只有 `us4-c2prof-ign-same-b2-n512-k25`（3 个 bn）与
  `us4-capedge-d2-n448-m40-k17.bn20/40` 真落盘，**全部走 ② 压实支**；`③ rowW` 支**一次没跑**。
  因为原 c2 用例都是 `k ∈ {17,25}`（`k % 4 != 0`）且 `py` 让 `q0*kk*8 % 64 != 0` ⇒ 被 `seamBad` 闸挡住。
* 追加 14 条"真能进臂"的用例后（`k ∈ {4,8,12,16,32}`，含 `rowW` / 压实 / 快路 / 三类反例）：
  **111/111 逐字节 PASS**（REF == B == T）。
* 探针：**形状资格 55 条 / 真落盘 23 条**，①②③ 三支**各自都有落盘命中**且输出与 REF 逐字节相同：
  ① `seg:fullk-b2-n1025-k8`；② `c2ring-k12-compact*`、`c2ring-k17-compact.bn40`、`us4-c2prof-ign-same*`；
  ③ `c2ring-k12-rowW*`、`c2ring-k4-rowW*`。
* 三类反例**从不落盘**（闸有效）：`rbR = 225 / 226`（Bug #1 闸）、`n = 2048`（容量闸）；
  `kk % 4 != 0 ∧ seamBad`（`c2ring-k17-seamdecl`）只在 `bn = 40` 上有个别核合法落盘（其 `q0*kk*8 % 64 == 0`）。

## 6. 门禁结果（本机，全部可重放）

| 门禁 | 结果 |
|---|---|
| `build/hostwin/host_syntax_check.py v2044-us4-c2fix` | **PASS**（`g++ -fsyntax-only -Wall -Wextra`；只有 A 态未用变量告警；B 态因本族无 `RADIUS_PROBE_SPIN_US` 开关而跳过，与父包同） |
| `build/v2035_us4_body/suite_us4_sort.py v2044-us4-c2fix` | **PASS 69/69**（`0 处不一致`） |
| `build/v2035_us4_body/suite_seg_sort.py v2044-us4-c2fix` | **PASS 13/13**（seg 逐字节 A==B） |
| `build/v2044_us4/suite_c2ring.py v2044-us4-c2fix` | **PASS 111/111**（冻结套件 ＋ 14 条触发用例） |
| `build/v2044_us4/test_c2_align.py --probe` | **PASS**（10 295 条严格 32 B/容量断言 ＋ 两枚探针的触发集断言） |
| `build/_prefire_check.py … --parent=ops/radius/v2032b-csr-sortpool-fix` | 见 §8 |

## 7. 预期增益（**全部 `[UNVERIFIED]`**，本机无 NPU/CANN）

* c2：`[UNVERIFIED]`。进入臂时把"每查询一次 V→S ＋ `GatherMask` 压实"换成另一条机身；
  基线 c2 `6.660 µs`，结构地板 `t0(20) + prep = 6.471 µs` ⇒ 余量 ≤ 0.2 µs ⇒ **预登记判据：c2 不劣化即算达标**
  （因为整臂 fail-closed，最坏就是等于基线）。
* c1/c7/c8：`[UNVERIFIED]`。环序臂对它们**不可达**（`a.seg`/`n` 闸），唯一可能有影响的是 fp16 y 的向量 `Cast`
  （c7/c8 是 fp16）⇒ 预期 ≤ 0.05 µs 量级，**在 c1/c7 ±0.05、c8 ±0.05 的重复性里读不出来**。
* 体积：`µs` 实例 `.text` 比 `ms` 实例小 40 208 B（x86 `-O2`，只作量级参照）。

## 8. 反证条件（预登记）

1. c2 `Runtime Error`（任何 `507015` / `507035`）⇒ 本包的某条对齐律判错，**立即作废整个环序臂**。
2. c2 变慢 > 0.4 µs 且 c1 不变 ⇒ 环序臂真的进了但机身更贵 ⇒ 只留 `slim`、砍掉环序臂。
3. c2 与 c1 同时变慢 ⇒ 先怀疑窗口（c2 是同码可漂 ±18% 的窗口计），不要当成机制结论。

## 9. 不做 / 不碰

* 不改任何冻结包、不做任何 `git` 写操作、**不提交平台**（本包由 lead 决定 T4 是否发）。
* 不带 `v2040` 的 S1/S2/S2'/S3/S5 瘦身；不碰 `host`；不碰 `tiling_key`；不引入 `workspace`、不引入 `PRINTF`。
* 环序两段 `DataCopy` 最远读到 `x[n*DD-1]` 之后 ≤ 60 B（父包本来就 ≤ 28 B）：与父包同一手法、同样只落在
  被判题机验过 8/8 的行缓冲里 ⇒ 判为无害；若真机上出现 `507015`，这就是第一嫌疑点。
