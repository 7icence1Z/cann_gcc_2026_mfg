# v2395-vechist —— 阶段 2 `cidP` 缓存向量化（唯一变量）

> **一句话**：把阶段 2 里 `cidP[dst+t] = cid` 的 **790 次逐点标量 UB 存**，换成 **3 条 int32
> `Adds(dst, u.cidA, 0)`**（8 lane 对齐段）+ 余数标量。输出**逐位相同**。预期 **−0.75 %（c4）/
> −1.12 %（c6）** ⇒ **落在 lead 的 `<2 %` 排除线内：本包不单独发炮**。
> `cAcc[cid]++` 的标量读-改-写**故意不动** —— 向量化它的价目见 §4，**结构上更贵**。

## 1. 血统

父包 `ops/radius/v2335-us4-fma`（未改一个字节），本包为整目录副本 + 只改 `op_kernel/radius.cpp`。

| 文件 | 本包字节 | 本包 md5 | 关系 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 342196 | `091472103a57f0448e0bf0dcaa03046f` | **已改**（父包 340492 / `6c4387b2b496c775`） |
| `op_kernel/radius_tiling.h` | 1562 | `1036a15004028cf2b3069319c56a7618` | 同父包 |
| `op_kernel/tiling_key_radius.h` | 3430 | `afada4ae46bf3485043760dd0bd40bde` | 同父包 |
| `op_host/radius.cpp` | 22801 | `3a9117f4cbec71b55c9dc38203abcd38` | 同父包 |

四文件合计 **369989 B** < 390 KB（399 360 B）；kernel `6130` 行（父包 6102 行）；
`\r\n`=0、BOM=0、`\ufffd`=0、控制字符=0。

## 2. 唯一变量（精确到行，附原文片段）

### 2.1 父包原文（`v2335-us4-fma` L4548–4553，点侧；L4567–4572，查询侧，逐字）

```cpp
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + pb0 + t), cid); }
        }
...
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t), cid); }
        }
```

**唯一变量**：只把 `if (cidCache) { cidP.SetValue(...) }` 这一句换掉。`cAcc/qAcc` 的读-改-写、
`u.cidA` 的读、`cidCache` 的算术、任何 DMA/向量 op 一概不动。

### 2.2 本包（L4549–4571 点侧、L4586–4600 查询侧）

```cpp
        if (cidCache) {
            const int32_t len8 = len & ~7;
            if (len8 > 0) {
                Adds(cidP[(uint32_t)(cidBase + pb0)], u.cidA, (int32_t)0, (uint32_t)len8);
                PipeBarrier<PIPE_V>();
            }
            for (int32_t t = len8; t < len; ++t) {
                cidP.SetValue((uint32_t)(cidBase + pb0 + t), u.cidA.GetValue((uint32_t)t));
            }
        }
        // `cAcc[cid]++` 保持不变：价目见 §4。
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
        }
```

### 2.3 为什么逐位相同（三条，缺一不可）

1. **语义**：`cidP[cidBase+pb0+t] = cid` 逐 t 展开就是「把 `u.cidA[0,len)` 拷到 `cidP[cidBase+pb0 ..)`」。
   `u.cidA` 是 `LocalTensor<int32_t>`、长度 `pblk`（`RadiusCsrUB` L3694），且 `cid` 恒等于
   `u.cidA.GetValue(t)`（父包同一行就写着）⇒ 源平面与旧值**逐 lane 同源**。
2. **算术**：整数 `x + 0` 无舍入、无溢出。`Adds(dst, src, (int32_t)0, n)` 是本仓真机已跑的形态
   （`Adds(ixi[sp], ixi, (int32_t)sp, c8)` L3033 一族；AGENTS §0.5 第 1 条：`Adds<int32>` 是活的，
   v719-tabdouble 判题 8/8 Pass）。
