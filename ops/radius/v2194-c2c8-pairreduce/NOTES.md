# v2194-c2c8-pairreduce —— `DD==2` 交错域距离：一次 `PairReduceSum` 替掉两条 `GatherMask` 解交错

> **sid = 未发**（本包只在本机做完静态/语义/触发门禁，**从未提交平台**）。
> 本文件里一切时间、收益、均分**均为 `[UNVERIFIED]`**：本机无 NPU、无 CANN、无判题额度，
> 仿真只能证语义，不能当性能证据（AGENTS 远端交接规则 1）。

---

## 0. 一句话

`DD==2` 时，`x/y` 两路点本来就**交错**躺在 GM 里（AoS）。父包的做法是：把交错流 `DataCopy` 进
`raw`，再用**两条 `GatherMask`** 把它解交错成偶 lane（x）/ 奇 lane（y）两个**分离域**向量，
然后在分离域里算 `(x-qx)² + (y-qy)²`。本包在 `ngram` 的四格（c2/c8）上**整段跳过解交错**，
直接在**交错域**里用 `Sub`+`Mul` 得到 `[dx²,dy²,dx²,dy²,…]`，再用**一次 `PairReduceSum`**
把相邻 lane 相加成 `dx²+dy²` —— 输出与父包**逐位相同**，省掉两条 `GatherMask` 与其配套的两条毒尾 `Duplicate`。

---

## 1. 血统与 md5

| 项 | 值 |
|---|---|
| 血统基线 | **`ops/radius/v2192-ms-tail3del`**（T69 · 8/8 Pass · 均分 **38.92**） |
| 基线 `op_kernel/radius.cpp` | 314 556 B / 5 760 行 / md5 `5322C8BA22D5AABC3F5EBC92D5E326D6` |
| 本包 `op_kernel/radius.cpp` | **325 405 B** / 5 903 行 / md5 **`C4C4BA1559E3CC4269B55552225082D2`** |
| 本包其余 3 文件 | 与基线**逐字节相同**（见 §7 门禁的逐字节断言） |
| 编号占用 | `v2193-c6-else-csr` 已存在 ⇒ `v2194` 未被占用 |

kernel 相对基线的**全部**差异：**15 个 hunk、+155 −12 行、+10 849 B**。
`PipeBarrier<PIPE_V>` 283 → 290（+7），`PipeBarrier<PIPE_ALL>` 131 → 132（+1），`noinline` 5 → **5**（守恒）。

---

## 2. 唯一变量（具体到行）

**变量 A（主，唯一真正的新算法族）**：`DD == 2` 且 `nvu <= 1024` 且 `kk ∈ {4,8}` 时，
`d2`（每查询的平方距离，`al` 个 lane）改由**交错域**算：

```
qp = pE*qx + pO*qy         （pE=[1,0,1,0,…]、pO=[0,1,0,1,…]，长度 2*al）
d  = raw - qp              （raw = 交错点流 [x0,y0,x1,y1,…]，长度 2*al）
d2 = PairReduceSum(d*d)     （每 repeat 吃 64 个 fp32、吐 32 个 fp32 ⇒ d2[i]=dx²+dy²）
```

落点（本包 `op_kernel/radius.cpp`，行号为**本包**行号）：

| # | 行 | 内容 |
|---|---|---|
| ① | 2288–2317 | `#if defined(FPGATE_LAND)` 里的 `PairReduceSum` **精确语义桩**（真机不可见） |
| ② | 2442–2448 | `LocalTensor<float> pE(oIXF, NB)` / `pO(oIXB, NB)` —— 落**死区**，0 新增 UB |
| ③ | 2455–2473 | `const bool pairMode = (DD == 2) && (nvu <= 1024u) && ((kk == 4) \|\| (kk == 8)) && ((!gate322) \|\| (a.bx == 1));` |
| ④ | 2518–2522 | `pE`/`pO` 的 8 个 `SetValue` 种子（`1,0,1,0…` / `0,1,0,1…`） |
| ⑤ | 2528–2535 | `pmsk` 的两条 `Duplicate` 进 `if (!pairMode)` |
| ⑥ | 2553–2567 | `pE`/`pO` 与 `ixf` 共用同一条**倍长循环**（`Adds(dst[sp],src,0.0f,cnt)`） |
| ⑦ | 2581–2627 | 解交错整段（2×`GatherMask` + 毒尾 + `pmsk`）进 `if (!pairMode)`；`pairMode` 只把 `raw[2*nvu, 2*al)` 毒成 `GRID_FAR` |
| ⑧ | 2712/2729–2758 | 逐查询算术：父包原样进 `if (!pairMode)`；`pairMode` 走 §2 的 6 步 |
| ⑨ | 2674–2676、2849–2864 | **变量 B（瘦身 A）**：`segA` 标量回填里缓存 `(scB, px[scB], px[scB+1])` |

