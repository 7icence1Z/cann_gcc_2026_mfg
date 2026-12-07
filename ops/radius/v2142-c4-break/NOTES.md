# v2142-c4-break —— 把 c4 的 `ignore_same_index` 自命中剔除从「距离域 6 条宽惩罚链」改成「掩码清位」

- 血统：`v2136-c2-thin-unlock`（`op_kernel/radius.cpp` md5 `F1C4236DCE5F6642A1446DEDFF3938A3`，314 012 B，5 754 行）
- 本包：`op_kernel/radius.cpp` md5 **`FAAB390EAED652C739CB18B1A45C149C`**，317 983 B（+3 971 B），5 788 行
- 其余三文件与父包**逐字节相同**（`radius_tiling.h` `1036A15004028CF2B3069319C56A7618` / `tiling_key_radius.h` `AFADA4AE46BF3485043760DD0BD40BDE` / `op_host/radius.cpp` `3A9117F4CBEC71B55C9DC38203ABCD38`，均 1 562 / 3 430 / 22 801 B）
- 四文件合计 **345 776 B < 390 000 B**，`CRLF = 0 / CR = 0`，`noinline` 5 处（未减），`SyncAll` 1 处（未减）
- ⚠️ **本机无 NPU、无 CANN** ⇒ 本文件里所有 µs / 收益 / cycle 数字一律 `[UNVERIFIED]`，是**解析账**，不是读数。
- 未发炮（平台未提交），故无 sid。

---

## 0. 一句话

c4 的 419 µs 里有 **≈41.6 % 的向量 lane** 花在一条**只有 c4 会执行**的惩罚链上（八个用例里只有 c4 的 `ignore_same_index == 1`）。
本包把这条链换成「`CompareScalar<NE>` + 一条 `And<uint16_t>`」，算法上等价、语义上逐位相同，
模型账 **419.4 µs → ≈277 µs（≈1.52×，区间 1.1×–1.5×）**`[UNVERIFIED]`。

---

## 1. 根因拆解：**为什么 c4（点数更少）比 c5 慢 2.16×**

### 1.1 先排除"退化 / 没进算法臂"

判题拓扑（`bn = 40`）下本机驱动实测（`build/v2142_verify_out/_sec2.log`，与 `build/v2117_probe_out/ref_c4.log` 逐字对上）：

```
CSR ok=40 nqsum=4096 unwritten0=0 unwritten1=0 sort32=410 mrgsort=2556 viol=0
PROBE spok=290 nosok=4 batch=160 qs=0 qsok=0 qsfb=0 halo=0 pfx=80 part=103 gs=1280 cp=40960
      used_spOK: 128:2 192:4 256:26 320:5 384:28 448:21 512:10 576:90 640:104
```

- `ok=40` ⇒ **40/40 核全部进 `RadiusGlobalCSR`**，没有一格回退标量链；
- `spok = 290 / nosok = 4` ⇒ 97 % 的格进 spOK 臂（有 `GatherMask`），不是旁路；
- `viol=0`、`unwritten0/1 = 0`、`Σnq == m` ⇒ 契约无违例、无漏写。

**⇒ 没有退化分支。慢就是真慢。**

### 1.2 真正的差别是**查询条数**，不是"每查询算术"

| | c4 | c5 | 比 |
|---|---|---|---|
| 形状（`FACTS.md` §66） | `D=2 f32 n∈[16 384,20 480] m ≥ 12 288 k=32 ignSame=1` | `D=3 f16 n∈[57 344,65 536] m ≈ 4 095 k=32 ignSame=0` | — |
| `m`（查询条数，探针实测） | **22 272**（`ref_c4.log`；`nqsum = m`） | **≈ 4 095** | **5.44×** |
| 每核查询（`bn=40`） | **557** | **102** | 5.44× |
| 输出字节 `2·m·k·8` | **11.4 MB** | **2.1 MB** | 5.44× |
| 实测总时间 | 419.4 µs | 194.2 µs | 2.16× |
| **反推每查询** | **753 ns** | **1 904 ns** | **0.40×（c4 更便宜！）** |
| 每查询的向量 lane（本包模型，§1.3） | 10 924 | 11 440 | **0.95×（c4 每查询干的活反而更少）** |
| `qsArm`（96-lane `Sort32`+`MrgSort`） | **恒 0** | **1 616 次**（probe） | c5 每查询多付 ≈505 cycle |

