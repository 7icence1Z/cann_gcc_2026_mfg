# v2561-nettab —— µs 四格薄路径：造表 op **12 → 6**（唯一变量 = 造表形态）

> ## 结论先行（本包要检验的那一句话）
>
> **造表的成本按「op 条数」计价，不按「轮数 / 依赖深度」计价。**
>
> 依据只有一组判题机读数（同一份 `cap=12` 机身，只差造表形态）：

| 包 | 造表 op 条数 | 造表轮数 | c1 (µs) | c2 (µs) | 归一后 c1（窗口按 c2 折算） |
|---|---|---|---|---|---|
| `v2556-us4bd12` | **12** | **6** | **6.657** | 7.150 | 6.657 × (7.087/7.150) = 6.598 |
| `v2557-us4comb` | **18** | **3** | 7.190 | 7.087 | **7.190 / 0.991 = 7.256** |

⇒ 少 6 条 op 但多 3 轮（依赖深度翻倍）的 `v2556` 反而**快 0.60 µs**（6.657 vs 7.256）
⇒ **op 条数计价成立，轮数/深度计价不成立。**
⇒ 推论（本包的立项逻辑）：把造表 op 从 12 砍到 6，`c1/c7` 应各得 **≈ −0.5 ~ −0.7 µs**；
按 §7 的四步计分，预期**均分 +2.08**（含把新增的 1 条 `Cast` 计入成本）。
⇒ 本包就是这句话的**判决性实验**：如果 `c1` 反而变慢，说明造表成本还有**第三维**（见 §9）。

---

## 0. 与简报指派的方案有一处偏离（**先看这一节**）

简报 §6 第 1 条原话：

> 「`DD==3` 单表：`ixf` 只为 `GatherMask` 存在，让它直接读 `ixs`（字节偏移），回填 `Adds(cS,tmpf,0,kk8i)`→`Muls(cS,tmpf,1/st,kk8i)`、预填 `-1f`→`-(float)st`（`v427` 已在厚路径跑过）。**删 6 条 `Adds` + 8 条 `SetValue` + 8 KB UB，op 12→6，纯净删除**，只对 c1/c7 有效。」

**照字面写不出来**，原因是选型细节而不是偷懒：

1. `GatherMask` 拷的是**位模式**（本仓 `v2249` 已核实：`GatherMask(dst, src, mask, true, count, {1,1,0,0}, selv)` 原样搬 32 bit）。
2. `Gather` 的解交错要的是 **int32 字节偏移表**（`Gather(c0, raw, ix, 0u, nvu)`，三调用基址 0/4/8，`DD==3`）。
3. 下游 `Cast(o1i, cS, RoundMode::CAST_ROUND, tot8i)`（L2923）要求 `cS` 里是**浮点点号** `j`。
4. ⇒ 若压出来的是 int32 字节偏移，回填处 `Muls(…, 1/st)` 作用在**位模式**上得到的是垃圾；
   若压出来的是浮点 `j*st`，`Muls(…, 1/st)` 才能逐位还原 `j`——但 `Gather` 又拿不到整型表。

**本包的解法（唯一变量仍是"造表形态"）**：只留**一张浮点表** `ixf`，值 = 字节偏移 `j*st`（`DD==3`）/ 恒等 `j`（`DD==2`）：

- `GatherMask` 压浮点 `j*st` → 空槽毒值 `-(float)st` → 回填 `Muls(…, 1/st)` = **逐位**还原 `j` / `-1.0f`；
- `Gather` 要的 int32 表由**循环后一次 `Cast(ixs, ixf, CAST_ROUND, nvu8)`** 整段得到（表值恒为整数，`CAST_ROUND` 无损；落点 `oIX` 那时还空着）。

**逐位精确性已在本机穷举证明**（`build/nettab/prec_check.py`，numpy fp32 全域）：

```
st = 8 : j ∈ [0,2048]  fl(fl(j*8) * fl(1/8))  == (float)j   逐位    bad = 0
st = 12: j ∈ [0,2048]  fl(fl(j*12) * fl(1/12)) == (float)j   逐位    bad = 0
fl(1/12) = 0x3daaaaab ;  -12 × fl(1/12) = -1.0f 逐位（空槽毒值精确）
⇒ precision_ratio 结构性 = 1，不是"跑出来刚好对"
```