**变量 B（瘦身 A，正交小刀）**：`segA` 的标量回填每个查询要读 2 次 GM（`a.px[scB]`、`a.px[scB+1]`，
按 `OPLAW` 每次 ≈73 cycle）。`scB` 单调不减 ⇒ 批内连续查询拿到**同一对**值 ⇒ 只在**批号变化**时重读。
`bs = (scB < a.bx) ? scB : (a.bx - 1)` 的钳位与父包**逐字同式**，且 `scB = bs` 再赋回，`while` 推进行为不变。
`py[scB+1]` 的那次读**保留**（它是 `while` 的判据，每查询必需）。

**为什么变量 B 不拆出去单独发**：它是变量 A 的**配套回血**（A 每查询多付 ≈8 lane-op，B 每查询省
≈73 cycle 的 GM 标量读），且 B 是**严格支配删除**（读得更少、语义不变、有触发计数为证：§7 的
`px` GM 读 3680 → 2760 = −25.0%）。拆开发等于先发一个纯亏的 A。**评审时请把 B 当"零风险的减读"看，不当第二把算法刀。**

**没做的（按派单要求主动放弃）**：瘦身 B（`kk==8` 的掩码尾在 `kk==4` 下跳过）—— **不引风险，优先保证
`PairReduceSum` 主体 100% 干净**。

**没动的**：`B = 20`（`blockDim` 钳位）、`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h`、
任何 tiling 参数、任何闸门的**其它**分支。

---

## 3. 真机先例核查（逐字照抄）

**先例 1（唯一"真机 Pass 且整段形态同构"的）**：`2_roxy/cloud24_accel/v769-retaincells/op_kernel/radius.cpp`

```c
// L103   #define RADIUS_NATIVE_AND 1        ← 无条件定义 ⇒ 下面这段**真的编进去并跑了**
// L2187  #ifdef RADIUS_NATIVE_AND
// L2188  Sub(delta,xy,query,(uint64_t)64,(uint8_t)(al/32),{1,1,0,8,8,0}); PipeBarrier<PIPE_V>();
// L2189  Mul(delta,delta,delta,2*al); PipeBarrier<PIPE_V>();
// L2192  PairReduceSum(sums,delta,al/32,64,1,1,8);
// L2196  PipeBarrier<PIPE_V>(); CompareScalar(mask,sums,a.r2,CMPMODE::LE,al);
```

⇒ 三件事被真机钉死：**(a)** 交错域**先平方、再 `PairReduceSum`** 就是"相邻两 lane 相加 = `dx²+dy²`"；
**(b)** `repeatTime = al/32`、`srcRepStride = 8`（每 repeat 吃 64 个 fp32 = 8 个 32 B 块）；
**(c)** **`dstRepStride = 1`**。该包 c1 真机 Pass（9.070 µs）。

**`dstRepStride = 1` 的来历（本包最要紧的一条核查）**：同一条 2_roxy 线上

| 包 | 调用 | 说明 |
|---|---|---|
| `v757-aos2` L2170 | `PairReduceSum(sums,delta,al/32,64,`**`4`**`,1,8)` | `dstRepStride = 4` |
| `v758-aos3` L2201/2202/2203/2208 | 同上，一律 **`4`** | 两段/三段链 |
| **`v759-pairstridefix`** L2201–2208 | 一律 **`1`** | 包名就是"pair **stride** fix" |
| `v761-quadpairs` L2218/2219/2224 | **`1`** | 之后所有包都是 1 |
| `v768-batchrowtiles` / `v769-retaincells` / `v770-queryposts` | **`1`** | 全部真机 Pass |

⇒ **`dstRepStride` 从 4 改成 1 是一次真机修复**（4 会把 32 个输出 fp32 按 512 B 步长撒开，与
"连续 `al` 个 `d2`"的消费方对不上）。**本包逐字取 `1`**，见 §2 ⑧ 与 §7 的自动断言
（脚本会断言调用尾参恰为 `, 64, 1, 1, 8);`，并断言先例 `v769` 里的原句逐字存在）。