**结论：所谓"反直觉"其实不反直觉。**
c4 是**查询条数 × 输出条数**驱动的（5.44× 于 c5），而它**每一条查询反而更便宜**（0.53× 于 c5）——
因为 c5 要付：`DD=3`（距离链 8 条宽 op 而不是 5 条）、fp16 双面池装填 + 9 次 `Cast`、
`al64 ≈ 960 → as = 1024 / TbB = 4`、以及 `qsArm` 排序臂（96-lane `Sort32` + `MrgSort`，probe 里 c5 的 `qsArm = 1616`，c4 恒 0）。
**5.44× × 0.40× = 2.16×**，正好对上实测。

### 1.3 c4 的 419 µs 花在哪：**lane 吞吐**，不是延迟

按本仓自己的有效价（`AGENTS.md` §0.2：我们三格都贴在 **0.156 cycle/lane**）反解：

```
cycle/查询 = 419.4e-6 s × 1.8e9 Hz / 557 = 1 356 cycle
lane/查询  = 10 924（模型，逐条列在下面）
⇒ 本格有效价 = 1 356 / 10 924 = 0.1241 cycle/lane   （与 0.156 同量级，可信）
```

阶段 5（含阶段 6 的行构建）每查询的 lane 账，**逐条 op 摊到 1 条查询**（`al=704, as=768, nb=5, w=nb·as=3 840`；
批内一条 op 覆盖 `nb` 条查询 ⇒ 摊到单条查询要除以 `nb`）：

| 块 | 具体 op（摊到 1 条查询的 lane） | lane/查询 | 占比 |
|---|---|---|---|
| 距离链 `D=2` | `Adds(ppx)` 704 + `Mul` 768 + `Adds(ppy)` 704 + `Mul` 768 + `Add(dB)` 768 | 3 712 | 34.0 % |
| **`ignSame` 惩罚链（只有 c4 跑）** | `Adds(tB, ppj, -qi)` 704 + **`Mul` / `Mins` / `Adds` / `Muls` / `Add` 各 768** | **4 544** | **41.6 %** |
| 掩码/压实 | `CompareScalar<LE>(w)` 768 + `Duplicate(dd)(w)` 768 + `GatherMask(al)` 704 + `Cast`/`Duplicate(row32)` ≈ 12 | 2 252 | 20.6 % |
| 阶段 6 `o0` 行构建（`Gather`/`Adds`/`Sub`/`Maxs`/`Mins`/`Mul`/`Cast`，`rowB=64` 批） | ≈ 416 | 416 | 3.8 % |

- **旧 `ignSame` 链 = 704 + 5×768 = 4 544 lane/查询**（这是本格第二大的单项，且是唯一可删的单项）。
- 其余三块都不能删：距离链是语义；掩码/压实是契约（first-K 与 `(-1,-1)`）；阶段 6 已经压到 64 行一批。

**⇒ 单块唯一"可删且占四成"的就是 `ignSame` 惩罚链，而它只有 c4 会跑。**

### 1.4 为什么这条链是 6 条（而不是 1 条）

旧实现在**距离域**里让 `j == qi` 的那一条 lane 比较不过：

```cpp
Adds(tB[ts*as], u.ppj, -(float)qi, al);   // t = j - qi
Mul (tB, tB, tB, w);                      // t = (j-qi)^2      ∈ {0} ∪ [1, ∞)
Mins(tB, tB, 1.0f, w);                    // t ∈ {0, 1}
Adds(tB, tB, -1.0f, w);                   // t ∈ {-1, 0}
Muls(tB, tB, -1.0e30f, w);                // t ∈ {1e30, 0}   ← 自命中抬到 1e30
Add (dB, dB, tB, w);                      // d^2 += 1e30
```