3. **边界（这条最要命）**：向量写**按 32 B 落盘、不按 `calCount` 截断**（AGENTS §4 第 1 条）。
   若直接写 `len`，硬件会写 `ceil(len/8)*8` lane；`cidP` 宿主是 `u.dd`（`oDD`..`oTM` =
   `oPJ+pcap*4`..`+pcap*4`，`RadiusCsrUB` L3626-3631），**多写 1 个 32 B 块就落进 `u.tmp`**。
   故：
   - 向量段一律 **`len & ~7`**（8 lane 的整数倍 ⇒ 不会有多余 lane）；
   - 余数 `[len8, len)` 仍走标量，地址与父包完全一致；
   - 覆盖范围**不越过** `[cidBase, cidBase+npt+nq)`（`cidCache` 本来就保证这一点）。

### 2.4 为什么不是已封方向

- 不是「造表向量化」（那是 `v365/370/371/640` 那族，**表本身**的构造），这里是**一份现成平面的连续拷贝**；
- 不是「写端攒批 / 空槽预填」（那是输出侧 GM 写，AGENTS §0.5 第 4 条）；
- 不是「换算法族」：直方图本体一字未动（§4 论证了它不能向量化）。

## 3. 价目（省多少串行访问、加多少向量 op）

### 3.1 省掉的串行访问（静态可数，不依赖探针）

每迭代父包是 **4 次 UB 标量访问**：`cidA.Get`、`cAcc.Get`、`cAcc.Set`、`cidP.Set`。

| 用例 | 每核标量迭代 `V = npt+nq` | 其中 `cidP.Set` | 改后 |
|---|---|---|---|
| c4（`n=24025/40≈600`，`m=7585/40≈190`） | **790** | **790 次存** | 0 次存 + 3 条 `Adds` + ≤14 次余数 |
| c6（`n=5184/40≈130`，`m=15232/40≈381`） | **511** | **511 次存** | 0 次存 + 2 条 `Adds` + 0 次余数 |

### 3.2 加上的向量 op（`总计` 是确定性计数器，见 §8）

- 本仓价：UB 标量访问 **7.4 cycle/次**（`v867`/`v886`/`celltab`，`OPLAW.md` §2）；向量 op 按
  **0.156 cycle/lane**。
- c4：省 `790 × 7.4 = 5 846` cycle；加 `784 lane × 0.156 = 122` cycle ⇒ **净 −5 724 cycle**。
  以 c4 `763 875 cycle/核`（laneprobe 口径）为分母 = **−0.75 %**。
- c6：省 `511 × 7.4 = 3 781`；加 ≈ `511 lane × 0.156 = 80` ⇒ **净 −3 701 cycle / 337 500 = −1.10 %**。

### 3.3 仪器给出的唯一正面验证（这条可信，因为它是确定性的）

`python -X utf8 -B build/laneprobe.py`，**父包 vs 本包**：

| 量 | 父包 | 本包 | Δ |
|---|---|---|---|
| `总计`（全局 40 核） | 73 428 | **73 548** | **+120 = +3.0 op/核** |
| `lane`（每核） | 722 992 | **723 776** | +784 = +19.6 lane/核 |

**+3 op/核正是预测值**：点侧两批（512、88，均 8 对齐）⇒ 2 条 `Adds`；查询侧一批 190 lane
（`190 & ~7 = 184`）⇒ 1 条 `Adds` + 6 次标量余数。**逐批对上了，说明改动就在它该在的地方。**

## 4. 为什么不向量化 `cAcc[cid]++`（价目 + 三条否证）

**结构性事实**：每核要放进桶里的元素 ***比桶还少***：c4 `V = 790`，而桶数
`B = C = 1024`（`RadiusCsrUB` L3617 注释逐字：「`ccap = (DD == 2) ? 1280 : 1736` //
格数上限（**2D C=1024** / 3D C=1728 ⇒ 表容 1736）」；c6 同理 `V = 511`）。

标量版实价（按本仓 7.4）：`790 × 4 × 7.4 = 23 384 cycle`（点+查询合计 790 迭代）