**代价必须明说**：净值 = **−6 `Adds` −8 `SetValue` +1 `Cast` +1 `PipeBarrier`**（`DD==3` 每核）。
即「造表循环 op 条数 **12 → 6**」这一条**达成**，但「**纯净删除、不加任何新 op**」**没有达成**：
多了 1 条 `Cast`（+1 道屏障，≈1.04 cycle）。这 1 条不可省——没有它 `Gather` 就没有 int32 字节偏移表。
§7 的 Δ 预测**已把这 1 条 `Cast` 当成本扣掉**（`Adds` 单价 0.10 µs/op，`Cast` 同样按 0.10 µs 计）。

---

## 1. 血统与体积

| 角色 | 包 | 文件 | bytes | md5 |
|---|---|---|---|---|
| 父包 | `ops/radius/v2552-us4all` | `op_host/radius.cpp` | 22 801 | `3A9117F4CBEC71B55C9DC38203ABCD38` |
| 父包 | 同上 | `op_kernel/radius.cpp` | 361 165 | `E39BACE169823F9A09A3918FC3637869` |
| 父包 | 同上 | `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` |
| 父包 | 同上 | `op_kernel/tiling_key_radius.h` | 3 430 | `AFADA4AE46BF3485043760DD0BD40BDE` |
| **本包** | `ops/radius/v2561-nettab` | `op_host/radius.cpp` | 22 801 | `3A9117F4CBEC71B55C9DC38203ABCD38`（**与父包逐字节同**） |
| **本包** | 同上 | `op_kernel/radius.cpp` | **363 466** | **`4E90E5C9A4B6AF032A6493B93B0ECCAD`** |
| **本包** | 同上 | `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618`（逐字节同） |
| **本包** | 同上 | `op_kernel/tiling_key_radius.h` | 3 430 | `AFADA4AE46BF3485043760DD0BD40BDE`（逐字节同） |

- 四文件合计 **391 259 B**（父包 388 958 B，**+2 301 B**，全部是注释）< 硬顶 **399 360 B**（= 390 KiB，`build/bd40_audit.py` L20 的判据）⇒ 余量 8 101 B。
- `op_kernel/radius.cpp` **6 378 行**（父包 6 354 行，+24）。
- 体检：**CRLF = 0**、**U+FFFD = 0**、控制字符（除 `\n\t`）**= 0**。
- **`workspace_bytes` = 0**：`op_host/radius.cpp` L264-265 逐字
  `size_t *currentWorkspace = context->GetWorkspaceSizes(1);` / `currentWorkspace[0] = 0;`
  （host 与父包逐字节相同 ⇒ 这一条**根本没动**）。
- 包内只有上述 4 个文件 + 本 `NOTES.md`。

---

## 2. 唯一变量（具体到文件与行）

**只有 `op_kernel/radius.cpp` 的 `RadiusSmallDirect<DD, FP16>` 内 4 处**，且 `if constexpr (DD != 2)` 守卫：

| # | 新行号 | 内容 |
|---|---|---|
| 1 | L2499-2511 | 注释 + `constexpr float invTab = 1.0f/(float)(DD*4);`、`constexpr float negSt = -(float)(DD*4);`、种子循环：`DD!=2 ⇒ ixf[j] = (float)(int32_t)(j*st)`，`DD==2 ⇒ ixf[j] = (float)j` |
| 2 | L2534-2537 | 造表循环体内**只剩一条** `Adds`（浮点表，偏移 `j*st` 方向） |
| 3 | L2540-2545 | 循环后新增 `Cast(ixs, ixf, CAST_ROUND, (nvu+7)&~7)` + `PipeBarrier<PIPE_V>`（**仅 `DD!=2`**） |
| 4 | L2790-2792 | 空槽预填：`DD!=2 ⇒ Duplicate(tmpf, negSt, rem*asw)`，`DD==2 ⇒ Duplicate(tmpf, -1.0f, …)` |
| 5 | L2819-2821 | 回填：`DD!=2 ⇒ Muls(cS[rowOff], tmpf[t*asw], invTab, kk8i)`，`DD==2 ⇒ Adds(…, 0.0f, …)` |

**父包里被删掉的、逐字可查的两行**（行号为父包 `v2552-us4all`）：