**在距离域里 6 条是下界**：要把 `{0, ≥1}` 映成 `{+BIG, 0}` 至少需要
「差 → 平方 → 截断 → 取反 → 缩放 → 累加」五道变换 + 一次累加，
而 `Select(` / `Muls<int32_t>` / `Duplicate<int64_t>` / `CAST_FLOOR` 全是红线，
`FMA` 融进 `d²` 会改末位（必 WA）。**所以只能换域，不能在原域里省。**

---

## 2. 唯一变量（具体到文件与行）

**文件**：`op_kernel/radius.cpp`（只改这一个文件）

### 2.1 删（父包 L4848–4864，本包已整段消失）

`RadiusGlobalCSR` 阶段 5 spOK 臂里 `if (spOK && a.ignSame) { … }` 的 6 条距离惩罚链，
以及它在 `w` 域上多付的 5 道 `PipeBarrier<PIPE_V>`。

### 2.2 加（本包 L4856–4900，紧跟 `CompareScalar(u.msk, dB, a.r2, LE, w)` 之后）

```cpp
if (spOK && a.ignSame) {
    LocalTensor<uint16_t> mw16   = u.msk.template ReinterpretCast<uint16_t>();
    LocalTensor<uint16_t> mw2_16 = u.msk2.template ReinterpretCast<uint16_t>();
    for (int32_t tq = 0; tq < nb; ++tq) {
        const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + tq));
        CompareScalar(u.msk2[(uint32_t)((tq * as) / 8)], u.ppj, (float)(int32_t)qi2,
                      CMPMODE::NE, (uint32_t)al);
        if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
    }
    PipeBarrier<PIPE_V>();
    And(mw16, mw16, mw2_16, (int32_t)(w / 16));     // ← 唯一新增原语：整批一次位与
    PipeBarrier<PIPE_V>();
}
```

### 2.2b **`And` 的数据类型：必须 `uint16_t`，不能 `int32_t`**（2026-12-01 lead 审单查出的硬 bug）

我自己按官方文档复核过（`web_fetch` 正文，不是转引）：
<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0041.html>

> **模板参数 T**：「Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持的数据类型为：**int16_t、uint16_t**。」
> （Atlas 训练系列 / 推理系列 AI Core / A2 / A3 同样只列 `int16_t、uint16_t`。）
> **约束说明**：「特别地，针对 `uint32_t/int32_t` 类型的 `And` 操作，支持通过 `ReinterpretCast` 的方式来实现：
> 使用 `LocalTensor` 的 `ReinterpretCast` 转换成 `uint16_t/int16_t` 后再调用 `And` 进行计算。
> **直接传入 `uint32_t/int32_t` 类型的数据，在不同版本型号上表现会有所差异**，比如：
> - 整个 tensor 参与计算 和 tensor 前 n 个数据计算接口**支持传入** `uint32_t/int32_t`，
>   **但是 tensor 前 n 个数据计算的 `count` 需要设置为期望计算个数的 2 倍**才能精度符合预期；
> - **编译报错**：Atlas 训练系列产品 / 推理系列产品 AI Core；
> - CPU 报错：Atlas 200I/500 A2 推理产品。」

⇒ 我原来写的 `And(LocalTensor<int32_t>, …, count = al/32)` 有两重错，而且**第二重比 lead 报的更危险**：
1. 在**判题机同族**（A2）上它不报错，而是**静默只算 `count/2` 个元素** ⇒ 掩码只清一半 ⇒ **WA 且难查**；
2. 在 Atlas 训练/推理系列上直接**编译报错**。
⇒ 已按文档给的唯一正解改成 `ReinterpretCast<uint16_t>` + `And<uint16_t>`，并把 `count` 从「`al/32` 个字」改成
「`w/16` 个 uint16 元素」（元素数，不是字节数、不是 `w`）。门禁里加了三条红线：`And(` 所在行不许出现 `int32_t>` / `int16_t>`；
`And(mw[` 与 `(int32_t)nw)` 计数必须为 0；`And(mw16, mw16, mw2_16, (int32_t)(w / 16))` 必须恰好 1 条。

### 2.2c 为什么是**整批一次** `And`（lead 的第二条建议，已采纳）