- **方案①「按桶扫」（lead 提议的 `Duplicate+CompareScalar+GatherMask+ReduceSum`）**：
  每桶 = 1 `CompareScalar`（600 lane = 2 个 512-lane 发射）+ 1 `ReduceSum` ⇒
  `1024 桶 × 2 op × 600 lane × 0.156 ≈ 191 700 cycle`（按 512-lane 发射粒度算 ≈ 327 000）
  ⇒ **是标量版的 8–14 倍**。
  ⚠️ lead 原文「`C ≤ 1024`，扫 1024 桶只需 `1024/512 = 2` 轮 512 lane，比 790 次串行便宜 100 倍」
  **少算了 512 倍**：铺进 lane 的是**点**（每桶都要把全部 600 个点比一遍），桶本身**没有**进 lane。
  真正的轮数 = `B × ⌈V/512⌉ = 1024 × 2 = 2 048 个向量 op`。
- **方案②「按点扫」**（把 `cid` 广播成标量、桶号 ramp 进 lane，每点 2 op × `⌈C/512⌉ = 2` 块）：
  `600 × 2 × 2 × 512 × 0.156 ≈ 191 700 cycle` ⇒ 同档，**更贵**。
  交叉点：`V×⌈C/512⌉×2×80 < V×4×7.4` ⇒ **`C < 95` 才划算**；而 shHist arm 的门是
  `const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);`（父包 L4585 / 本包 L4612）
  ⇒ **在这个 arm 里结构上不可能**。
- **方案③ 排序 + RLE**（`Sort32/MrgSort` → 相邻比较 → `Adds` 前缀和 → `GatherMask` 取段末）：
  排序本身只要 ~40 条 op（按 v2389 反解 ~20 cycle/条 ⇒ ~800 cycle，**这不算贵**），
  但 **没有 scatter 原语** ⇒ 段长仍得**逐桶标量 `SetValue`**。非空桶数
  `D_c = 1024·(1 − e^{−600/1024}) ≈ 455` ⇒ 散写从 `600×2 = 1 200` 次降到 `455×2 = 910` 次，
  **只省 290 次 = 2 146 cycle**，扣掉排序 ~800 ⇒ **净 ≈ −1 350 cycle = −0.18 %**。
  c6（`V=511`、`D_c ≈ 1024(1−e^{−511/1024}) ≈ 402`）几乎不省。

⇒ **结论：不向量化。** 天花板不是算法，而是「桶数 > 元素数」这个形状 + 没有 scatter 原语。
真要动它，正确方向是**改直方图的表示**（例如按 40 核分片直接铺进 `gPH`，省掉稠密表的转置），
那是阶段 3 的重写、归 lead 的排序臂，本包不碰。

## 5. 预登记判据（照 lead 口径）

- **P1 兑现线**：c4 **或** c6 单格 ≥ **−5 %**（`422.002 → ≤400.9`，`416.792 → ≤395.95`）才算兑现。
- **P2 排除线**：`<2 %` 即排除。
- **模型预测 −0.75 %（c4）/ −1.12 %（c6）⇒ 两格都落在 P2 排除线内。**
- **⇒ 本包的自我裁决：不发。** 它的价值是「把 `cidP` 这条 790 次标量存的账**清掉**」，
  以及证明这个方向的天花板只有 ~1 % —— 防止再有人为它花额度。
- 若日后与别的正向改动**合并**发炮，它不增加任何语义风险（34/34 逐字节 + c4/c6 PASS 已证）。

## 6. 门禁原始输出

```
# python -X utf8 -B build/v2202_suite/run_suite.py v2395-vechist
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.42 s + 运行 0.15 s
RESULT: PASS

# python -X utf8 -B build/laneprobe.py v2395-vechist
c4-n24025-m7585-k64-f32      PASS       28951060      43831    660.5   1205.04     0.1589
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=1047 spok=1047 dc=136529 gmsk=6020
    [逐原语指令预算] 总计 73548 条（全局，40 核合计）
c6-n5184-m15232-k17-f32      PASS       15177136      35136    432.0   2927.69     0.1922
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=2 spok=2 dc=99356 gmsk=7082
    [逐原语指令预算] 总计 76917 条（全局，40 核合计）
```