- 父包 **L2500**：`ixs.SetValue((uint32_t)j, (float)j);`（种子循环内，每核执行 **8** 次）
- 父包 **L2524**：`Adds(ixs[sp], ixs, (float)(int32_t)sp, c8);`（造表循环内，每核执行 **轮数** 次）

`DD == 2`（c2/c8 走的路）**逐字节不变**：种子、循环、预填、回填的 `else` 分支与父包同值同序，
所以 c2/c8 的预期 Δ **恒为 0**（这也是本包的**内建对照**：c2/c8 漂 = 纯窗口）。

---

## 3. 逐 op 清单（每核 prep 一次，`DD==3`）

| 项 | 宽度 | 父包条数 | 本包条数 | Δ |
|---|---|---|---|---|
| `SetValue<int32>` 写 `ixs` 种子（S pipe） | 标量×8 | 8 | **0** | −8 |
| `SetValue<float>` 写 `ixf` 种子（S pipe） | 标量×8 | 8 | 8 | 0 |
| `Adds<int32>` 倍长 `ixs`（V pipe） | 8→2048 lane | **6**（c1，nvu=448）/ 8（c7，nvu=1025） | **0** | −6 / −8 |
| `Adds<float>` 倍长 `ixf`（V pipe） | 8→2048 lane | 6 / 8 | 6 / 8（值改成 `j*st`） | 0 |
| `PipeBarrier<PIPE_V>`（循环内） | — | 6 / 8 | 6 / 8 | 0 |
| `Cast` float→int32 整段复制（V pipe） | nvu8 lane | 0 | **1** | **+1** |
| `PipeBarrier<PIPE_V>`（`Cast` 后） | — | 0 | **1** | **+1** |
| `Duplicate` 空槽毒值 | `rem*asw` lane | 1（`-1.0f`） | 1（`-(float)st`） | 0 |
| `GatherMask` 压实 | — | 3（`c0/c1/c2`，`DD==3`） | 3 | 0 |
| 回填 `Adds`/`Muls` | `kk8i` lane | `Adds(…, 0.0f)` | `Muls(…, 1/st)` | 0（改 op 不改条数） |
| `Gather` 解交错 | — | 3（基址 0/4/8） | 3 | 0 |
| **造表循环内向量 op 合计** | — | **12**（2 条/轮 × 6 轮） | **6**（1 条/轮 × 6 轮） | **−6** |
| **prep 向量 op 总数（c1）** | — | **12** | **7**（6 + 1 `Cast`） | **−5** |
| **prep 向量 op 总数（c7）** | — | **16**（2×8 轮） | **9**（8 + 1 `Cast`） | **−7** |

不动的部分（逐字保留）：`NB`/`cap`/路由/屏障数量（循环外）/`GatherMask`/`Gather` 条数/写端/`segGate`。
唯一"改而不删"的是 `Duplicate` 的毒值与回填 op 的形态（`Adds 0.0f` → `Muls 1/st`），**条数不变**。

### 3.1 一处已知的**潜伏**不一致（不改，只登记）

死分支 `segA`（L2337 `const bool segA = false;`，`v2323` 负结果）里 L2849-2851 的 `GatherMask` 源是 `ixf`。
`DD==3` 时 `ixf` 现在装的是 `j*st` 而不是 `j`，若将来把 `segA` 打开，那个分支需要补同一条 `Muls(1/st)`。
今天它是**不可达代码**（`segA` 是编译期常量 `false`，且入口门 L2340 `(!a.seg) || (a.bx == 1) || segA` 里 `segA` 恒假）。
**不在本包修**——修它就是第二个变量。

---

## 4. UB 占用：实际变化 **0 B**（简报预期 −8 KB，未兑现）

逐字（本包 `op_kernel/radius.cpp`）：

```
L2391: constexpr uint32_t oIX   = oTT + 16384u;   // 8 KB (Gather 字节偏移表；之后复用)
L2392: constexpr uint32_t oIXI  = oIX + 8192u;    // 8 KB ([v1952] GatherMask 浮点恒等表 0.0f..)
L2405: constexpr uint32_t uEnd  = oYDC + 1536u;   // [v2025] 166016 B = 162.1 KB
L2415: constexpr uint32_t uEnd2 = oMKB + NBM / 8u;// [v2548] 166784 B = 162.9 KB
L2416: static_assert(uEnd  <= 188u * 1024u, "RadiusSmallDirect UB overflow");
L2417: static_assert(uEnd2 <= 188u * 1024u, "v2548: 加宽批缓冲越 188 KB");
```

