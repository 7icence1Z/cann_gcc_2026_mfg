# 造表这条线：两个方向全部关闭（有真机证据）

> 2026-11-20 17:00 立。这份文件是为了**防止第 N 次重开这条线**。
> 一句话：`RadiusGridScan` 的 `ix` / `ixs` 两张索引表，**既不能免掉，也不能向量化造**，只能标量建。
> 标量建的成本 ≈ **5 ns/项**，`2 × ntab` 项，`ntab = min(n, 2048)` ⇒ **n=1024 时 10.3 µs、n=2048 时 16.7~19.1 µs**。
> 这笔钱在 c1/c3/c4/c5/c7/c8 上都要付一次（每核）。

## 0. 为什么必须写成文件

`AGENTS.md` 已 77 547 B，注入时被截断到 65 243 B，尾部的负结论**读不到**。
这条又是最容易被人（包括我自己）重新想起来的：每次看到 c1 = 22.34 µs，第一反应都是"把 10.3 µs 的表干掉"。
**已经有两个 agent 各花半天重开过。别再开。**

## 1. 方向 A：免表（用 `NRC_GM_PLANE=1` 的 4 B 块 DMA 跨步拆平面替代 `Gather`）

**结论：技术上可行、逐字节正确，但慢 2~3 倍。永久关闭。**

`detable` 2026-11-20 16:32 真机实测（`v380-notab`，`NRC_GM_PLANE 0→1`，**全仓第一次让这一支过真机编译器**）：

| 项 | 读数 |
|---|---|
| 编译 / 安装 | `BUILD_RC=0` / `INSTALL_RC=0` |
| OUTBIN vs `v373` | `D=3 n=1024` 同 `4128ee64`、`D=3 n=16385` 同 `0d9c7f06`、`D=2 n=16385` 同 `d42bb85f`（每档 5 轮） |
| **`n=1024 D=3`** | A **30.36** → B **105.94 µs**（**0.29×**） |
| **`n=16385 D=3`** | A 39.9 → B **97.3 µs**（**0.41×**） |
| **`n=16385 D=2`** | A 39.7 → B **49.3 µs**（**0.81×**） |

**经济账（可永久引用）**：4 B 块的跨步 `DataCopyPad` ≈ **5~11 ns/点/平面**；
`ix` 表 ≈ **5 ns/项，且一次建表管 `DD` 个平面**
⇒ **`DD=3` 时免表贵 3 倍、`DD=2` 贵 2 倍。**
⇒ **造表不可能被"少搬一次"打败，只能被"更便宜的写表"打败。**

## 2. 方向 B：向量化造表（把 `ntab` 次标量 `SetValue` 换成一条向量原语）

**结论：那个位置本身有毒，与用什么 API 无关。5 发 0 胜，永久关闭。**

| 炮 | 原语 | 管道 | 定序 | 结果 |
|---|---|---|---|---|
| 157 `v365-vtab` | int32 `Muls` | V | 无 barrier | **RE** |
| 159 | `Cast` 链 | V | 无 barrier | **RE** |
| 160 | `ArithProgression<int32_t>` | V | 无 barrier | **RE** |
| **163 `v374-vecidx`** | **`CreateVecIndex<int32_t>`** | **S** | **两道 `PIPE_ALL`** | **RE**（case 1，8 格无时间） |
| — `v375-ixarith2` | `ArithProgression` | — | 两道 `PIPE_ALL` | **不发**（预期已知是 RE） |

⇒ 四个 API、**两条管道**、两种定序写法，全崩在同一格。
第 163 炮的包已经把「API 走 S 管（`__in_pipe__(S) __out_pipe__(V)`）、**顺序干净**（`ix` 标量循环 → `PIPE_ALL` → `CreateVecIndex(ixs)` → `PIPE_ALL`）、**容量可证不越界**（`ceil(ntab/8)*8 ≤ NB`）」
三条全保证了，还是 case 1 崩。
⇒ 剩下的唯一解释：**`RadiusGridScan` 顶层那句造表所在的 UB 槽位本身**。
⇒ 「造表位置有罪」这条从「V 管道有毒」升级为**对 S 管道同样成立**。

## 3. 顺带定死：`ix` 与 `ixs` 不能合并

- `ix`（`uint32`，`e*(DD*4)`）= **字节/地址**偏移，消费者是 `Gather(c0/c1/c2, raw, ix, 0u/4u/8u, nvu)`（L1129/1130/1131）。
  厂商实现 `dav_c220/.../kernel_operator_vec_gather_impl.h:64` `offsetAddr = (uint64_t)srcLocal + srcBaseOffset` → `vgather`；
  `dav_3510:104-107` 注释 `// convert addr offset into B32 element index: divide by 4` → `ShiftRights(indexReg,offsetReg,2,…)`。
- `ixs`（`int32`，恒等 `e`）= **元素号**，唯一消费者 `GatherMask(sel, ixs, mk8…, true, nvu, {1,1,0,0}, selv)`（L1178）。
- 两者差一个常数 `DD*4`，**语义域不同 ⇒ 不可合并**。
- `ixs` 是恒等表，理论上可用常量张量代替 —— 但 `GatherMask` 的 `src1Pattern` 必须是一个真张量，且**没有**「按元素号取、内部乘 sizeof」的 `Gather` 变体
  （`grep -rn 'GatherOffsetParams|OffsetParams' $AH/asc/include` ⇒ **零命中**；三个 `Gather` 重载全是 `(dst, src, srcOffset<uint32_t>, srcBaseOffset, …)`，注释只写 "base address of src" 不写单位）。

## 4. 于是 c1/c7 的账目（**这是现在唯一正确的口径**）

```
c1 = 22.340 µs = 入口(≈10.2, min 口径) + 造表(10.3, 不可动) + 真活(≈1.8)
                     ↑                        ↑                     ↑
              框架侧，唯一可动的           永久           量级可忽略
```
- `c5-research` 真机 `ret0`（进 `RadiusGridScan` 即 return）在 `m=75` 档：`BlockDim=40` 的 **min = 10.23**、`BlockDim=20` 的 **min = 4.50**。
- `10.23 + 10.3 + 1.8 = 22.3` **精确闭合** c1 的 22.340。
- ⇒ **c1/c7 能打的只剩"入口"那 10.2 µs，而它在 `20→40` 核之间有一个 ~5.7 µs 的台阶。**
- ⚠️ 但 40→20 会让每核查询数翻倍，真活从 1.8 → 3.6 ⇒ 净约 **−3.9 µs（−17%）**。
  **这是推定值，必须用完整内核 A/B 裁决**（`m=75 K=32 n=1025 D=3 fp32`，`blockDim 40 vs 20`，`op_kernel` 逐字节不动）。

## 5. 引用纪律

- 说「造表 10.3 µs」时必须同时说 `n`（n=1024 ⇒ 10.3 / n=2048 ⇒ 16.7~19.1），**它是 `min(n,2048)` 的函数**。
- `c5-research` 早期报的「+16.7 µs @ n=2048」与 `detable` 后来的「两张表 18.9 µs @ n=2048」是**同一件事的两个测法**，不要再当成两个独立证据去叠加。
- **入口读数用 `min` 不用 `median`**：同一二进制 5 轮极差可达 9.1 µs，`median` 被噪声污染；只有 `min` 能与 c1 的 22.340 闭合。