`c4/c6` 的 `csrok=40`（CSR 臂 40/40 核）、`poolg=1047 / spok=1047`（池排序臂真跑）与父包一致。

## 7. 对「标量直方图 = c4 的 44 %」的算术否证

（背景：`v2390-msfloor` 把 `RadiusGlobalCSR` 的 cell 循环整块 `break`，判题仍 8/8 Pass、c4 422.371
≈ 基线 422.002 ⇒ 那段**没执行**；于是「79 % 无归属」被重新归到阶段 2 的两条标量直方图上。）

1. **量级对不上**：44 % × 763 875 = 339 000 cycle ÷ 790 迭代 = **429 cycle/迭代**；
   每迭代 4 次访问 ⇒ **107 cycle/次 UB 标量访问**（若按 lead 的 3 次算则 143）。
   本仓价目里 UB 标量访问是 **7.4**，GM 标量读才 **73** ⇒ 该假设要求 **UB 标量访问比 GM 标量读还贵
   1.5–2 倍**，与本仓所有价目矛盾。
2. **上界**：即使给每次迭代额外罚一次满档依赖停顿（100 cycle/迭代，等于把 4 KB 常驻 UB 表当
   缓存缺失打），`790 × 100 = 79 000` = **10.3 %**；按 30 cycle/迭代算是 **5.7 %**。
   ⇒ 这个 loop 的**合理上界是 6–10 %**，不是 44 %。
3. **c6「几乎 100 %」也过不去**：需要 `337 500 × 1.0 / 511 = 660 cycle/迭代` = **165 cycle/次访问**
   （比 GM 标量读贵 2.3 倍）。
4. **`v2390-msfloor` 本身不提供价目**：8/8 Pass 只证明「那段没跑」，不证明「那段便宜或贵」。
   用「break 之后仍然 Pass」去推断某段的耗时是**无效推理**（见 §8 与 `v2396-histrep`）。

## 8. ⚠️ 新硬事实：`[LOCAL COUNT]` / 「真标量」计数器**不确定**，不能用于归因

同一份父包字节（`v2335-us4-fma`，md5 未变）连跑三次：

| 量 | 跑 1 | 跑 2 | 跑 3 | 重复性 |
|---|---|---|---|---|
| `dc`（DataCopy 计数） | 141 764 | 141 285 | 142 500 | **±0.4 %** |
| `gmsk` | 6 344 | 6 352 | 6 226 | ±1 % |
| 每核 `get+set` | 65 180 | 64 369 | 61 772 | **±5 %** |
| 「真标量」（扣 Gather lane 后） | 7 494 | 6 683 | **4 086** | **差 1.8 倍** |
| `总计` | 73 428 | 73 428 | 73 428 | **完全一致** |
| `lane` | 722 992 | 722 992 | 722 992 | **完全一致** |

⇒ 这些计数来自 `RadiusProbeHook` 的 **40 核非原子读-改-写**（丢更新），**不是测量**。

后果（都成立）：
- 我 v2386 那份报告里引用的 `每核 DataCopyPad=13.8 次 / 2.4 %` 本身就是**这个计数器的输出** ⇒
  连「分母」都不可信（lead 已采信 §22.4 口径错）；
- 任何「各相位占比」如果建立在 `dc/gmsk/get+set/真标量` 上，都在噪声里；
- 我上一份报告里的「真标量 = −3 802 次」（负数）就是这个竞态的直接产物。
- **唯一可信的本地量**：`总计`、`lane`、逐用例 PASS/字节、以及真实 µs。

## 9. 复现

```bash
python -X utf8 -B build/v2395_build.py build      # 由父包生成本包（幂等）
python -X utf8 -B build/v2202_suite/run_suite.py v2395-vechist
python -X utf8 -B build/laneprobe.py v2395-vechist
```