**`uEnd = 166 016 B` / `uEnd2 = 166 784 B` 与父包逐字相同，一个 offset 都没动。**

为什么 −8 KB 做不到（不是没做，是**不可能**）：

1. 父包那 8 KB（`oIXI`）**本来就不是第二张表的容量，而是"表要活到查询循环"的代价**：
   `GatherMask` 在查询循环里读表，而 `cS`/`qv` 在 `oIX`（L2618-2619）——两者必须**同时**存在。
2. 本包把 `oIX` 留给 int32 表（`Gather` 读）、`oIXI` 留给浮点表（`GatherMask` 读），是**角色互换**，
   不是新增。两张 8 KB 区在父包就在那儿。
3. 「只留一张表」在**位模式**层面不可行（§0 的 4 条），除非把 `Gather` 换成别的东西——那会动第二个变量。

⇒ 本节如实报 **0 B**。简报里"−8 KB UB"是**顺手写的期望，不是可达目标**。

---

## 5. 三关读数（逐字，按顺序串行跑，全程 `-X utf8 -B`）

### 关 1：`python -X utf8 -B build\v2202_suite\run_suite.py v2561-nettab`

```
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
最强一发: csr-c3-d2k64-f16         Sort32 348 次 / 185920 proposal；MrgSort 2099 次 / 505920 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.41 s + 运行 0.20 s
总编译 13.43 s + 总运行 2.67 s
RESULT: PASS
```

⚠️ **这一关对本包几乎没有分辨力**——而且不是推测：把 §6 的 **M2**（表偏移差 2 槽，关 2 会红 17 例）打进包里再跑关 1：

```
用例 34/34 PASS
RESULT: PASS
FAIL 行数 = 0
```

⇒ **改造表改到关 2 红 17 例的程度，关 1 依然 34/34 全绿**（`build/nettab/mut_M2_gate1.log`）。
根因：关 1 没有"薄路径真跑了几核"的计数器，且 34 例里能进薄路入口（L2340 `64 <= n <= 2048`）的只有
`n = 1025 / 1770` 这类**派生用例**，**不含 448 / 770 的真形状**。

### 关 2：`python -X utf8 -B build\uslean2\harness_uslean32.py v2561-nettab --bns=40`（**唯一有分辨力的关**）

```
用例 102/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 4.4 s
RESULT: PASS  （4.6 s）
```

**逐核 `ok=B/B` + `Σnq == m` 全表核对**：102/102 例全部 `ok=B/B`；薄路径真触发的例子里 `Σnq == m` **无例外**。
`DD == 3`（本包改动的唯一对象）**36 例全部真跑薄路且全绿**（`n ∈ {64,128,200,512,1024,2048}` × `m ∈ {20,42,75}` × `k ∈ {8,32}`）：

```
sp-n64-m20-d3k8        b40 PASS ok=20/20 空核20 cov=OK    tok=OK   薄路:call=40  ok=20  Σnq=20/20 ==m   30 ms
sp-n64-m42-d3k8        b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=42/42 ==m   30 ms
sp-n64-m75-d3k32       b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=75/75 ==m   40 ms
sp-n128-m20-d3k32      b40 PASS ok=20/20 空核20 cov=OK    tok=OK   薄路:call=40  ok=20  Σnq=20/20 ==m   31 ms
sp-n128-m42-d3k8       b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=42/42 ==m   29 ms
sp-n128-m75-d3k32      b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=75/75 ==m   44 ms
sp-n200-m20-d3k8       b40 PASS ok=20/20 空核20 cov=OK    tok=OK   薄路:call=40  ok=20  Σnq=20/20 ==m   36 ms
sp-n200-m42-d3k32      b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=42/42 ==m   31 ms
sp-n200-m75-d3k8       b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=75/75 ==m   32 ms
sp-n512-m20-d3k32      b40 PASS ok=20/20 空核20 cov=OK    tok=OK   薄路:call=40  ok=20  Σnq=20/20 ==m   44 ms
sp-n512-m75-d3k8       b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=75/75 ==m   42 ms
sp-n1024-m75-d3k32     b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=75/75 ==m   54 ms
sp-n2048-m20-d3k8      b40 PASS ok=20/20 空核20 cov=OK    tok=OK   薄路:call=40  ok=20  Σnq=20/20 ==m   50 ms
sp-n2048-m42-d3k8      b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=42/42 ==m   48 ms
sp-n2048-m75-d3k32     b40 PASS ok=40/40 空核 0 cov=OK    tok=OK   薄路:call=40  ok=40  Σnq=75/75 ==m   60 ms
```