`as = (al + 255) & ~255` 恒为 256 的倍数 ⇒
- 槽起点字节偏移 `(tq·as)/8` 恒为 32 的整数倍（满足 `CompareScalar`/`And` 的 32 B 起始地址对齐）；
- `w = nb·as` 恒为 256 的倍数 ⇒ `w/8` 字节（= `w/16` 个 `uint16_t`）恒为 32 的整数倍（满足 32 B 写粒度，红线 §9-⑦）；
- `mskB = pcap/8 = 512 B = 256 个 uint16`，`w ≤ pcap` ⇒ `w/16 ≤ 256` **绝不越界**（门禁 §1 已解析验证）；
- `u.msk` 落点 `oMK = 144896`、`u.msk2` 落点 `oM2 = 188928`，两者 `% 32 == 0`。

于是 `nb` 次 `CompareScalar` 连发 + **一次** `PipeBarrier` + **一条** `And` 即可，比逐槽 `nb` 条 `And` 少 `nb-1` 条窄向量 op。
槽内 `[al, as)` 的 padding 位会被这次整批 `And` 一起改写，但唯一读者 `GatherMask(..., al, ...)` 只读每槽前 `al` 位
（父包这些位本来就是 `CompareScalar(w)` 留下的残渣，从来没有语义）⇒ **无观察者**。
（`msk2` 的 `[al, as)` 未被 `CompareScalar` 写过，是 UB 旧值；`And` 读它只是把这些无用位弄成另一个旧值，不落盘、不参与判定。）

### 2.3 为什么是 `NE` + `AND`，而不是 `EQ` + `XOR`（**这条不能想当然**）

`c4` 的 `m ≠ n`（22 272 vs 20 480，**查询点与候选点不同源**）⇒ 存在 `j == qi` 但 `d² ≠ 0` 的 lane。
- `EQ` + `XOR`：该 lane 的命中位本来是 0，`0 XOR 1 = 1` ⇒ **凭空造出一个假命中**；
- `NE` + `AND`：该 lane 的命中位本来是 0，`0 AND 0 = 0` ⇒ 干净。

**等价性证明**（与旧链逐位相同）：
旧链对 lane 的效果 = 「若 `j == qi` 则该位必清」；新路对 lane 的效果 = 「`msk &= (j != qi)`」= 同一个谓词。
两种都不会新增命中位，都只可能清位 ⇒ **逐位等价，与 `dB` 的具体取值无关**（所以 `m ≠ n` 也安全）。

### 2.4 UB 落点（唯一一处布局改动）

```cpp
static constexpr int oM2   = (DD == 2) ? 188928 : (oSB + spcap * 4);   // 512 B 第二张掩码
static constexpr int ubEnd = oM2 + mskB;
LocalTensor<uint8_t> msk2 {TPosition::VECCALC, oM2, mskB};
static_assert(RadiusCsrUB<2>::ubEnd == 189440, "v2142 DD==2 UB peak = v2045 峰 188928 + 512 B 第二掩码");
static_assert(RadiusCsrUB<2>::oM2 == 188928 && (RadiusCsrUB<2>::oM2 % 32) == 0, "v2142 DD==2 msk2 32 B 对齐");
```

- `DD == 2`：v2045 峰 `188928` 之后还剩 `192512 − 188928 = 3 584 B`，取前 512 B（**余量 3 072 B 仍 > 一张掩码批的最坏写 512 B**）；
- `DD == 3`：接在 `spB` 之后 `181280 → 181792`（余量 10 720 B）；
- `188928 / 32 = 5 904` ⇒ 32 B 对齐；每个子段落点 `wo*4 = tq*as/8` 字节，因 `as % 256 == 0` ⇒ 也是 32 B 对齐（满足 §4 第 1 条写粒度）。

### 2.5 唯一变量的边界自检

- 新代码在 `if (spOK && a.ignSame)` 里。`FACTS.md` §66：**八个用例里只有 c4 的 `ignore_same_index == 1`**
  （`c2/c6/c8` 是 `k % 8 != 0` 的接缝档、`c3/c5/c7` 是 `ignSame = 0`）⇒ 另外七格**结构性到不了这段代码**。