**本包的调用**（`op_kernel/radius.cpp` L2755）：

```c
PairReduceSum<float>(d2[t * asw], c0, (int32_t)(al >> 5u), 64, 1, 1, 8);
```

与先例**同序同值**，只多了一个 `(int32_t)` 中转（`al` 是 `uint32_t`；AGENTS §4 第 7 条的同类事故
是"无符号 ↔ **浮点**"，这里是无符号 ↔ 有符号，安全，且显式化更好读）。

**先例 3（同族前代机身 —— 本包真正的"前科"，必须交代）**：`ops/radius/v1100-d2pair`、`v1771-d2-pairreduce`、
`v1772-split-pairreduce` 三个包做的**就是同一件事**（`DD==2` 在交错域算 `d2`、干掉 2 条 `Gather` 解交错），
与本包的**唯一形态差别**是"交错查询向量"怎么造：它们用**掩码 `Duplicate`**
（`Duplicate(qvec, yy0, maskEven, rep, 1, 8)`），本包用**常量模板 `pE`/`pO` + `Muls` + `Add`**（**零掩码**）。
- **`v1771` 的调用与本包逐字同形**：`AscendC::PairReduceSum<float>(d2, qvec, (int32_t)(al >> 5), 64, 1, 1, 8);`
  （`v1771` L1419、`v1772` L1405）⇒ 显式 `<float>` + `(int32_t)(al>>5)` 这个写法**有独立出处**。
- ⚠️ **但这一族从来没有被真正裁决过**：`v1100` 与 `v1771` 的 NOTES 状态行都明写 **`sid：未发`**；
  `v1772-split-pairreduce` **有 sid**（`6b093e0085ad43bbe0f7c5c8`，2026-11-27T16:23:27），但
  [`build/shape_catalog/AUTO_REPORT.md`](../../../build/shape_catalog/AUTO_REPORT.md) §E 把它列在
  **"只有 sid、无完整读数"** 那一档 ⇒ **这一族的真机结论是空的**。
  `ops/radius/v1801-c6lean/NOTES.md` L207 把「`v1771 PairReduceSum`（+30.5 %）」写成已闭线，
  可是 **v1771 未发** ⇒ 那个 `+30.5 %` **在台账里无出处，只能当传闻，不能当前例**。
  ⇒ **发 v2194 之前的第一件事：`query` 一次 `6b093e0085ad43bbe0f7c5c8`**（发炮前零成本，可能直接省一发）。
- 该族留下一条**已写死、仍有效**的前代判据（`v1100-d2pair` NOTES §4 第 ③ 条）：
  「c2/c8 任一格变慢 ≥0.10 µs ⇒ 倍长图案的**标量→向量屏障被串进了每查询关键路径** ⇒ 该实现退场；
  能不能救取决于**图案能否块级只建一次**」。**本包在结构上就避开了这一条**：`pE`/`pO` 是**每核一次**建好的
  常量模板，**每查询没有任何标量→向量屏障**，只有 `Muls`/`Add` 去读它 —— 与父包 `Adds(d2,c0,-yy0)` 同层级。
- 另一条同族的旧判据（`v1100` NOTES §4 第 ② 条）更狠：「**c2 ≥ 6.94 ⇒ 交错域族死，不许再试 `PairReduceSum` 的别的排版**」。
  ⚠️ 本包按字面**正是"别的排版"** ⇒ 请 lead 把 v2194 当这一族的**终审一发**，不是新开一条线（判据见 §8）。

**本包一个掩码 op 都不用**（全程只有 `Muls`/`Add`/`Sub`/`Mul`/`Adds`/`PairReduceSum` 与 `Duplicate(整块)`），
这正是派单里"严禁使用未验证的掩码式 `Duplicate`"与"严禁 `And<int32_t>`"的落实点 ——
**禁用项在新增代码行里 0 命中**（§7-A 自动断言；本文件注释里点名 `And<int32_t>` 是刻意的，脚本按"只判代码行"处理）。

**局部先例（本仓内已被真机证过的原语形态）**：`Adds(dst,src,0.0f,cnt)` 倍长在 `v719-tabdouble` 真机 8/8 Pass
（AGENTS §0.5 第 1 条）；`Muls`/`Add`/`Sub`/`Mul`/`Duplicate`/`CompareScalar` 全是本文件里父包自己在跑的 op。