（上列摘 15 条，全 36 条逐字在 `build/nettab/gate2_uslean.log`；`d3` 用例数 36 / 薄路 `ok>0` 36 / `Σnq==m` 36，脚本统计无例外。）

`n = 2048` 那几例是本包**最重**的形状（8 轮造表 + 满 2048 lane 的 `GatherMask`/`Cast`）；
`DD == 2` 的例（`f16-n2048`、`edge-n2048`、`full-n128` 等）同样全绿 —— 它们是**内建对照**（代码逐字节未变）。

### 关 3：`python -X utf8 -B build\us4verify\run_us4verify.py v2561-nettab`

```
用例 25/25 PASS
排序链覆盖: Sort32>0 的用例 1 个；MrgSort>0 的用例 1 个；RadiusSortPoolG>0 的用例 1 个
最强一发: csr-k32-d2-f32           Sort32 266 次 / 80832 proposal；MrgSort 968 次 / 194304 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.42 s + 运行 0.20 s
总编译 9.98 s + 总运行 1.30 s
RESULT: PASS
```

形状关（**判题 µs 四格的真形状**，含 `DD==3` 的 fp32/fp16 两支）：

```
v5-c1-n448-d3k8-f32      b20 PASS  closed     ← c1 的真形状（n=448, DD=3, fp32）
v5-c1-n448-d3k8-f16      b20 PASS  closed     ← 同样形状的 fp16
v5-c7-n1025-d3k8-f16     b20 PASS  closed     ← c7 的真形状（n=1025, DD=3, fp16）
v5-c8-n1770-d2k40-f16    b20 PASS  wrap+      ← c8（DD==2，内建对照）
v5-bd-n1000-d3k8-f32     b20 PASS  closed
v5-bd-n2048-d3k16-f32    b20 PASS  closed
```

### 5.1 覆盖度结论（必须写清楚）

**只有关 2 有分辨力，关 1 / 关 3 都没有——两条都是对照实验证出来的，不是推理：**

| 门 | 在 M2（表差 2 槽）下的读数 | 判别 |
|---|---|---|
| 关 1 `run_suite`（34 例） | `用例 34/34 PASS` / `RESULT: PASS` / `FAIL 行数 = 0` | **零分辨力**（`mut_M2_gate1.log`） |
| 关 3 `run_us4verify`（25 例，含 `v5-c1-n448-d3k8-f32/f16`） | `用例 25/25 PASS` / `RESULT: PASS` / `FAIL 行数 = 0` | **零分辨力**（`mut_M2_gate3.log`） |
| 关 2 `harness_uslean32 --bns=40`（102 例） | `用例 85/102 PASS` / `RESULT: FAIL` / 17 例红 | **有分辨力**（1 槽就红：M1 84/102） |

- 关 3 里 `v5-c1-n448-d3k8-*` **形状是对的、但仍然抓不到造表错** ⇒ 那几例很可能没进 `RadiusSmallDirect`
  （名字里的 `n448` 只是输入形状，不保证走薄路）；**关 1/关 3 都没有"薄路真跑了几核"的计数器，给不出正证据**。
- 唯一有正证据（`薄路:call=40  ok=N  Σnq=m`）又有分辨力的门 = 关 2；本包的语义可信度**主要靠关 2 + §6**。
- 影子对照：**`DD == 2` 的例在三发变异下全部保持绿**（`edge-n2048`、`c2*` 等）⇒ 关 2 的红/绿是**跟着 `DD==3` 走**的，
  不是"整个测试框架随机翻红"。
- 精度：`precision_ratio` 由 §0 的穷举证明**结构性 = 1**（不是"测出来是 1"）。

