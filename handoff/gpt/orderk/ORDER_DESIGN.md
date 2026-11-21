# radius 排序层：从 ~470 个命中下标取出 j 最小的 64 个（升序）

**结论先说：在本仓「已被真机证明可用」的原语集内 —— `不可做`。** 最省的完整实现实测 **3053 cyc/query**（tariff A）
/ **3607**（tariff B），预算是 **150** ⇒ 超 **20.4× / 24.0×**。崩的不是向量回路，是**发射端的标量墙**。
即便白送三个"从未上过真机"的原语，下界仍是 **270–480 cyc**（1.8–3.2×）。唯一活路在 §5。

> 口径：本文件所有 µs/cyc 标 `[UNVERIFIED]`（本机无 NPU、未发炮）。op 计数是**从 shim 计数器数出来的**
> （`probe/order_probe.cpp`，`rc=0`），cyc 是两个 tariff 的折算，不是实测。

## 0. 预算怎么来的

`tbest(c4) = 103.879 µs`（官方实时）`[UNVERIFIED]`；`m = 26000` 条查询、40 AIV、1.803 GHz
⇒ 每核 650 条 ⇒ `103.879 µs × 1.803 GHz / 650 = 288 cyc/query`。距离判定 + 扫描 + 写端要占一半
⇒ **排序层 ≤ 150 cyc/query**，含向量回路、标量、DMA 全部。

## 1. 方案 A（只用已证原语）：SE-64 = Select + Emit

**输入**（由索引/距离侧交付）：`HIT[0..M)`，`M ≈ 470`，元素 = 整数 `j ∈ [0, 26000)`，**互不相同**，
同一块 UB 内存给两个视图：`fp32`（值 = j，给 `CompareScalar`）/ `int32`（位模式，给 `GatherMask`）。
压实只搬 32 bit 位模式、与类型无关 ⇒ **不需要 int32/fp32 两份，也不存在 int↔float 的 `Cast`**（只有 fp16↔fp32）。

**阶段 A（选：二分第 64 小，活集按 2 的幂收缩，向量 + 免费计数）**

```text
a = 0; lo = 0; hi = n                       // 不变式 #{j<lo} < K <= #{j<hi}，a = #{j<lo}
while (hi - lo > 1 && m > 0):
    T    = (lo + hi) / 2
    need = K - a                            // ★相对目标，不是全局 K
    for c in 0 .. ceil(m/64)-1:             // 64 lane/chunk
        CompareScalar(mask, LIVE_f[c*64..], T, LT, cal)      // 1 op
        GatherMask(KEEP_i[got..], LIVE_i[c*64..], mask, 1, cal, rsvd)  // 1 op，rsvd = 选中数
        cntLow += rsvd                      // ★计数免费，不用第二趟
    if (cntLow >= need): hi = T; keep = cntLow      // 低半边已是下一轮活集
    else:  ACC += 低半边; a += cntLow; lo = T         // 低半边整批属于答案，别扔
           for c ...: CompareScalar(GE); GatherMask  // 高半边 → KEEP（NOT 不可用，靠第二次比较）
    LIVE = KEEP; m = keep
```

**阶段 B（发：位图散射 + 位扫，纯标量，零向量 op）**

```text
BM[0..406] = 0                              // 1 vecOp（fp32 Mul 清零，已证）
for i in 0..(m+a): j = LIVE.GetValue(i); BM[j>>5] |= 1 << (j&31)   // 标量：Get/Get/Set
w = 0; while (out < 64): word = BM.GetValue(w); while (word): out++ = w*32 + ctz(word); word &= word-1
```

lane 数：A 阶段 **64 lane/chunk**、每 chunk **2 op**（A 阶段无标量）；B 阶段**无 lane**，纯标量。

## 2. cyc 账（`probe/order_probe.cpp` 实测计数，c4 形状 M=456，对拍 OK）

