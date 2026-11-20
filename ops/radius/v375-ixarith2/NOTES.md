# v375-ixarith2 —— **未发，已冻结**（原计划为第 164 炮）

> **本包不发。** 理由见下面 §0：它和第 163 炮动的是同一个位置，而那个位置现在有 5 发 0 胜的账单。
> 保留此包是因为它的代码形态（`ArithProgression` + 已修定序）一旦真机定位成功，是最省的一发候选。

## §0 为什么冻结

第 163 炮 `v374-vecidx`（`CreateVecIndex`，**S 管**、定序干净、容量可证不越界）在 **case 1 判 `Runtime Error`**。
把造表线的五发并列：

| 炮 | 原语 | 管道 | 定序 | 结果 |
|---|---|---|---|---|
| 157 | int32 `Muls` | V | 无 barrier（V 写后紧接 S 写） | RE |
| 159 | `Cast` 链 | V | 无 barrier | RE |
| 160 | `ArithProgression<int32_t>` | V | 无 barrier | RE |
| 163 | `CreateVecIndex<int32_t>` | **S** | **两道 `PipeBarrier<PIPE_ALL>`** | **RE** |
| — | 本包 | `ArithProgression` | 两道 `PipeBarrier<PIPE_ALL>` | **不发** |

四个 API、两条管道、两种定序写法，全崩同一格 ⇒ 变量既不是 API 也不是管道也不是定序，
**剩下的只可能是「`RadiusGridScan` 顶层序言」这个位置**。本包动的正是那个位置，
所以它**预期结果已经知道是 RE**，发它就是白烧一发额度。按纪律「宁可空过窗口，也不发已知会负的机制」冻结。

## §1 本包改了什么（唯一变量）

`ops/radius/v375-ixarith2/op_kernel/radius.cpp` 里，把 `RadiusGridScan` 顶层序言的字节偏移表标量循环

```cpp
#if !NRC_GM_PLANE
    for (uint32_t e = 0; e < ntab; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
#endif
```

换成

```cpp
#if !NRC_GM_PLANE
    LocalTensor<int32_t> ixi(TPosition::VECCALC, oIXB, (uint32_t)NB);   // ix 的 int32 同址视图
    ArithProgression<int32_t>(ixi, (int32_t)0, (int32_t)(DD * 4), (int32_t)ntab);
#endif
```

其余一切与第 163 炮逐字相同。

## §2 真机编译已证（这条是净赚的，与冻结无关）

**`ArithProgression<int32_t>` 在 `dav-c220-vec` 上编译通过**（bisheng，CANN 9.2.1，910B3 容器，
`rc=0`，obj 35896 B）。⇒ 撤销第 163 炮 NOTES §4 里那句
「`ArithProgression` 的真身只有 `arithprogression_3510_impl.h` ⇒ 在 c220 上很可能根本不存在」——
**它编得过，所以第 160 炮的 RE 不是「API 不存在」，是运行期。**

## §3 本地门禁（已过，虽然不发）

- `python -B build\_syn_new.py` ⇒ `rc=0`，`core=64935 B`，`tu=93366 B`，error 行 0
- `python -B build\_suite_vec.py v375-ixarith2` ⇒ **PASS 23/23**（23 用例 × 2 列逐字节相同）
  ⇒ 语义等价成立；`_suite_vec.py` 的 shim 有 `ArithProgression` 真语义实现（`shim2dt.h` L439）

## §4 体积

| 项 | 值 |
|---|---|
| `op_kernel/radius.cpp` | 102769 B（v374 是 100674 B，+2095 B，其中约 1.5 KB 是注释） |
| LF | 1646 |
| md5 | `B2E0B7F2B15137C0D21E0117538A7E94` |

## §5 解冻条件

以下任一条成立才解冻并重跑门禁：

1. 在 910B3 真机上**复现**了顶层序言的 RE，并定位到具体机制（对齐 / UB 槽位冲突 / 寄存器初始化顺序）；
2. 找到了**已被真机证明可用的等价位置**（例如把造表挪进分块循环、或用本仓现存活调用形态），
   此时应改的是「位置」而不是「原语」，本包需相应改写；
3. `devlab-harness` 的真机计时闭环跑通，能在同一 shape 上直接测出本包与基线的 µs 差。

## §6 归因纪律

本包**不发**，所以它**没有 sid，也不许出现在 `build/shotlog.tsv` 里**。
`build/shots_verify.py` 靠「包内 NOTES 里的 24 位十六进制」认炮 ⇒ 本文件**刻意不写任何 24 位 hex**。
