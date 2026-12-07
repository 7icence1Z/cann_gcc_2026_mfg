# v2262-us4-chunk —— 分块扫描 + 「本核查询已满」早退

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v2221-s4pack-c4dma/`（真机最好 38.36） |
| 父包 kernel md5 | `17eafcaff0625e77a16e9996beed97f9`（338 009 B，6079 行） |
| 本包 kernel md5 | `01c4010e49d799d76b71b8824aa7e846`（345 054 B） |
| sid | **未发** |
| 判题读数 | **无**（本包只过了本地门禁；本机无 NPU、无 CANN） |
| 改动面 | **只有 `op_kernel/radius.cpp`**；`op_host/radius.cpp`（`3a9117f4…`）、`op_kernel/radius_tiling.h`（`1036a150…`）、`op_kernel/tiling_key_radius.h`（`afada4ae…`）三个文件与 `v2221` **逐字节相同** |
| 四文件合计 | 372 847 B（364.1 KB）＜ 390 KB，余量 26 513 B；`CRLF = 0`；无 `PRINTF` / `getenv` |

---

## 1. 唯一变量

**把「一遍扫完全部 `n` 个点」改成「按 `CS = 512` 分块扫，每块之后若本核全部 `nq` 条查询都已攒满 `k`（对齐 `kk8`）个命中就 `break`，不再 DMA / 不再算后面的块」。**

改动全部在 `RadiusSmallDirect`（`radius.cpp` L2289 起）内部，逐处行号（`read`/`grep` 口径）：

| # | 行 | 内容 |
|---|---|---|
| 1 | L2382–2385 | UB 追加八个缓冲：`oCSC = uEnd`（8 KB，`cS` 4 KB + `qv` 4 KB）、`oYFC = oCSC + 8192`（`rawYf` 的 fp32 落点，1 536 B）、`uEnd2 = 175744`，`static_assert(uEnd2 <= 188 KB)` |
| 2 | L2418 | `rawYf` 从 `oRAWH` 迁到 `oYFC`（`oRAWH` 是 fp16 点缓冲，分块后每块都要 DMA ⇒ 不能再被 y 的 fp32 覆写） |
| 3 | L2436–2446 | `CSU = 512`、`Tb0 = min(4, NBB / as0)`、**`chunky = (!segA) && (nvf > CSU) && (nq <= Tb0)`**、`cbs = chunky ? CSU : nvf`、`nSl[8]`（L2437 / L2438 / L2440） |
| 4 | L2451 起 | 点 DMA 长度改用 `cl0 = chunky ? CSU : nvu`；`GlobalTensor` 提到循环外只 `SetGlobalBuffer` 一次 |
| 5 | L2529 | 分块主循环 `for (uint32_t ch0 = 0;; ch0 += cbs)`；循环体内每块重算 `clen / cbase / nvu / al / as` |
| 6 | L2590 | 下一块的点 DMA 提前发（`if (chunky && (ch0 + CSU) < nvf)`），与当前块的算术重叠 |
| 7 | L2627–2628 | 分块路**只在第一块**把 `cS` 每条查询整行铺 `-1`（`kk8` 格） |
| 8 | L2697 | `ignSame` 毒化改用块内号：`pp = qi - cbase`，且只毒 `[0, clen)` 内的 lane |
| 9 | L2725 | **`!segA` 的 `tmpf` 铺底与 `segA` 的 `cS` 铺底拆开**：`else` 收紧成 `else if (segA)`（见 §5 bug ①） |
| 10 | L2732 / L2746–2757 | `selvs[8]` 收 `GatherMask` 的命中数；跨块 **标量** append `cS.SetValue(rowOff + nSl[ti] + s, tmpf.GetValue(...) + cbase)`，`cap = min(kk8 - nSl[ti], selvs[t])`，`nSl[ti] += cap` |
| 11 | L2867–2875 | 早退：`!chunky` 直接 `break`（老路径恒 1 轮）；否则 `allFull`（全部查询 `nSl[t] >= kk8`）或已到点集末尾就 `break` |

**`chunky == false` 的等价性**：此时 `cbs = nvf`、`clen = nvf`、`nvu / al / as` 与父包逐字相同，循环恒跑 **1** 轮、第一轮就 `break`，铺底仍走 L2723 的 `(!segA && !chunky)` 老支、落盘仍走 `Adds(cS[rowOff], tmpf, 0.0f, kk8i)` 老支。**这条不是"我觉得"**：变异 `m1-off`（把 `chunky` 强置 false）在 26 条专项用例上 **26/26 全绿**，且 34 例 / 三张密度表与 `v2221` 的失败集合**逐条相同**（§4）。

**语义红线（逐条对账）**

- first-K 扫描序：每块都按 `[ch0, ch0 + clen)` 升序压实，`nSl[t]` 单调增、只在**尾部**追加 ⇒ 跨块拼出来的 `cS` 行就是**扫描序前 `kk8` 个**。父包 `kk8 = ceil8(kk)` 后的尾巴仍由尾声（`kk8 == kk` 走快路、否则 `GatherMask(mkpu)` 截到 `kk`）处理，`[kk, kk8)` 里多出的真命中**无害**（同一截断）。未满 `kk` 时尾槽由 L2628 的铺底保证 `(-1, -1)`。
- `ignSame`：父包毒化 lane `qi`（全局号）；分块后 lane 号是块内偏移，故改 `pp = qi - cbase` 并加范围判定 —— **只有 `pp` 落在本块才毒**。（`m3-same` 变异把它退回 `pp = qi`，2 条同点集用例立刻红 ⇒ 这个断言点有牙。）
- `segA`（`c2` 分段路）：`chunky` 显式排除 ⇒ `c2` 走的还是父包那份逐字节代码。
- `r = 0` / 空 batch / `k > 64` / `D = 3`：都不进或都能进分块路并被专项表覆盖（§4）。

---

## 2. 为什么不是已封方向

- §0.2/§0.5 封的是**块级 AABB 预筛**（跳过率恒 0，因为点集在空间里铺满）、**一维 F2 桶**、**标量 qgrid**、**Cube/FixPipe** —— 都是"换一种**空间索引**来剪枝点"。
- 本包**不看坐标、不建任何空间结构**：它剪的是**时间**——一旦某条查询攒够 `k` 个命中，后续点对它**必然无用**（first-K 只认扫描序前 `k` 个）。这是**契约本身给出的**单调性，与密度无关、与分布无关。
- 因此它也不碰 §0.5 第 4 条（写端攒批/burst sink 已判负）与任何屏障/类型/`blockDim` 旋钮：**唯一的变化是"要不要扫下一块"**。

**量级依据（为什么值得发）**：判题数据命中率 **10~20%**（§0.0 `v741` 复盘），`k = 8` ⇒ 一条查询平均在 **≈53 个点**内就凑满 ⇒ 分 512 一块时**第一块就满**，后面 3 块**整块作废**。而 `CS = 512` 时每块 8 条向量 op × 512 lane 的机身价按 §0（0.094 cycle/lane，10.6 lane/cycle）≈ 386 cycle/查询/块 ⇒ c8（`nq = 2`、`Tb0 = 2`）省掉 3/4 的机身。

---

## 3. 验收口径（发之前看得懂的判据）

判题只看两件事：**8/8 Pass**（语义）和 **c8 的单格 µs**。

| c8 读数 | 判读 |
|---|---|
| `< 6.9 µs` | 机制兑现（早退真发生）—— 预期值 `[UNVERIFIED]` 约 `5.1`（按 §1 机身账） |
| `6.9 ~ 7.35 µs` | 机制**没兑现**（早退没触发或机身没省下来）⇒ 按 §5 第 2 条记负结果，不许回滚掩盖 |
| `> 7.35 µs` | 有害（多了 `V_S`/`S_V` 对与循环账） |

- 重复性（§0.6）：c8 单发分辨力 ±0.05 µs ⇒ 上面三档都读得出来。
- **c1/c7 预期逐位不变**（`n = 4097/1025`，`Tb0 ≥ 2` 但 `nq = 4 > Tb0` ⇒ `chunky = false`）；`c2` 逐位不变（`segA`）。
- ⚠️ **本包在 1% 密度下可能微负**：`k = 8` 而 4 块共 2 048 点只攒到几个命中 ⇒ 4 块全扫 + 4 对 `V_S/S_V` + 标量 append ≈ `+0.1~0.16 µs`。判题密度是 10~20%，但**这条风险必须记在账上**，见 §4 的 `chk-a-r1`。

---

## 4. 本地门禁读数（本机：无 NPU、无 CANN ⇒ **只证语义，不含任何时间信息**）

门禁 = `build/v2225_gate.py`（注入 `SMALL_US = true`）+ 冻结 34 例 `build/v2202_suite/run_suite.py`。

| 门 | 命令 | `v2221`（基线） | `v2262`（本包） | 判 |
|---|---|---|---|---|
| 官方 34 例，`SMALL_US = true` | `python -B build/v2225_gate.py --pkg=v2262-us4-chunk` | 34/34 | **34/34** | 一致 |
| 官方 34 例，`SMALL_US = false` | `python -B build/v2202_suite/run_suite.py v2262-us4-chunk` | 34/34 | **34/34** | 一致（此档真跑 `Sort32`/`MrgSort`，11 例） |
| 薄表 28 例 | `--cases=thin` | 24/28 | **24/28** | 失败集合逐条相同（4 条 `lb-c2-*` 是 `segA` 历史缺口，H7 已另案修） |
| 稠密 18 例 | `--cases=file:build/v2256_cases_dense.json` | 14/18 | **14/18** | 失败集合逐条相同（全 `dn-c2-*`） |
| `bn = 20/40` 12 例 | `--cases=file:build/v2256_cases_bn2040.json` | 10/12 | **10/12** | 失败集合逐条相同（全 `bn-c2-*`） |
| 稠密 × `bn2040` 30 例 | `--cases=file:build/v2256_cases_bn2040_dense.json` | 24/30 | **24/30** | 失败集合逐条相同 |
| **分块专项 26 例**（新增） | `--cases=file:build/v2262_cases_chunk.json` | — | **26/26** | 见下 |

### 4.1 为什么必须新建分块专项表

**官方 34 例里没有一条进 `chunky` 分支**：`c8` 的 `n = 8192`（`> 2048` ⇒ 厚路径）、`c7` 的 `n = 1025` 但 `nq = 4 > Tb0`、`c2` 是 `segA` ⇒ **34/34 全绿对分块路零覆盖**（AGENTS §9-⑳ 的同一类盲点）。现有薄表里只有 `lb-c8-m28-b10` 一条真进分块路 —— **而它就是抓 bug 的那一条**（§5）。

`build/v2262_cases_chunk.py` → `build/v2262_cases_chunk.json`，26 例，覆盖轴：

- **A 命中密度** `r = 1.0 / 3.0 / 6.0 / 12.0 / 30.0 / 60.0`（同一 shape，只放大半径）⇒ 决定早退在第几块触发，`r = 1.0` 就是 §3 里那条"可能微负"的极端；
- **B dtype** `f32`（走 `nf8` 的 8 B 对齐分支，与 f16 的 `nfh` 分支互不覆盖）；
- **C `D = 3`**（`ix`/`ixs` 建表只做一次，必须跨块存活 —— `oCSC`/`oYFC` 迁址的唯一验证点）；
- **D 块边界**：`n = 512`（单块对照，`nvf > CSU` 为假 ⇒ 必须仍走老路）/ `513` / `1024` / `1537`（尾块只 **1** 个点）；
- **E `k` 形态**：`k = 5`（`kk8 = 8 > kk` ⇒ 走通用尾声）/ `k = 64` / `k = 1`；
- **F `ignore_same_index`**：`same = True` 的同点集 4 例（`m = n`，靠 `bn = 512/256` 把 `nq` 压到 `Tb0`）；
- **G `bn = 20`** 判题拓扑（§9-⑳ 要求门禁之外另跑）。

### 4.2 变异证据（证明这些用例真的进了分块路）

`build/v2262_mut.py`，三发只影响 `chunky == true` 的变异，结果 `RESULT: PASS`：

| 变异 | 动的东西 | 新打红 | 判读 |
|---|---|---|---|
| `m1-off` | `chunky` 强置 `false` | **0 / 26** | 老路径与父包等价（回归保护成立） |
| `m2-acc` | `nSl[ti] += cap` → `+= cap + 1`（跨块游标错一格） | **19 / 26** | 分块累积**真在跑**；没红的 7 条是"第一块就满"或单块对照 |
| `m3-same` | `pp = qi - cbase` → `pp = qi` | **2 / 26** | 只有同点集档被抓 ⇒ `ignSame` 跨块有覆盖 |

---

## 5. 建包过程中抓到并修掉的两个真 bug（留档，都是"本地 34/34 全绿读不出来"的那种）

① **每块把 `cS` 整行重置成 `-1`**。父包这段是 `if (!segA) {铺 tmpf} else {铺 cS}`；我加了 `!chunky` 之后第一个分支为假 ⇒ 分块路掉进 `else` ⇒ **每块开头擦掉前面块攒下的全部命中**。症状：`lb-c8-m28-b10` 里每块命中 2 个、4 块后行内是 `(-1,-1,-1,-1,-1,-1,h,h)`，对小 `k` 就等于全 `(-1,-1)`。修法：`else` 收紧成 `else if (segA)`（L2725）。
② **`cS`/`qv` 与 `ix`/`pmsk` 的 UB 混叠**。父包 `cS` 落在 `oIX`、`qv` 落在 `oIX + 4096`，而 `ix`/`ixs`/`pmsk` 也在 `oIX` —— 父包只 prep 一次所以无事，**分块后第 2 块要重读 `ix`/`pmsk` 就会读到被 `cS`/`qv` 覆写的垃圾**。修法：**只追加、不搬动任何既有 offset**（`oCSC = uEnd`），并把 `rawYf` 一起迁到 `oYFC`。新 UB 尾 `175744 B`，四个界址全部 32 B 对齐（`166016 / 170112 / 174208 / 175744` = 第 5188 / 5316 / 5444 / 5492 格），`static_assert(uEnd2 <= 188 KB)`。

---

## 6. 盲点与 `[UNVERIFIED]` 清单

- **本机没有任何时间读数**。§2 的机身账、§3 的 `5.1 µs` 全是 `[UNVERIFIED]`（依据：§0 的 0.094 cycle/lane 与 c8 的 `nq = 2`、`Tb0 = 2`；反证条件：c8 读数 `≥ 6.9`）。
- **本地 shim 不模拟流水/对齐/`GatherMask` 时延** ⇒ `V_S`/`S_V` 对的数量、标量 append（`2 * cap` 次 UB 标量访问，`cap ≤ kk8`）的代价、32 B 写粒度**都没验**。这些只有真机能答；shim 只保证"值与扫描序对"。
- **本地门禁不校验 `op_host` 的 `SetBlockDim`**（本包 host 逐字节照抄父包 ⇒ 不是新增风险）。
- `handoff/gpt/tools/check_scope.py --check` 在本机**挂死（> 120 s 无输出）**，故未跑；等价信息（既有包未改、只新增本包）在 §"改动面"与上面的 md5 表里。**交付前请由 lead 侧补跑一次。**
- 分块路对 **`n > 2048`** 的 shape 不生效（`SMALL_US` 的门在 host 侧就把它们打回厚路径）⇒ **本包只可能影响 µs 四格里的 c8（以及 c1/c7 的"不变"）**，ms 三格一律不动。

---

## 7. 复现

```bat
python -B build/v2262_us4_chunk_make.py                                 :: 重新生成本包（md5 守卫，改不动父包）
python -B build/v2225_gate.py --pkg=v2262-us4-chunk                      :: 34 例，SMALL_US = true
python -B build/v2202_suite/run_suite.py v2262-us4-chunk                 :: 34 例，SMALL_US = false
python -B build/v2225_gate.py --pkg=v2262-us4-chunk --cases=thin         :: 28 例薄表
python -B build/v2262_cases_chunk.py                                     :: 生成分块专项 26 例
python -B build/v2225_gate.py --pkg=v2262-us4-chunk --cases=file:build/v2262_cases_chunk.json
python -B build/v2262_mut.py                                             :: 三发变异（期望 RESULT: PASS）
```

⚠️ 非 34 例的用例表跑完会打印 `RESULT: FAIL（一次 Sort32 都没跑 ⇒ 排序语义零证据）`——那是脚本对"这批里没有走排序链的用例"的固有提示，**不是用例失败**；只看 `用例 N/N PASS` 与逐例行。
