# Radius 近 tbest 独立候选：Bitset Epilogue

本文件只依据 `FACTS.md` 与用户给出的 tbest 目标编写。它不复用 query-tile、空间重排、NB 调参或写端预填路线，也不声称已经编译、上机或提交。

## 目标读数

按 case1–8，目标为：

`5.13 µs, 4.53 µs, 32.37 µs, 91.61 µs, 67.68 µs, 38.86 µs, 5.20 µs, 4.66 µs`

基线事实：现有最优包的主要差距集中在四个 µs 格与多批/seg 结构；当前实现的一个明确成本是：压实命中掩码后，每个查询都发生一次 V→S 计数回读，再逐命中取下标。

## 我自己的唯一假设

**把命中先保存为“扫描块基址 + lane 位图”，把索引物化推迟到查询结束。**

这不是把更多查询并行化，而是改变单个查询内部的命中表示：

- 扫描块和候选顺序不变；
- 不改变 `d2` 的 float32 计算；
- 不改变 first-K 语义；
- 不做空间索引；
- 不增加 workspace；
- 只在 `K < 64` 的路径试用，`K >= 64` 继续走原路径，避免 UB 预算膨胀。

## 数据结构

对一个查询维护一个小型环形记录区，每条记录只有：

```text
(block_base: int32, hit_bits: uint32)
```

`hit_bits` 的 bit `lane` 表示扫描块内的 `block_base + lane` 命中。块按升序追加，位图按 LSB-first 解释。记录区只保存尚未达到 K 的前缀；一旦前缀命中数达到 K，后续块不再追加。

`ignore_same_index` 在写入位图前清除对应 bit。这样不会把自索引混入计数，也不需要在输出阶段重新判断它。

## 扫描伪代码

```text
count = 0
for block_base = 0; block_base < N && count < K; block_base += LANES:
    bits = compare_d2_le_r2(block_base)       // float32 d2, inclusive <=
    if ignore_same_index and i in this block:
        bits &= ~(1u << (i - block_base))
    keep = min(popcount(bits), K - count)
    if keep != 0:
        append(block_base, bits)               // preserve scan order
        count += keep
```

这里的 `popcount` 只用于决定是否达到 K，不把命中位逐个搬回标量索引。若硬件原语无法直接返回 popcount，则只允许使用已经在 FACTS.md 中验证过的标量位计数方式；不得引入未经验证的新 API。

## 延迟物化

扫描结束后，按记录顺序解码位图：

```text
slot = 0
for record in records:
    bits = record.hit_bits
    while bits != 0 and slot < K:
        lane = ctz(bits)                        // LSB-first
        out[0, i*K + slot] = i
        out[1, i*K + slot] = record.block_base + lane
        bits &= bits - 1
        slot += 1
while slot < K:
    out[0, i*K + slot] = -1
    out[1, i*K + slot] = -1
    slot += 1
```

若 `ctz` 不可直接使用，就用已验证的 LSB-first 掩码读取路径；排序不能改成最近邻排序，不能按位图的物理布局重排块。

## 为什么这条路与现有路线不同

- query-tile 改的是查询维并行度；这里仍是“一查询一状态”，只改变命中状态的表示和物化时机。
- 空间索引改变候选集合；这里仍扫描全部候选点，不依赖点的空间分布。
- 写端预填改变落盘方式；这里只推迟索引生成，输出布局与尾槽写法保持不变。
- NB 调参改变块大小；这里不改块大小，只缓存块级命中位。

## 预期收益与风险（均为未验证）

预期收益：减少“每块压实 → 每查询 V→S → 逐命中取下标”的中间搬运，尤其针对 `K < 64` 的 µs 格。预期只有在这些格的 V→S/压实确实占主要时间时才成立。

主要风险：

1. `popcount`/位扫描的标量成本可能抵消收益；
2. 记录区数量随命中密度增长，可能触碰 UB 预算；
3. `ignore_same_index`、尾槽和 first-K 的边界容易出错；
4. 判题机稀疏输入与稠密本机 fixture 的表现可能相反。

## 验收门槛

1. 语义必须覆盖 fp32/fp16、D=2/D=3、`r=0`、全命中、全不中、`ignore_same_index`、多批和越界查询；索引逐位一致。
2. `r ∈ {0.1, 0.126, 2.0}` 三档都测；不能只用稠密档。
3. 只比较同机 A/B 的逐格 µs；任何低于重复性噪声的变化不当作收益。
4. 只有在至少一个 µs 格出现可重复下降、且没有牺牲其他格时，才继续考虑平台验证。
5. 任何 Runtime Error、precision < 1.0、UB 超预算或输出顺序变化都直接否决。

## 结论

这是一个可独立证伪的单变量实验：**命中位图延迟物化**。它的成功条件是减少每查询 V→S，而不是依赖更多并行度或更少候选点；失败时也能明确归因于位图管理、位扫描或 UB 容量中的某一项。