- 删除的 6 条链只在 spOK 臂；`non-spOK / qsArm` 臂那份自带 `if (a.ignSame && jj == qi) continue;` 的标量剔除**一字未动**。
- `noinline` 5 处不变、`SyncAll` 1 处不变、四条 `static_assert` 只加了新峰、`op_host` / 两个 `.h` 逐字节不变。

---

## 3. 周期账（**全部 `[UNVERIFIED]`**）

反解价：`cycle/查询 = 1 356`，`lane/查询 = 10 924` ⇒ **0.1241 cycle/lane**（本格自洽价，与仓里的 0.156 同量级）。

| 项 | 旧 | 新 | Δ |
|---|---|---|---|
| `ignSame` 剔除 | `Adds(tB, ppj, -qi, al)` × `nb`（= **704 lane/查询**）<br>+ `Mul`/`Mins`/`Adds`/`Muls`/`Add` 各 1 条 `w = nb·as` 宽（= 5 × 768 = **3 840**）<br>合计 **4 544 lane/查询** | `CompareScalar<NE>(al=704)` + 一条 `And<uint16_t>(w/16 = 240 个 uint16 = 120 个 4 B lane)` = **824 lane/查询** | **−3 720 lane/查询（−41.6 % of 全查询 lane）** |
| 换算 cycle（按 0.1241/均价） | 4 544 × 0.1241 = 564 | 824 × 0.1241 = 102 | **−462 cycle/查询** |
| 屏障 | 6 道 `PIPE_V`（≈1.04 cycle/道，`FACTS.md` §24 律 1） | 2 道 | −4 cycle |
| 逐查询标量读 `u.qif` | `nb` 次/批（本来就有） | 同（+0 次） | 0 |
| **合计（均价口径）** | 1 356 cycle/查询 = 419.4 µs | **≈ 894 cycle/查询 = 277 µs** | **≈ 1.52×** |

**⚠️ 这个 1.52× 有一个我必须自己说出来的脆弱点**：删掉的 5 条 op 是**同一类**宽 `Mul`/`Min`/`Mul`（`w=3 840` lane 一次发完），
它们很可能是本块里**最便宜**的那类 op。仓里两个价格锚点差 3.4×：
- **均价 0.1241 cycle/lane**（本格反解）⇒ 省 462 cycle ⇒ **277 µs / 1.52×**；
- **紧凑宽 op 实测 0.036 cycle/lane**（`FACTS.md` §17.1 / §23，窄块紧凑循环）⇒ 只省 134 cycle ⇒ **378 µs / 1.11×**。
- 还有一个**反向**因素我没法量化：这 5 条是**依赖链**（`Mul→Mins→Adds→Muls→Add`，每步一道屏障），
  在延迟受限区它们各付一次完整延迟 ⇒ 实际省的可能**多于**均价口径。

⇒ **诚实区间 = 1.1× ~ 1.5×**，中点按均价记 `≈ 277 µs`，但**不许把它当承诺**。这正是下面预登记判据 ① 要判的那件事。
- `lane/查询` 来源：`build/v2117_probe_out/p2116b.log` 的 `_suite_vec` 交易模型（语义/静态计数，**不是硬件读数**）。
- 守卫：本包只动 c4 独有的一条链，**另外七格的生成指令逐字节不变**（`op_host` 与两个 `.h` 也逐字节不变）⇒ 结构性零风险。

### 3.1 为什么不是 3×

1. **`ignSame` 链占 c4 的 41.6 %**，删干净也只值 `1 / 0.584 = 1.71×`。**本包已经贴在这个上限上。**
2. 想再翻倍必须砍 **`al` 本身**（每查询 700 条候选服务 1 条查询 ⇒ 26× 浪费）。
   但 `al` 的来源是「`G=32` 网格 × 3×3 邻域 × 每格 51.2 点 × 3 行合并」，
   要把它减半得把格距减半（`r/2` ⇒ 需要 5×5 邻域），格数 `32² = 1024 → 64² = 4096`，
   而 `ccap(DD=2) = 1280` ⇒ 9 张表要 `9 × 4096 × 4 = 147 456 B`，**188 KB UB 装不下**。
   ⇒ **`al ≈ 700` 是 UB 容量硬顶，不是可以再优化的参数。**（这条要在下一轮开工前先认下来。）