---

## 6. 变异自证（证明本机对这条路径**有**分辨力）

做法：把 `op_kernel/radius.cpp` 的造表种子改坏 → 重跑关 2 → **必须变红** → 逐字节恢复 → 复核 md5。

| # | 变异（都只动 `DD==3` 路） | 预测 | 实测（逐字，全日志 `build/nettab/mut_M*.log`） |
|---|---|---|---|
| **M1** | 种子 `j*st` → `j*st + 4`（表**差 1 槽** = 1 个元素 = 点号 +1/3） | 红 | **红**：`用例 84/102 PASS`、**18 例 FAIL**（13 个 `sp-*-d3k*` + 3 个 `f16-*` + 2 个 `full-*`），如 `sp-n512-m42-d3k8 b40 FAIL ok=38/40 … <-- q6[s0] got(-1,-1) gold(6,360)` |
| **M2** | 种子 `j*st` → `j*st + 8`（表**差 2 槽** = 点号 +2/3 ⇒ 过 `CAST_ROUND` 的 ±0.5 门限） | 红 | **红**：`用例 85/102 PASS`、**17 例 FAIL**（12 `d3k` + 3 `f16-*` + 2 `full-*`） |
| **M3** | `invTab` → `0.5f * invTab`（**表保持精确**，只破坏回填） | 红 | **红**：`用例 56/102 PASS`、**46 例 FAIL**（`d3k`/`f16-*`/`full-*` 之外还波及 `ign-n128` / `edge-n64` / `edge-n65` / `edge-m1` / `k64-n128`），形态 `got(0,0) gold(-1,-1)` = 所有点号被压成 0 |

逐字摘录（各自日志里的原始行）：

```
M1: 用例 84/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 4.5 s
    RESULT: FAIL  （4.6 s）
    sp-n200-m20-d3k8       b40 FAIL ok=19/20 空核20 cov=OK    tok=2    薄路:call=40  ok=20  Σnq=20/20 ==m  <-- q10[s0] got(10,19) gold(-1,-1)
    full-n128              b40 FAIL ok= 0/40 空核 0 cov=OK    tok=587  薄路:call=40  ok=40  Σnq=75/75 ==m  <-- q0[s1] got(0,8) gold(0,14)
    f16-n2048              b40 FAIL ok=36/40 空核 0 cov=OK    tok=8    薄路:call=40  ok=40  Σnq=75/75 ==m  <-- q7[s0] got(-1,-1) gold(7,1235)
M2: 用例 85/102 PASS（…）  总运行 4.4 s / RESULT: FAIL  （4.6 s）        FAIL 行数 = 17
M3: 用例 56/102 PASS（…）  总运行 5.8 s / RESULT: FAIL  （6.0 s）        FAIL 行数 = 46
```

**三发变异全红；红的例全部落在 `DD==3` 薄路上，`DD==2` 的例（关 2 里的 `edge-n2048`/`c2*` 等）一例都没红**
⇒ 本机对这条路径**有**分辨力，且改动确实是承重的。顺带确认两件事：

1. **表偏移差 1 槽（4 B）就被抓** ⇒ 门禁在字节表轴上的分辨率是 **1 槽**；
   （M1 已能把输出打乱，因为 `Cast` 后的 int32 表是 `Gather` 的直接输入。）
2. 关 2 里的 `f16-*` / `full-*` 用例是 `DD==3` ⇒ **c7（`DD==3` + fp16）在关 2 里也有覆盖**，不只靠关 3。

**同一发 M2 还顺手把另外两关的分辨力也测了**（这是 §5.1 那张表的来源）：

```
M2 + 关 1 run_suite      → 用例 34/34 PASS / RESULT: PASS / FAIL 行数 = 0     （mut_M2_gate1.log）
M2 + 关 3 run_us4verify  → 用例 25/25 PASS / RESULT: PASS / FAIL 行数 = 0     （mut_M2_gate3.log）
M2 + 关 2 harness        → 用例 85/102 PASS / RESULT: FAIL / 17 例红          （mut_M2.log）
```

⇒ 门禁的分辨力**只集中在关 2**，且"关 1/关 3 全绿"在这条路径上**不构成通过证据**。

恢复后复核（`Copy-Item` 回快照，逐字节）：