---

## 4. 为什么这不是已封方向

1. **封掉的是"掩码式 pairreduce"**（`v1771`/`v1772`/`v1100` 那条：先 `Duplicate` 掩码、再 `And<int32_t>` 选半域）。
   本包是**零掩码**形态：模板 `pE`/`pO` 是**常量 0/1 向量**，`Muls` 直接把标量乘进固定 lane，
   不需要任何 `And`/`Select`/掩码 `Duplicate`。
2. **封掉的是"造表换形态"**（AGENTS §0.5 第 1 条：倍长/向量化/换域对**造表**收益 ≈0）。本包不动造表
   （`ixf`/`ix` 一个字节没改），动的是**距离计算的域**。
3. **`GatherMask` 解交错本身**：AGENTS §0.1 把"前处理 1.381 µs"列为**结构性地板**，但从未把
   "`DD==2` 用交错域免掉解交错"这条单独判死；`v759`/`v761` 那一线做的正是同一件事，且真机 Pass。
   ⚠️ 但**省下的是每核一次的前处理、付出的是每查询的算术**（见 §8 的诚实账），这条**符号未知**。

---

## 5. 唯一闸门偏差（**必须由 c8 的触发计数兑现**）

派单的闸门原文是 `DD==2 ∧ !gate322 ∧ nvu<=1024 ∧ kk∈{4,8}`。实测本仓的 `gate322` 定义是

```
gate322 = (bx>1 || by>1) && (FP16 || kk>=64 || DD>=3) && (n < 131072)
```

⇒ **fp16 且多大数（c8）时 `gate322` 恒为真** ⇒ 字面闸门**结构性地把 c8 排除在外**，只剩 c2 一格。
本包的写法把闸门补成 `(!gate322) || (a.bx == 1)`：
`a.bx == 1` 恰好是"x 只有一批"（c8），此时 `gate322` 的 `bx>1` 前提不成立，补这一项**只改变 `d2` 怎么算**，
不改变任何分支归属（`segA`/压实/写回全在更外层，一个字没动）。
⇒ **这是本包唯一一处与派单字面的偏差，用 c8 的 `PairReduceSum` 执行计数 > 0 来兑现**（§7-C：c8 的 10 档 n × 2 稀疏度全部
`prs = 40`，绝非"分支没跑"）。

---

## 6. 位等价证明（为什么 `d2` 与父包逐位相同）

父包（`if (!pairMode)` 分支，L2713–2720）：`Adds(d2,c0,-yy0,al)` → `Mul(d2,d2,d2,tl)` →
`Adds(tt,c1,-yy1,al)` → `Mul(tt,tt,tt,tl)` → `Add(d2,d2,tt,tl)`，即
`d2[i] = (x_i-qx)² + (y_i-qy)²`（两处 `Mul` 与一次 `Add` 各自 **一次** fp32 舍入）。

本包：`pE*qx + pO*qy` → `Sub(raw,·)` → `Mul(d,d)` → `PairReduceSum`，逐 lane：

| 步 | 偶 lane（x） | 奇 lane（y） | 与父包的关系 |
|---|---|---|---|
| `Muls(pE,qx)` | `1.0f*qx` = **恰好** `qx` | `0.0f*qx` = `±0.0` | IEEE：`1*x=x`、`0*x=±0`（`x=±∞/NaN` 时也不改变结论，见下） |
| `Muls(pO,qy)` | `±0.0` | **恰好** `qy` | 同上 |
| `Add` | `qx + (±0.0)` = `qx` | `qy + (±0.0)` = `qy` | `x + (-0.0) = x`（`x=+0.0` 时得 `+0.0`；只可能把 `-0.0` 变 `+0.0`） |
| `Sub(raw,qp)` | `x` − `qx` | `y` − `qy` | 与父包 `Adds(…,-y)` **同式**（`Sub(a,b) ≡ Adds(a,-b)`，父包用的正是 `Adds`） |
| `Mul(d,d)` | `dx²` | `dy²` | 与父包两次 `Mul` 同式 |
| `PairReduceSum` | — | — | 每 repeat 做**一次** `s[2i]+s[2i+1]` = `dx²+dy²`，与父包那次 `Add` 同式（同一次加法、同样舍入） |