3. 距离链 5 条 op（`Adds/Mul/Adds/Mul/Add`）在 `D=2` 已是下界（FMA 禁用、`Select` 禁用）。

---

## 4. 门禁结果（`python -X utf8 -B build/v2142_verify.py`）

### §0 静态红线 / 四文件身份

```
op_kernel/radius.cpp            317983 B  CHANGED   CRLF=0 CR=0  md5=faab390eaed6
op_kernel/radius_tiling.h         1562 B  IDENTICAL CRLF=0 CR=0  md5=1036a1500402
op_kernel/tiling_key_radius.h     3430 B  IDENTICAL CRLF=0 CR=0  md5=afada4ae46bf
op_host/radius.cpp               22801 B  IDENTICAL CRLF=0 CR=0  md5=3a9117f4cbec
四文件合计 345776 B (337.7 KB) < 390000 B
PRINTF 0/0 · getenv 0/0 · Muls<int32_t> 0/0 · Duplicate<int64_t> 0/0 · CAST_FLOOR 1/1 · Select( 0/0 · workspace!=0 0/0
新增行 43 条，unsigned->float 强转 0 条
noinline 本包 5 / 父包 5     SyncAll 本包 1 / 父包 1
锚点 constexpr int oM2 =1 · msk2 { =1 · CMPMODE::NE =1 · #ifdef V2142_SHIM =1
锚点 And(mw16, mw16, mw2_16, (int32_t)(w / 16)) =1 · ReinterpretCast<uint16_t> =4
And 调用 3 条，其中带 int32_t> / int16_t> 的 0 条
And 类型红线 And(mw[ =0 · (int32_t)nw) =0
旧链清除 -1.0e30f 4/5(−1) · Mins(tB,tB,1.0f 1/2(−1) · Muls(tB,tB,-1.0e30f 1/2(−1)
UB 断言 DD==2 峰 189440 ok / msk2 落点 188928 32B 对齐 ok
```

### §1 UB 台账（解析式重算）

```
DD=2  oPX=46080 oHT=144896 oHV=169472 oR3=172544 oRW=163328 oM2=188928 ubEnd=189440 余 3072 B (3.0 KiB)
DD=3  oPX=62496 oHT=112160 oHV=128544 oR3=131616 oRW=122400 oM2=181280 ubEnd=181792 余 10720 B (10.5 KiB)
```

### §2 判题拓扑 `bn=40` 稠密矩阵（**72 例**，B vs P 逐字节 + 变异体）

形状 `n ∈ {16384, 20000, 24000} × m ∈ {4096, 8192, 16384, 24000} × k ∈ {64, 128}`，`r = 0.13`，三条臂：

| 臂 | 形状 | 作用 | 结果 |
|---|---|---|---|
| `X-ign1` | `D=2 f32 ignSame=1` | **打新分支**（c4 类）；变异体必须见火 | **24/24 PASS，ok=40/40** |
| `Y-ign0` | `D=2 f32 ignSame=0` | 对照：新分支不许跑 | 24/24 PASS，变异体**零误火** |
| `Z-d3f16` | `D=3 f16 ignSame=0` | 对照：c5 类 | 24/24 PASS，变异体**零误火** |

```
bn=40 稠密矩阵：72 例，PASS 72 / FAIL 0；变异体在 X 臂 24/24 例见火
```

- 每例都校验 `ok = 40/40`（全核进 CSR，不许混核）、`unwritten0/1 = 0`、`viol = 0`、**`Σ(q1−q0) == m`**。
- **变异体 = `CMPMODE::NE → EQ`**（唯一 1 处）：掩码只剩自命中 ⇒ 只要新分支真执行就一定不一致。
  X 臂 24/24 见火 ⇒ **新分支在每一个 c4 类形状上真执行了**（这是 `bn=40` 门禁的插桩等价物）；
  Y/Z 臂 0 误火 ⇒ **新分支确实只对 `ignSame` 开**。