```
restored md5 = 4E90E5C9A4B6AF032A6493B93B0ECCAD   bytes=363466
snapshot md5 = 4E90E5C9A4B6AF032A6493B93B0ECCAD
residual marks = 0                 ← 源码里 "MUT-M" / "0.5f * (1.0f" 字样 0 处
关 2 重跑：用例 102/102 PASS（…）  总运行 4.4 s / RESULT: PASS  （4.6 s）
```

⇒ **不是"本机零覆盖"**，不用走"人工推导"那条退路。

---

## 7. Δ 预测（四步计分：`t/tbest` → `÷0.405465` → `+1` → `100÷`）

- `tbest = [5.130, 4.450, 30.554, 77.606, 58.199, 30.931, 5.197, 4.507]`
- 基线读数（`v2558-c3route` 判题机，µs 四格）：`c1 6.854 / c2 6.674 / c7 7.287 / c8 7.024`
- 单价模型（唯一依据 = §0 那组读数）：`Adds`/`Cast` **0.10 µs/op**；`SetValue` 0.0037 µs（7.4 cycle）；`PipeBarrier` 0.0005 µs（1.04 cycle）
- 每格 Δ = `−0.10×(删掉的 Adds) + 0.10×(新增的 1 条 Cast) − 0.0037×8 + 0.0005×1`
- `c2/c8`（`DD==2`）代码逐字节不变 ⇒ Δ **恒 0**

计算脚本 `build/nettab/predict_delta.py`（可复跑），输出逐字：

```
cell       t0       t1     d_mu     score0     score1     单格d分     均分d分
c1     6.854    6.325   -0.529     58.324     65.945     +7.621     +0.953
c2     6.674    6.674   +0.000     50.009     50.009     +0.000     +0.000
c7     7.287    6.558   -0.729     54.536     63.547     +9.011     +1.126
c8     7.024    7.024   +0.000     47.749     47.749     +0.000     +0.000
Δ均分合计（c1/c2/c7/c8；c3-c6 判为不动）= +2.079
```

| 格 | 预期 µs | 单格 Δ分 | 均分贡献（单格 ÷ 8） |
|---|---|---|---|
| **c1** | 6.854 → **6.325**（−0.529） | **+7.62** | **+0.953** |
| c2 | 6.674（不动） | 0 | 0 |
| **c7** | 7.287 → **6.558**（−0.729） | **+9.01** | **+1.126** |
| c8 | 7.024（不动） | 0 | 0 |
| 合计 | — | — | **+2.08** |

敏感度（op 单价换成 ×0.6 / ×1.0 / ×1.4）：

```
op 单价 ×0.6 ⇒ Δ均分 +1.153 ，c1 -0.317 µs / c7 -0.437 µs
op 单价 ×1.0 ⇒ Δ均分 +2.079 ，c1 -0.529 µs / c7 -0.729 µs
op 单价 ×1.4 ⇒ Δ均分 +3.172 ，c1 -0.741 µs / c7 -1.021 µs
```

窗口项（预登记用，见 §8）：`k=1.00 ⇒ +2.079` / `k=1.03 ⇒ +1.907` / `k=1.06 ⇒ +1.760`。

---

## 8. 预登记判据（**发炮前就定死，读数回来只许照此判**）

**窗口度量 = `c2`**（本仓已证：`c2` 是唯一灵敏的窗口计，同码可漂 18%）。
读数回来先算 `k = c2_now / 6.674`；**`k > 1.03` 则四格 µs 一律除以 `k` 再比**，否则不归一。

| 判定 | 条件（都按归一后 µs 比） |
|---|---|
| **成（进主线）** | `c1 ≤ 6.60`（≤ −0.25 µs）**且** `c7 ≤ 7.05`（≤ −0.24 µs）**且** `c2/c8` 变化在 `±0.10 µs` 内（对照未被带动） |
| **保留（待复测）** | `c1` 改善 0.15~0.25 µs，或只有 `c1/c7` 之一改善、另一个持平 |
| **关线（写负结果）** | `c1 ≥ 6.85`（没动）或 `c7 ≥ 7.29` ⇒ 「造表 op 12→6 在 µs 四格上不兑现」⇒ 连同 `v2556/v2557` 那条"按 op 条数计价"一起降级为 `[UNVERIFIED]` |
| **回滚** | 任一格 `RE`/`WA`，或 `c1` 或 `c7` **变慢 ≥ 0.20 µs**，或 `c2/c8` 漂出 `±0.10 µs`（说明 `DD==2` 路被意外带动） |