⇒ 唯一的理论差异是**负零**：`qx=-0.0` 时 `0.0f*qx = -0.0`、`qx + (-0.0)` 可能把 `-0.0` 收成 `+0.0`。
而 `d2` 是**平方**的产物 ⇒ `(±0.0)² = +0.0`，`d2` 逐位相同。`CompareScalar(d2 <= r²)` 只看 `d2` ⇒ 判定相同。
（`nan`/`inf`：`0*inf=nan` 会让模板 lane 变 `nan`，但那样父包同样得 `nan`；本仓 `qx/qy` 来自有限点集，
且 §7 的 62 档逐字节对拍里含 `r=0`、`no-hit`、`tail-hit` 等退化解，全部逐字节相同。）

**下游**：`CompareScalar` → 压实 → `segA` 槽序 → 写回，**逐字未改** ⇒ `d2` 逐位相同即输出逐字节相同。

**毒尾等价**（这是最容易写错的一处）：父包把**分离域**的 `c0/c1` 在 `[nvu, al)` 毒成 `GRID_FAR`
⇒ `d2` 的那段 lane 是 `(1e30-q)²` = `inf`；本包把**交错域**的 `raw[2*nvu, 2*al)` 毒成同一常量
⇒ 同一段 lane 同样是 `inf`，且 `PairReduceSum` 的 `(inf²) + (inf²)` = `inf`。`CompareScalar(inf <= r2)` 两边都假
⇒ 掩码位相同。毒化**必须**从 `2*nvu` 而不是 `nf8`（8 的整数倍）起算：`2*nvu = 2n <= nf8` 恒成立 ⇒
`[nf8, 2*al)` 的陈旧 lane 永远落在毒区内。
毒区写法（L2610–2627）：`[2*nvu, 2*al)` 先按 8 lane 标量补齐零头（`<= 7` 次 `SetValue` + 一道 `PIPE_ALL`），
余下用**一条整块 `Duplicate`**（无掩码）。

---

## 7. 本机门禁结果

**工具**：`build/v2194_verify.py`（本包新增，**不改任何既有脚本**；`--static` / `--ab` / `--quick`）

```
python -X utf8 -B build/v2194_verify.py           # static + ab，全绿
```

### A. 静态账 —— **PASS**

```
op_kernel/radius.cpp            325405 B  CRLF=0  noinline=5  md5 C4C4BA1559E3CC4269B55552225082D2
op_kernel/radius_tiling.h         1562 B  CRLF=0  noinline=0  md5 1036A15004028CF2B3069319C56A7618
op_kernel/tiling_key_radius.h     3430 B  CRLF=0  noinline=0  md5 AFADA4AE46BF3485043760DD0BD40BDE
op_host/radius.cpp               22801 B  CRLF=0  noinline=0  md5 3A9117F4CBEC71B55C9DC38203ABCD38
---- 4 文件合计 353198 B（上限 390000，余量 36802 B）----
```

- 其余 3 文件与 `v2192` **逐字节相同**（唯一变量没被污染）。
- `workspace` 严格 0（`currentWorkspace[0] = 0;` 仍在，host 未改）。
- kernel diff 15 个 hunk，**全部**落在预期区域（桩 / 模板 / `pmsk` / 倍长 / 解交错 / 算术 / 瘦身 A）。
- **新增代码行**禁用项扫描 10 类全 0 命中：`And<uint8_t>` / `And<int32_t>` / `Or<uint16_t>` /
  `Muls<int32_t>` / `Duplicate<int64_t>` / `Select(` / `RoundMode::CAST_FLOOR` /
  `(float)(<无符号>)` / `PRINTF(` / `getenv(`。
- 18 条结构锚点全部命中且次数正确；`PairReduceSum` 桩在 `#if defined(FPGATE_LAND)` 内（真机不可见）。
- 真机先例逐字命中：`PairReduceSum(sums,delta,al/32,64,1,1,8);`；本包调用尾参断言恰为 `, 64, 1, 1, 8);`。