| 项 | 实测 op 数 | tariff A (2.2 cyc/op) | tariff B (10 cyc/op) |
|---|---|---|---|
| A 选：`CompareScalar`+`GatherMask` | **70 vecOp** | 154 | 700 |
| B 发：位图清零 | 1 vecOp | 2 | 10 |
| B 发：标量散射 64 点 × 3 访存 | 192 次 | 1670 | 1670 |
| B 发：位扫 + 写 64 槽 | 141 次 | 1227 | 1227 |
| **合计** | 71 vecOp + 333 标量 | **3053** | **3607** |
| 预算 | | 150 | 150 |
| **超支** | | **20.4×** | **24.0×** |

tariff：A = UB 有效带宽 232 B/cyc（`build/devlab/notes/F16_THROUGHPUT.md` 实测）⇒ 64-lane 二元 op ≈ 2.2 cyc；
B = 0.156 cyc/元素 roofline ⇒ 64-lane op ≈ 10 cyc。负值一律按 B 报。标量单价 8.7 cyc
（`GetValue/SetValue` 实测 4.85 ns ≈ 8.7–9.4 cyc，AGENTS §状态）。

**哪一项崩（决定性，不依赖 tariff）**：`64 输出槽 × 最少 1 次标量 UB 访存 × 8.7 cyc = 557 cyc`。
557 > 150 **是下界，不是估计** —— 要把 64 个 `j` 变成 64 个升序排好的 `int64` 对并落到 GM，
本原语集里没有"掩码 → lane"的转换（无 `Select`、无位→`Cast`、无逐 lane 前缀和），
所以"哪一个输出槽 = 哪一个 j"只能由标量逐项决定。**这一项单独就已 3.7× 超支。**

补充两条同向证据（都与 tariff 无关）：

- 阶段 A **自身的 154 cyc（tariff A）已经吃掉 150 的全部预算**，而它还没排序 —— 它只是"选出集合"。
- 全案核算：`650 q/core × 64 输出 × 8.7 cyc = 362 kcyc = 200 µs/core` ⇒ **光"每输出一次标量触碰"就是
  tbest 整案 103.879 µs 的 1.9 倍**。⇒ 任何"每输出 ≥1 次标量"的方案对整案都必死，不只是排序层。

## 3. 方案 B（假想：白送 3 个未上真机的原语）—— 仍然超

若 `Min/Max`（双张量逐元素）、`Compare`（双张量）、`Gather`（当逐 lane 洗牌用）都可用，
则 64 元 bitonic 可选最小 64：`Gather`(按常偏移表洗牌) + `Min` + `Max` + 再 `Gather` 合流 ≈ **5 op/级**，
对 128 元做 21 级 ≈ 105 op，加阶段 A 的 70 op ⇒ **175 op ≈ 385 cyc(A) / 1750 cyc(B)**。
其中 `Gather` 的 `srcBaseAddr/srcOffset` 是**字节域**（本仓已验形态），洗牌表要每查询迭代 → +2 DMA。
⇒ **1.8×(A) / 11.7×(B)，仍判 `不可做`。** 除非把 `Min/Max` 换成"3 op/级"的更省融合，最好也就 270 cyc。
（这条只是把"你可能是嫌原语少"这条路堵掉，不是推荐。）

## 4. 索引侧要提供什么，以及它的价

**必须提供（硬约束，都有真机出处）**

1. **`int32_t` 张量**：`Gather/GatherMask` 的落点/源只能是 int32_t（第 146 炮；uint32_t/unsigned 在 AICore 上禁止）
   ⇒ 题面的 `uint32` 候选表**直接用会 RE**。
2. **同一批值还要能当 fp32 用**：`CompareScalar` 只吃 fp32 ⇒ 用**同址双视图**（`ReinterpretCast`）即可，
   **不必**双份拷贝、**不必** int→float `Cast`（不存在）。
3. **j 互不相同且 `< 2^24`**：前者保证 `{j<T}` 恰 64 个；后者保证 fp32 精确表示整数。
4. **命中表连续、64 对齐**，长度已知（`GatherMask` 按 64 lane chunk 走，尾部 chunk 要 `calCount` 收缩）。

**代价**