### §3 29 用例 × `bn ∈ {1,40}` 三向逐字节回归

```
29 用例 × 2 档（bn=1 / bn=40）= 58 次三向逐字节对拍：PASS 58 / FAIL 0
```

（三向 = 本包标量臂 A / 本包向量臂 B / **父包向量臂 P**；`A==B` 证本包自洽，`B==P` 证本包与父包**逐字节同**——因为另外七格到不了新代码。）

### 合计

```
RESULT: PASS（四文件身份 / 静态红线 / UB 台账 / bn=40 稠密矩阵 B==P + 变异体见火 / 29×2 三向）
```

---

## 5. 盲点与预登记反证

### 5.1 ⚠️ 最要紧的一条：`And<uint16_t>` 本机编不过也测不到

`build/research/2dtile/shim2dt.h` 与 `build/v2098_us4/shim2098.h` **都冻结、都没有位与原语**（`And/Or/Not/Xor` 一个都没有）。
所以本包的真机路径 `And(mw16, mw16, mw2_16, (int32_t)(w / 16))` 在本地是：

```cpp
#ifdef V2142_SHIM        // ← 只在 build/v2142_verify.py 生成的 TU 里定义
    for (uint32_t lw = 0; lw < (uint32_t)(w / 16); ++lw)
        mw16.SetValue(lw, (uint16_t)((uint32_t)mw16.GetValue(lw) & (uint32_t)mw2_16.GetValue(lw)));  // 逐字复刻 And 的语义
#else
    And(mw16, mw16, mw2_16, (int32_t)(w / 16));
#endif
```

⇒ **门禁只证了「掩码清位」这个语义，没有证 `And` 这条原语能不能上机。**

- **数据类型这一半已由官方文档定死**（§2.2b，`atlasascendc_api_07_0041.html` 逐字核过）：A2/A3 只保证 `uint16_t/int16_t`
  ⇒ 本包用 `uint16_t` 是文档给的唯一正解；剩下**未知的只是「这条原语在判题机上跑不跑」**，不是「类型对不对」。
- **`ReinterpretCast<uint16_t>` 这一步是编译证明的**：全仓 `ops/radius/*/op_kernel/radius.cpp` 里有 **37 个包**用过它，
  其中 **`v2102-c3-csr-unlock` / `v2114-c6-csr-true` / `v2115-us4-floor-break` / `v2135-us4-lowb-novs` / `v2138-us4-tbest` 等十余个带 sid**
  的包是判题 8/8 Pass 走过的 ⇒「`uint8_t` 掩码张量转 `uint16_t` 视图」本身不是风险点，只有 `And` 那一行是。
- 仓内先例只有一处：`ops/radius/v777-probe-and/op_kernel/radius.cpp:2053` 写过
  `And(u.hits, u.stride.ReinterpretCast<int32_t>(), …, 64)`，但该包**从未发炮**（`FACTS.md` 里没有它的条目）⇒ **`And` 无真机证据**。
  而且**那个先例本身就是反例**：它传的是 `int32_t`，按 §2.2b 在 A2 上会**静默算一半**、在训练/推理系列上编译报错 ⇒ 不能照抄。
- 反例风险：若 `And<uint16_t>` 在判题机 RE / `507015`，整条路不可用 ⇒ **回退 = 把 `#else` 分支换回旧 6 条链**
  （可一键回滚，改动自包含在一个 `if` 里）。
  **所以这一炮本身就是 `And<uint16_t>` 的探针**：`X` 臂若整格 RE，就同时得到了"`And` 不可用"的结论。

### 5.2 其它盲点（与父包同）