**UB 账（0 新增）**：`o*` 常量 23 个与父包**逐个相同**；`oIXF = 148096`、`oIXB = 156288`、`uEnd = 166016 B`
（162.1 KiB，红线 188 KiB = 192 512 B，**余量 26 496 B**）。`pE`/`pO` 各 `NB = 2048` 个 fp32 = 8192 B，
恰好落进 `oIXF`/`oIXB` 这两段**自 `v2025` 起就是死区**的槽（常量段里除 `pE`/`pO` 没有任何 tensor）。
容量：闸门 `nvu <= 1024` ⇒ `al = (nvu+63)&~63 <= 1024` ⇒ `2*al <= 2048 = NB` **正好装满**。
对齐：`d2[t*asw]` 的 `asw = as = al` 是 256 的倍数 ⇒ 起址 1024 B 对齐；`c0`(`oC0=512`) / `raw`(`oRAW`)
也都是 32 B 对齐 ⇒ `PairReduceSum` 的 dst/src 32 B 对齐红线满足。
`repeatTime = al/32 <= 32 < 255`（`uint8_t` 域）；`al % 64 == 0` ⇒ `repeatTime` 为偶数、输出恰好 `al` 个 float。

### B. 逐字节对拍 —— **PASS（64 档 × 2 拓扑，全一致）**

方法：两包**同一 TU 模板**（`build/research/2dtile/ab2dt.py` 的 prelude/helper/half_ref/DRV +
`build/v2148_anatomy.py` 的 `MYGLOB`/`SORT_ONLY`/`HOOK` + `build/v2098_us4/shim2098.h`），
只把 kernel 的 core 段换掉；两包都**强制**先走 µs 四格的真机入口
`RadiusSmallDirect<DD,FP16>(a,a.q0,a.q1,0,E,0,E,true)`，自己拒了才回退 `RadiusRunRange`。
`RADIUS_HAVE_VEC 1`、`RADIUS_PROBE 1` 两边一致；输出文件逐字节比较。

用例覆盖：**c2**（`M=40,K=4,D=2,fp32,bx=2,by=2`）`n ∈ {64,128,256,384,512,1000}` × {稀疏 `r=6,half=400`、稠密 `r=2,half=4`}；
外加 `kk=8`（512 / 1000）、`r=0`、`no-hit`、`tail-hit`、**空 x 批**（`px=[0,21,21,64]`、`[0,100,100,256]`）、
**空 y 批**（`py=[0,20,20,40]`）；**c8**（`M=40,K=4,D=2,fp16,bx=1,by=2`）`n ∈ {64,128,256,512,1000}` × {稀疏,稠密} +
`kk=8`、`r=0`、空 y 批；**反例/控制组**：`kk=16`、`kk=32`、`n=1025`、`n=2048`（闸门必须关掉）、
`c1`（`D=3,M=75,K=32` fp32）×2 档、`c7`（同形 fp16）。
每档在 **`bn=20`（µs 四格判题拓扑）** 与 **`bn=40`（ms 三格拓扑）** 各跑一遍。

### C. 触发计数（否则"逐字节相同"是"分支没跑"的假证据，AGENTS §8 第 5 条）—— **PASS**

插桩只加计数器、不改任何输出字节（脚本对两包各插一套，锚点逐字取自各自 kernel）：

| 用例族 | `RadiusSmallDirect` 进入 | **`PairReduceSum` 执行** | 解交错块 | `pmsk` | 毒尾零头分支 | `px` GM 读（父/本） |
|---|---|---|---|---|---|---|
| **c2**：24 档里 **19 档**进 `pairMode` | 20~40 | **40**（每档） | **0** | **0** | 有 | 80 / **40**（bn=20）、80/80（bn=40） |
| **c8**：13 档里 **12 档**进 `pairMode` | 20~40 | **40**（每档） | **0** | **0** | 有 | 0 / 0（fp16 走另一支，无 `px`） |
| `kk=16/32`、`n=1025/2048` | 20~40 | **0** | 20~40 | 20~40 | — | 80/80 |
| `c1`/`c7`（`D=3`） | 20~40 | **0** | **0** | **0** | — | 0/0 |
| `r=0`（c2/c8） | **0**（入口即拒） | 0 | 0 | 0 | — | 0/0 |

汇总：**`PairReduceSum` 真执行 2 480 次，62 个用例档 > 0；`px` GM 标量读 3 680 → 2 760（−25.0%）**。
反例族（`kk∉{4,8}`、`n>1024`、`D=3`）的 `PairReduceSum` 全 **0** ⇒ 闸门没有漏进别的格；
其中 `kk=16/32`、`n=1025/2048` 的解交错/`pmsk` 计数与父包**完全相等**（20~40 / 20~40）⇒ 父包算法原样在跑。