⚠️ 判据里 **`c1` 是主判据、`c7` 是次判据**（两者形状不同：`nvu = 448` 对 6 轮 / `nvu = 1025` 对 8 轮，
本包删掉的 op 条数 6 vs 8 ⇒ `c7` 的预期收益更大）。**只有 `c2` 动、`c1` 不动的读法一律先怀疑窗口。**
⚠️ 单发读数的不确定度：`c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs` ⇒ 本包主判据门限（−0.25 µs）**高于噪声 5 倍**，可单发判。

---

## 9. 反证条件（什么读数会推翻本包的前提）

**本包的前提**：造表成本 ∝ **op 条数**，与轮数/依赖深度无关。

若出现下面任一条，则前提被推翻，必须写出**第三维**是什么：

1. **`c1` 变慢**（`≥ 6.85`，归一后）而代码路径上确实少了 5 条向量 op ⇒ 说明省下的 op 不值钱、
   而**新增的那 1 条 `Cast` + 1 道屏障**比省掉的 5 条更贵 ⇒ 第三维候选：**`Cast` 的单价远高于 `Adds`**（同 lane 数下类型转换可能走不同流水），
   或**屏障的位置**（本包在循环后多了一道 `PIPE_V`，它把造表与后续 `MTE2_V` 的**重叠**切断了）。
2. **`c1` 不动、`c7` 明显变快** ⇒ 说明收益与 `nvu`（轮数）成正比而不是与 op 条数成正比 ⇒ 第三维 = **轮数**，
   与 `v2556/v2557` 的结论矛盾 ⇒ 那条对照读数本身要重测。
3. **`c1/c7` 都变快，但 `c2`（`DD==2`，代码逐字节未变）同步变快** ⇒ 收益来自窗口/machine 漂移，不是造表 ⇒ 本包判"未兑现"。
4. **`c1/c7` 都变快但幅度不到预测的一半**（`c1` 改善 < 0.25 µs = §8 的"保留"档）⇒
   op 单价不是 0.10 µs/op 而是 ≲0.05 µs/op ⇒ 单价模型要按"lane 数 / 总 lane-op 量"重估，
   而不是按条数计价 ⇒ 本包仍可留（净删除不亏），但**"按 op 条数计价"这句话只能降级为弱形式**。

**另一条独立的反证**（与性能无关，语义层）：若判题机出现 `WA`，而本机 §6 三门全绿 ⇒
说明 `CAST_ROUND` 在 `nvu8 > nvu` 的尾部 lane（本包 `(nvu+7)&~7`）读到的是 `ixf` 的脏尾部 ⇒
修法是 `Duplicate` 尾部而不是改回两张表 ⇒ **但那时本包应直接回滚**（一次只改一件事）。

---

## 10. 交付清单 / 复现命令

```
python -X utf8 -B build\v2202_suite\run_suite.py v2561-nettab          # 34/34 PASS
python -X utf8 -B build\uslean2\harness_uslean32.py v2561-nettab --bns=40   # 102/102 PASS（唯一有分辨力）
python -X utf8 -B build\us4verify\run_us4verify.py v2561-nettab        # 25/25 PASS
python -X utf8 -B build\nettab\prec_check.py                           # 逐位精确性穷举
python -X utf8 -B build\nettab\predict_delta.py                        # §7 的 Δ 表
```

留档：`build/nettab/gate1_suite.log` / `gate2_uslean.log` / `gate2_final.log` / `gate3_us4verify.log`（三关完整 transcript）、
`build/nettab/mut_M1.log` / `mut_M2.log` / `mut_M3.log`（三发变异全文）、
`build/nettab/mut_M2_gate1.log` / `mut_M2_gate3.log`（M2 下关 1/关 3 仍全绿的对照实验）、
`build/nettab/kernel_good.cpp`（恢复用快照，与交付版逐字节同）。
**本包未发炮**（没有 `fire_pkg.py`、没有 `cannjudge.py submit`），也没有任何 git 写操作。