| 盲点 | 本包是否新增暴露 |
|---|---|
| shim 不实现「AICore 禁 `unsigned ↔ 浮点`」 | 否（新增 43 行已逐行扫过，0 处） |
| shim 不实现 32 B 写粒度 | 否（`CompareScalar` 落点 `(tq*as)/8` 与 `And` 长度 `w/8` 均 32 B 整数倍，§1 已解析验证） |
| shim 的 `And` 语义替身（`uint16` 逐字与）与真机是否等价 | **是**：门禁只证「掩码 &= (j≠qi)」这一层；`And` 本身的实现正确性本机无法证 |
| shim 无排序模型 | 否（没碰排序臂） |
| `tiling_key_*.h` 零校验 | 否（该文件逐字节未改） |
| `bn=1` 门禁对每核工作量零覆盖 | **已补**：§2 全跑 `bn=40` 并逐例报 `ok=40/40` + `Σnq == m` |

### 5.3 预登记反证（发炮后按此判定，不许事后解释）

1. **若 c4 ≥ 380 µs（涨幅 < 10 %）** ⇒ "删掉的宽 op 按均价计价"这个前提在本格不成立（它们其实是近乎免费的宽 op）
   ⇒ 后续所有"删 lane"立项必须改用「op 条数 × 固定价」而不是「lane × 均价」。
2. **若 c4 落在 277 µs 附近（1.5×）** ⇒ 均价口径成立，`§1.3` 那张 lane 表可以作为 c4/c5 后续所有预算的基准。
3. **若 c4 只快 10~15 %（≈360 µs）** ⇒ 落在 §3 那个 1.1× 下界附近 ⇒ 结论同 1，但不必推翻 lane 表（只是宽 op 便宜）。
4. **若 c4 落到 ~250–300 µs 但 c5/c6/c3 任一格变化 > 1 %** ⇒ 改动泄漏到 `ignSame == 0` 的格子
   （本机不可能，说明真机对 `u.msk2` 的落点/对齐另有规则）。
5. **若 X 臂 RE / `507015`** ⇒ `And<uint16_t>` 在判题机上不可用（见 5.1），本包作废但结论有价值。
6. **若 c4 变快而 `c4` 的 `unwritten`/`viol` 类契约指标异常** ⇒ 优先怀疑掩码越界
   （`(tq*as)/8` 与 `al`、`w/16` 与 `mskB/2` 的一致性）。

---

## 6. 下一步（按性价比排序，均未做）

1. **`as = al`**（去掉 `(al+255)&~255`，`al` 已是 64 的倍数 ⇒ 仍 32 B 对齐）：
   本格 `used` 直方图 `…448:21 512:10 576:90 640:104` ⇒ `as=768` 对 `640` 是 **20 % 填充浪费**、对 `704` 是 8 %。
   `w 3840 → nb·al`，`TbB = pcap/al` 重算 ⇒ 对**所有**宽 op 生效（不止 `ignSame`）。预估 −6 ~ −10 % `[UNVERIFIED]`。
   本包没做是因为它要同时动 `TbB`/`rowBo`/`w` 的分档，会把"唯一变量"变成两条 ⇒ **留作下一发**。
2. **阶段 6 并进阶段 5**（`build/c4_breakthrough/BLUEPRINT_439to250.md` §4-A：删 `pCN` + 2 次 `SyncAll`，≈ −90 cycle/查询 ≈ −6 %）。
3. **`al` 粒度**：已算死（§3.1 第 2 条），不要再立项。
4. 若要 2× 以上，只剩**换族**：把"每格 3 行合并池"改成"按 j 有序链表的游走"，或用 Cube 做距离矩阵——
   两者都要先解决 `188 KB UB` 与 `workspace = 0`。

---

## 7. 与已闭方向的关系

- 不是 `v2140-csr-stage4`（int64 打包 Stage 4 散列，已判负：c4 419.4 → 423.1 µs）。
- 不是"造表向量化"族（`Muls<int32_t>` / `int↔float Cast` / `ArithProgression` / `CreateVecIndex`，4/4 RE）。
- 不是"屏障数量"族（`PipeBarrier<PIPE_ALL>` → flags 只值 0.08）：本包虽然顺手少 3 道 `PIPE_V`，但那不是收益来源（≈3 cycle/查询）。
- 不是"写端 / 预填 / blockDim / 内核类型"族。
- **新的东西**：`ignore_same_index` 的实现域（距离域 → 掩码域）。八个用例里只有 c4 走这条路，此前从未被单独定价。
