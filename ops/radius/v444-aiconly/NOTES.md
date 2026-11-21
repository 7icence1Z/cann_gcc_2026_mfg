# v444-aiconly —— 只问一句：这台机器上，**AIC 的代码到底跑不跑**？

> 血统：`ops/radius/v441-mixprobe`（v441 = RE，v443 = RE，v442 = 8/8 Pass）。
> 本包 sid：**未发**（发完回填）。

## 1. 已有的三步台阶（全部是判题平台实测，不是推测）

| 包 | AIC 臂内容 | 台面 |
|---|---|---|
| `v442-mixonly` | **什么都不做**（`if (true) return;`，AIV 臂也不做） | **8/8 Pass** ⇒ MIX 形态本身通 |
| `v441-mixprobe` | Mmad + int8 Fixpipe + 自旋 | **Runtime Error** |
| `v443-probe2` | 同上但 **去自旋、去 volatile、workspace 放大到 1 MiB** | **Runtime Error**（自旋 / workspace 两条嫌疑排除） |

⇒ 崩的东西在 AIC 臂的**代码本身**：`DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` → `Fixpipe` 链里的某一个。

## 2. 本包的唯一变量：AIC 臂只剩两句 GM 标量写

`AicBody` 全文：

```cpp
if (GetBlockIdx() != 0) { return; }
__gm__ int32_t *wsI = reinterpret_cast<__gm__ int32_t *>(wsGm);
wsI[(kWsFlag >> 2) + 0] = 1;      // verdict
wsI[(kWsFlag >> 2) + 1] = kMagic; // magic 最后写
```

**连同 `GmToL1` / `L1ToL0A` / `L1ToL0B` 三个 helper 一起整段删除** —— AIC 目标文件里不许残留任何 cube 原语，
否则「AIC 不跑」这个结论会被 helper 的编译产物污染（本包只看运行时行为）。
`kTile/kKK` 常量保留（未使用，`constexpr` 不进目标文件）。

AIV 臂与 v443 相同：不再自旋，`Process()` 之后用 `GlobalTensor<int32_t>::GetValue` 直接读；读到就 Pass，读不到就写 `out[0] = -2` ⇒ WA。

## 3. 判读（三种，都有决定性）

| 台面 | 结论 |
|---|---|
| **8/8 Pass** | **AIC 的代码真的在这台机器上跑** ⇒ cube 线活着；下一发把 Mmad + `Fixpipe<float>` 加回来，逐级二分 |
| **Wrong Answer**（c1 起） | 探针跑完但读不到 magic ⇒ **AIC 的代码没有执行** ⇒ 即使 MIX 形态「合法」，AIC 侧也是空转 ⇒ **int8 三态 cube 主线（`build/research/cube3/DESIGN.md`）整条作废** |
| **Runtime Error** | AIC 侧连一句 GM 标量写都跑不了（更极端的同一结论）⇒ 同上作废 |

## 4. 预期增益

判定包。**它的价值是止损**：cube 线是本项目唯一还在的「成倍提速」候选，
如果 AIC 侧在这台机器上根本不执行，那么 `DESIGN.md` 的 3.4× 以及后续要写的整套 int8 三态内核
（工作量：约 400 行 + 三发以上调参炮）**全部不用做了**。

## 5. 台面结果

sid `6b0131cd85ad43bbe03c2c2f`：**Runtime Error**。AIC 臂只剩 2 句 `__gm__` 标量写仍 RE
⇒ 「AIC 侧标量 GM 访问」是当时最省事的解释，但它与 v448 一起把解释空间压到
「AIC 臂只要有活就崩」或「我们搭的 L1/L0 暂存与框架预留冲突」两支。