- 命中表 456 × 4 B = **1.8 KB/query** ⇒ 650 q × 1.8 KB = 1.2 MB/core，DMA ≈ 8 cyc/query。
- 若索引侧改用"每格 3.25 KB 位图"：8 格 = **26 KB/query** ⇒ ~112 cyc/query DMA（占预算 75%），
  且 650 × 26 KB = 16.9 MB/core ⇒ **位图路线在内存上先死，不是算法上死。**

## 5. 判决与唯一活路

**`不可做`**（依据 §2 的 3053 cyc 实测账 + §2 的 557 cyc 与 tariff 无关的下界）。

**唯一活路：把"排序"变成"索引侧按 j 顺序交付"的构造性零成本。**
本原语集里唯一"天然保序"的变换是**滤波**（压缩/`GatherMask` 保源序）。所以必须让输入本身已按 j 升序：

- 每格候选**内部按 j 升序**（题面选项 B），且跨格交付时已按 j 归并 ⇒ 排序层退化成
  `1 × CompareScalar + 1 × GatherMask`（`ceil(M/64)=8` chunk × 2 op = **16 op ≈ 35–160 cyc**）⇒ 这才进预算。
- 但"跨格按 j 归并"= k-way merge = 排序问题本身（无 `Min/Max` 选路、无前缀和）⇒ **代价必须由索引侧
  在平移/重建阶段一次性付掉**（例如索引按 j 主序重建，查询面用 3×3 格掩码滤波）。
- 这是**索引侧的设计题目**，排序层无法自造；`~600 候选 + 64 选 + 升序 + ≤150 cyc` 在已证原语下是**空集**。

## 6. 最小语义 TU（已建、已跑）

`probe/order_probe.cpp`（321 行，只含已证原语；`CompareScalar`/`GatherMask`/`Mul`/`Set/GetValue`）：

- 造 c4 形状：`n=26000` 均匀、`16×16` 格、`r=0.0758` ⇒ 过距离前 869 候选、**命中表 M=456**（真 c4 ≈ 470）、`K=64`。
- 命中表按格号顺序（9 段，每段内部 j 升序 = **选项 B** 的真形态），与题面"~600 乱序候选"同难度。
- 与"朴素 `std::sort` 取前 64" **逐元素对拍：`set=OK`、`sorted=OK`、`rc=0`**。
- 打印 shim 计数器（`g_n_vec/g_n_get/g_n_set`）与两档 cyc ⇒ §2 的表。
- 编译：`g++ -O2 -std=c++17 order_probe.cpp -o order_probe.exe -I ../../../../build/research/2dtile`
  （`bisheng`/真机未跑，本机只有 MinGW g++ 15.2.0；**这不构成真机证据**）。

**它证不了什么**：不证真机可用（本仓已有三次"双门全绿仍 RE/WA"）、不证 cyc（tariff 是折算）、
不证 `GatherMask<float>` 可用 —— shim 的 `static_assert` 直接拒 `GatherMask<float>`，本 TU 因此改成
"同址 int32/fp32 双视图"，这一改是否需要真机形态确认，见 §4.2。

**过程中顺带钉死的两条**（对其它队有用）：① 第 146 炮的类型限制**可以绕**——压实搬 32 bit 位模式，
与类型无关，`ReinterpretCast` 双视图即可，不必付双份 DMA；② 二分选第 K 小必须用**相对目标** `need = K - a`，
用全局 `K` 会让活集累加出 93 个（本 TU 第一版就是这么错的，已修并在文档留痕）。

**边界自检**：`python -B handoff/gpt/tools/check_scope.py --check` ⇒ `RESULT: FAIL`，原因**全部是既有的**：
`HEAD c117274e0f -> b4f81a7f7e`、`build/cell_diff/out00..11.txt` 等在允许区外、`handoff/ours/.../work/_out/` 的 WARN。
本任务只新增 `handoff/gpt/orderk/**` 三个文件（本文件 + `probe/order_probe.cpp` + `probe/_patch.py`），**未 git、未碰真机、未发炮**。
