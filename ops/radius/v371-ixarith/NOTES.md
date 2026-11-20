# v371-ixarith —— 第 160 炮：用 `ArithProgression<int32_t>` 造字节偏移表 `ix`

- **sid**：`6affc3c185ad43bbe0bc8499`（2026-11-20 11:51:29）
- **判题**：`Runtime Error`，**8 格全部无读数**（`1=Runtime Error, 2–8=Skipped`）
- **基线**：`v368-bxone`（第 158 炮，8/8 `Pass`，衍生均分 23.75）
- **唯一变量（相对 `v370-ixs` 的那半）**：把 `RadiusGridScan` 里**活着的**那张字节偏移表
  `ix[e] = e*(DD*4)` 的 2048 次标量 `SetValue` 换成一行
  `ArithProgression<int32_t>(ixi, (int32_t)0, (int32_t)(DD * 4), (int32_t)NB);`，
  与 `v370` 的 `CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB)` 合成一发（两张表一起摘）。

## §1 为什么当时觉得这一发稳

本仓 `refs/算子库_JSONL数据集` 里 `ArithProgression<T>` 有 78 处调用、9/9 语料调用**全部**用
`<int32_t>`，其中三处是**同一颗 910B、同一平台的字节偏移表 → `Gather`** 形态（电力赛 verbatim：
`ArithProgression<int32_t>(signedOffsets, 0, static_cast<int32_t>(pitch*sizeof(float)), rows); PipeBarrier<PIPE_V>(); Gather<float>(...)`），
官方 CANN 侧还有 `ArithProgression<int32_t>(inLocal[sortNum], 0, 1, totalLength);`。
另半边 `CreateVecIndex` 是**真机 8/8 Pass 过的活代码**（第 152 炮 `v355-mkword-novec`）。
⇒ 当时的判断是「AP 编译/跑通概率 ≈ 88%，且若它通，两张表在同一发里一起消失」。

## §2 结果与实际读数

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 状态 | Runtime Error | Skipped | Skipped | Skipped | Skipped | Skipped | Skipped | Skipped |
| µs | — | — | — | — | — | — | — | — |

首格即崩 ⇒ **拿不到任何时间读数**，这一发不产生任何速度数据点（纪律 §5 第 6 条）。

## §3 判下的一条（唯一一条，但是很贵）

> **`ArithProgression<int32_t>` 在本仓真机上不成立。**
> ⇒ 与第 157 炮（int32 `Muls` + `ReinterpretCast<int32_t>`）、第 159 炮（int↔float `Cast`）合起来，
> **「向量造 int32 索引表 / 字节偏移表」这条线三次全灭**，而且每次死的是**不同的 API**。
> ⇒ 规律已经很清楚：在本仓这套真机 + 编译器组合下，**int32 向量 ALU 族（`Muls` / `Cast` / `ArithProgression`）
> 一律不可用；活下来的只有「生成器」族的 `CreateVecIndex`**（第 152 炮唯一正面证据）。
> ⇒ **AGENTS ④「`ArithProgression` 无逐字签名 ⇒ 不许用」这条纪律是对的，我违反了它**。
> 「全 CANN 参考库 78/78 用 `<int32_t>`」这种**跨仓统计**不等于**本仓真机证据**——
> 本仓真机证据只有「`v355` 那一行 `CreateVecIndex` 8/8 Pass」。

## §4 连带订正：一项被引用过多次的成本模型是错的

`v371` 的注释里写的「两张表 = 7680(DD=3)/9728(DD=2) 次标量 `SetValue` ⇒ 33/41.5 µs」
**是第 146/147 炮 `ACL error 507035` 回退前的旧账**。现行代码是：

- `radius.cpp:941  enum { NB = 2048 };` ⇒ **每核两张表 = 2×2048 = 4096 次标量存**，
  比旧账小 1.9–2.4 倍。（3840/4864 只活在 L930–932 / L977–978 的**注释**里。）
- 两张表在 **L1070 / L1078 一次构造**，分块循环从 **L1126 附近的 `for (int64_t nbase = 0; ...)` 才开始**
  ⇒ 是**每核一次性**开销，**不是每块重建**。所以它只咬小格：
  c1(39.6 µs)/c7(34.4)/c8(12.7) 占 15–45%，而 c4(1571 µs) 只占 0.4%。
- 两张表**都是活的、两种 dtype 都读**：`ix` 被 L1121–1123 的 `Gather`（交错解包）消费，
  `ixs` 被 L1183 的 `GatherMask`（命中压实，第 153 炮官方同形态）消费。
  ⇒ **「fp32 不需要 `ix`、可以按 FP16 门控删掉」是错的口径**（`raw` 对 fp32 也是交错块，一样要 `Gather` 拆平面）。

## §5 后续（已按 §3 的规律收窄）

1. **`v370-ixs`（已建好、门禁 PASS、语法体检 rc=0）**：只保留 `CreateVecIndex` 那半
   ⇒ 摘掉 `ixs` 的 2048 次标量存，仍用第 152 炮真机证过的同一行。这是本局能拿的唯一一半。
2. `ix` 那半**暂无可用的替代**：`Muls`/`Cast`/`ArithProgression` 全灭，
   而元素级 `Add` 在本仓**只跑过 float**（`d2`/`tt`），int32 `Add` 一次都没上过真机 ⇒ 不再赌。
3. 记一笔**量化过的教训**：一次 RE 的代价不只是这一发，还有「8 格读数全丢」+
   「若它是首格崩，连后面几格的对照都拿不到」。