### D. 关于 `build/_suite_vec.py`（29 用例标准门禁）

**这个包族用不了**，且**不是本包的问题**：`_suite_vec.py` 用的 `build/research/2dtile/shim2dt.h`
缺 `HardEvent::MTE2_S`、`MrgSort`、`Sort32`、`PairReduceSum` 四样，
**父包 `v2192-ms-tail3del` 在它上面报同样的编译错误**（`MrgSortSrcList`/`MrgSort`/`Sort32` not declared、
`MTE2_S` not a member of `HardEvent`）⇒ 该门禁对 `v2188` 之后这条线**零覆盖**。
本包因此用 §7-B 的 TU 组合把**同一批语义用例**跑通（并且比 29 用例更强：双拓扑 + 触发计数 + 逐字节）。

---

## 8. 预期增益 `[UNVERIFIED]` + 预登记判据

**预测：c2 / c8 两格有可能变快，`|Δ|` 小；c1/c7 只有体积税；其余四格不动。**

诚实的成本账（**这是本包能不能赢的唯一问题**，必须写在明面上）：

| 量（每查询） | 父包（分离域） | 本包（交错域） |
|---|---|---|
| 向量 op | 5 条 × `al` lane（2 `Adds` + 2 `Mul` + 1 `Add`） | 5 条 × **`2*al`** lane（2 `Muls` + `Add` + `Sub` + `Mul`）+ `PairReduceSum`（读 `2*al`、写 `al`） |
| lane-op 合计 | ≈ `5·al` | ≈ **`13·al`** ⇒ **2.6×** |

省下的（**每核一次，不随查询数增长**）：2 条 `GatherMask`（各 `nvu` lane）+ 2 条毒尾 `Duplicate`（各 `al-nvu`）
+ 2 条 `pmsk` `Duplicate`（各 128）；付出的（**每查询**）：`8·al` lane-op + 7 道 `PIPE_V`。

⇒ **摊销形状很关键**：判题 µs 四格是 `blockDim = 20` 而 `m = 40` ⇒ 每核 `nq = 2`；
每核省 ≈ 1 次前处理、付 ≈ 2 次查询的膨胀 ⇒ **本形态在 c2 的符号由"一条 `GatherMask` 值多少 cycle"决定**：

- 若按本仓**有效价 0.156 cycle/lane** 算：付 ≈ `2·8·1024·0.156 ≈ 2 556` cycle/核，省 ≈ `1 000` cycle/核 ⇒ **净亏 ≈ 1 550 cycle**；
- 若按**紧凑循环实测价 0.035 cycle/lane**：付 ≈ `573` cycle/核 ⇒ **净赚 ≈ 400 cycle**。

分母：c2 判题读数 ≈ 7 µs 量级。**⇒ 我不给方向，只给预登记判据。**

**预登记判据（发炮前就写死，事后不许改）**

0. **前置动作（零成本）**：先 `query` `6b093e0085ad43bbe0f7c5c8`（`v1772-split-pairreduce`，同族、已发未记账）。
   若它当年 c2/c8 是**变慢**，本包应当**直接不发**，把那一发省下来 —— 本包的形态只换了"交错向量怎么造"，
   换不掉 §8 表里的 2.6× 算术膨胀。若它是**变快**，则说明 `GatherMask` 的真实单价远高于我的估计，本包值得发。
1. **主判据**：c2 与 c8 的 µs 相对**同刻父包**（同一发基线、同一窗口）**必须同时下降**才留；任一格上升即回滚。
2. **反证条件 / 归因**：若 c2 不降，**原因预登记为"每查询算术膨胀（`13·al` vs `5·al`）摊不过省下的两条 `GatherMask`"**，
   **不是**"`GatherMask` 便宜"、**不是**"窗口"。⇒ 这条失败**不否定**"交错域免解交错"这一族，只否定**这个模板形态**（见 §9）。
3. **零点对照**：c1/c7 与 `kk∉{4,8}` 的两格**必须与父包在噪声内**（`c1 ±0.05 / c7 ±0.15 / c8 ±0.05 / c2 ±0.18` µs）。
   本包对它们的唯一改动是 `+10 849 B` 死码（AGENTS §0.5 第 2 条：`+182 680 B` 死码 = 0.005 µs/KB ⇒ 预期 `+0.054 µs`）。
