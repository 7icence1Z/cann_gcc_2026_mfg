# Ascend Champion 2 — 自定义算子开源代码

本项目是**昇腾算子开发挑战赛第二届年度冠军赛 · 挑战性能命题**中，**西安交通大学 "宇宙不怎么闪烁"** 队伍的开源代码。

> **赛时榜单成绩**：`isnan` 第三，`erfinv` 第二，**最终总排名第一**。

---

## 目录结构

```
├── Erfinv_zip/          # 逆误差函数 erfinv
│   ├── op_host/         # Tiling 与算子注册
│   └── op_kernel/       # Kernel 实现
├── IsNan_zip/           # 判 NaN 算子 isnan
│   ├── op_host/         # Tiling 与算子注册
│   └── op_kernel/       # Kernel 实现
└── README.md
```

---

## 技术说明

### Tiling 侧

两题 tiling 侧代码均与本队过往提交模板相同，主要完成以下工作：

- **对齐分块**：以 1024 B 为最小对齐粒度，将总数据量按数据类型切分为 `block`，确保 Vector 指令高效访问。
- **UB 分块（Tile）**：根据可用 UB 大小（扣除预留）与 Kernel 侧每个元素的实际 UB 占用，计算单核内一次可处理的 `tileLength`。
- **多核调度**：获取 AIV 核数，按总 block 数均分给各核，尾核额外分配剩余 block。

### Kernel 侧算法

#### 1. Erfinv（逆误差函数）

Erfinv 无原生硬件指令，采用 **分段 Horner 多项式逼近** 实现，并针对不同精度做了差异化处理：

- **通用逼近路径**：计算 `w = -log(1 - x²)`，随后在 `w ≤ 5` 与 `w > 5` 两个区间分别使用 9 阶 Horner 多项式逼近，通过 `CompareScalar` + `Select` 做无分支选择，最后乘以 `x` 恢复符号。
- **`float` 专用路径**：计算 `w = -log(1 - x²)` 后平移 `w = w - 8.0`，再用 10 阶多项式直接逼近，**不做区间分支**，减少判断开销。
- **`half` 专用路径**：使用 5 阶低阶多项式，**无分支、无 sqrt**，降低 half 精度下的计算量与误差放大。
- **`bfloat16`**：先将输入 `Cast` 到 `float`，走 `float` 路径计算后再 `Cast` 回 `bfloat16`，保证数值稳定性。

Kernel 侧使用 **双缓冲**（`inQueue` / `outQueue` 深度为 2）隐藏搬运延迟，并通过 `PipeBarrier<PIPE_V>()` 保证 Vector 指令顺序执行。

#### 2. IsNan

利用 **NaN 的唯一特性——`NaN != NaN`**：

1. `Compare(mask, x, x, CMPMODE::EQ)`：非 NaN 时 `x == x` 为真（mask = 1），NaN 时为假（mask = 0）。
2. `Select(tmp, mask, 0, 1, VSEL_TENSOR_SCALAR_MODE)`：非 NaN 输出 0，NaN 输出 1。
3. `Cast` 到 `uint8_t`（`DT_BOOL`）输出。

- **FP16 / FP32**：直接执行上述三步。
- **BF16**：先 `Cast` 到 `float` 再执行 `Compare`，后续流程相同。

Kernel 侧当前采用 **单缓冲 + 硬事件同步**（`SetFlag/WaitFlag`）的流水线方式；大数据量（>10 M）时，Kernel 内部将 40 核映射为 20 核使用，试图降低总线竞争。

---

## 优化提示

**`isnan` 仍有很大吞吐优化空间**。赛时本队在该题上仅获得第三，主要受限于单缓冲流水线未能充分隐藏搬运延迟，且核数调度策略较为保守。若希望进一步提升性能，建议参考以下队伍的代码：

- **队伍 124**
- **队伍 "看不到我"**

---

## 环境

- 框架：CANN AscendC
- 支持芯片：`ascend310b`（Erfinv）、`ascend910b`（Erfinv / IsNan）
- 支持数据类型：FP16 / FP32 / BF16