4. **8 格归属**：**只有 c2（fp32、`D=2`、`K=4`、`bx=2`）与 c8（fp16、`D=2`、`K=4`、`bx=1`）会进 `pairMode`**；
   c1/c7 是 `D=3`，c3/c4/c5/c6 是 `K>=64` ⇒ **本包对 8 格里的 6 格只有体积税**。这是本包的天花板，
   不要按"全 8 格等权"去期待均分变化。

---

## 9. 后续候选（**不在本包内，仅记录**）

§8 的算式直接指向一个更便宜的形态：**用**真机已 Pass 的**广播 `Sub`** 替掉本包的 3 条模板 op ——

```c
// 每查询：qpair = [qx,qy,qx,qy,qx,qy,qx,qy]（8 个 float），然后一条广播减法：
Sub(delta, raw, qpair, (uint64_t)64, (uint8_t)(al/32), {1,1,0,8,8,0});  // 逐字取自 v769 L2188
Mul(delta, delta, delta, 2*al);                                        // 逐字取自 v769 L2189
PairReduceSum(d2[t*asw], delta, (int32_t)(al/32), 64, 1, 1, 8);         // 逐字取自 v769 L2192
```

`{1,1,0,8,8,0}` 的第 3/6 位是 `src1` 的 block/rep stride = **0** ⇒ `src1` 每 8 lane 复用同一个 32 B 块
⇒ `[qx,qy]` 天然循环。这样每查询只需 **2 条 `2*al` 的 op + `PairReduceSum`**（≈`7·al` lane-op，**1.4×** 父包，
而不是 2.6×），并且 `pE`/`pO` 与它们的倍长整段**消失**。
代价：`qpair` 每查询要 8 次 `SetValue`（≈`59` cycle，UB 标量价 7.4）×或 2 次 `SetValue` + 2 次 `Adds` 倍长。
**⇒ 严格支配本包形态，但它是第二把刀，需要单独一发。** 本包按派单要求**只在 `PairReduceSum` 主体上零风险落地**，
把这条留给 `v2195`（若要做，本文件 §7 的脚本改一处 + 重跑即可，逐字节对拍是现成的）。

---

## 10. 复现

```powershell
python -X utf8 -B build/v2194_verify.py            # 静态 + A/B（约 3 分钟）
python -X utf8 -B build/v2194_verify.py --static   # 只静态
python -X utf8 -B build/v2194_verify.py --ab --quick
```

产物落在 `build/v2194_verify_out/`（每个用例的运行文本 + 计数器行 `STAT2194 …`）。
本包**没有**改任何既有脚本；`build/v2194_verify.py` 是新增文件。

---

## 11. 红线自查（逐条对照 AGENTS §3/§4/§9）

| 红线 | 状态 |
|---|---|
| 只 4 个文件、自造头文件 0 | ✅ 桩嵌在 `radius.cpp` 的 `#if defined(FPGATE_LAND)` 里，真机不可见 |
| `workspace` 严格 0 | ✅ host 未改，`currentWorkspace[0] = 0;` 仍在 |
| 源码 < 390 KB | ✅ 353 198 B |
| 算子名/文件名/结构体名/`ASCENDC_TPL_*` 不动 | ✅ 3 文件逐字节相同 |
| 禁 `PRINTF`/`getenv`/读环境变量 | ✅ 新增代码行 0 命中 |
| 32 B 写粒度 + 基址对齐 | ✅ 见 §7-A（`d2`/`c0`/`raw` 均 32 B 对齐；毒尾整块 `Duplicate` 起址 `nvu28` 是 8 lane 的倍数） |
| 相邻 UB 读写插 `PipeBarrier<PIPE_V>` | ✅ `pairMode` 每查询 6 条 op 之间 5 道 + 循环尾 1 道（`+7`）；倍长循环每步 1 道；毒尾后 1 道 |
| `SyncAll` 只在最外层 | ✅ 未新增任何跨核同步 |
| AICore 禁无符号 ↔ 浮点 | ✅ 新增代码行 0 命中（`(float)` 一次都没用） |
| 一个变体只改一件事 | ⚠️ 变量 A（主刀）+ 变量 B（瘦身 A）；B 的不可拆论证见 §2 |
| 与同夜基线逐格比 | ⚠️ 本机只做了逐字节 A/B，**µs 只能上平台** |
| 不许声称实测 | ✅ 全文 `[UNVERIFIED]`；`sid = 未发` |
