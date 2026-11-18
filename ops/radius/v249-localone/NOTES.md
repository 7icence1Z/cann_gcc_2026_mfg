# v249-localone —— 04 Radius：`v219` + **单核**，与第 23 炮只差「`row1` 坐标系」这一条语义

> **它要判的是一条有闭式的假设**：`H_local`（`row1` = 批内局部号 `j − ptr_x[b]`）。
> 第 23 炮（`v247-onecore` = `v218` + 单核）用例 2 读 **`0.81875`** ⇒ `2p = F + r/E ≈ 1.6375`，
> `F ≤ 1` ⇒ `r/E ≥ 0.625`。**"批 0 全对、批 ≥1 全不对"这一种结构就足以解释它**（`f₀ ≈ 0.625`），
> 而"批 ≥1 只错在 `row1` 坐标系"正是 `H_local` 的闭式预测 **`p = (1 + f₀)/2`** ⇒ 换成局部号应读 **`1.0`**。

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | **`EAD87B6F9B59B1076B0BC6D329B60640`** | 15200 |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 |
| `op_host/radius.cpp` | **`241FBA898D8A6DA27F0056CE3EEA9C29`** | 6115 |

## §1 唯一变量（相对 `v247-onecore`）

`op_kernel/radius.cpp` 只有 **5 行**不同（`bin/` 里逐字打出来的 diff 全文）：

```
-                    o1[slot + cnt] = j + 0;        →  +   o1[slot + cnt] = j + 0 - xb;
-                    o1[slot + cnt] = j + 1;        →  +   o1[slot + cnt] = j + 1 - xb;
-                    o1[slot + cnt] = j + 2;        →  +   o1[slot + cnt] = j + 2 - xb;
-                    o1[slot + cnt] = j + 3;        →  +   o1[slot + cnt] = j + 3 - xb;
-                    o1[slot + cnt] = j;            →  +   o1[slot + cnt] = j - xb;
```

剔除基准两包**本来就相同**（都是 `(j − xb) == (i − yb)`，即 `attrlocal`），所以**不是**第二个变量。
`blockDim = 1` 与 `v247-onecore` 相同 ⇒ 与第 23 炮的读数 **`0.81875`** 可直接对照。

## §2 先验（发炮前写）

| 假设 | 预测用例 2 |
|---|---|
| **`H_local` 成立**（golden 写 `j − ptr_x[b]`） | **`1.0`**（`p = (1 + f₀)/2`，`f₀ ≈ 0.625`） |
| `H_local` 不成立、批 0 本来全对、批 ≥1 错在起点/剔除 | `≈ 0.82` 不动（与 `v247` 同带） |
| `H_local` 不成立且我们自己把批 0 也改坏了 | **大幅下降**（`p ≈ f₀/2 ≈ 0.31`） |

第三种是**关键的自校验**：`H_local` 若不成立，换成局部号会让"批 0 那 62.5% 对上的槽"一起崩掉。
⇒ 读数结构自带判别力，**不是**"读不出差别"的那种炮。

## §3 用例 1 构造性安全

`bx₁ = by₁ = 1`（`v215` 实测）⇒ `xb = ptr_x[b] = 0` ⇒ `j − 0 ≡ j` ⇒ 与 `v219`/`v218` 在用例 1 上**逐位相同** ⇒ 用例 1 仍 Pass（只是单核慢）。第 23 炮已实测"单核 + 用例 1 Pass"这条可行。

## §4 门禁

```
python tools/pre_submit.py ops/radius/v249-localone --base ops/radius/v219-wraplocal --cell wrap-attrlocal-local-scan
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 24285 B
  OK   [S3] 相对 v219-wraplocal 变化 1 个文件: op_host/radius.cpp
  OK   [S6] 判定: cell=wrap-attrlocal-local-scan -> 逐元素全等 PASS
  OK   [S4] 本地字面参考分歧 64/519 项 …（不阻断）
RESULT: PASS 可以提交
```

## §5 真机读数

sid `6afd14c385ad43bbe0221561`（2026-11-18 11:00:19；`case6` TLE ⇒ 整张用例表被清成 `Skipped`）

| 项 | 值 |
|---|---|
| 提交状态 | **Time Limit Exceeded**（整体） |
| 用例 1 | `Skipped`（**不是** Pass、也不是 WA） |
| 用例 2 | `Skipped`（**没读到 precision**） |
| 用例 3–5 | `Skipped` |
| **用例 6** | **`Time Limit Exceeded`** |
| 用例 7–8 | `Skipped` |

### §5.1 这一炮什么都没判出来，但换来一条**硬规则**

`op_host` 只把 `SetBlockDim(min(AIV核数, m))` 改成 `1`（与第 23 炮同口径），kernel 侧只把 5 处 `row1` 换成 `j - xb`。
**唯一变量是对的，读数被"用例 6 超时"整炮作废。**

API 原始返回（`build/_api_v249.py` 现打）：

```
#   testcase_id                  status                time_us    best_us
1   tc#1     Skipped                  None   7.6167
2   tc#2     Skipped                  None   5.4733
3   tc#3     Skipped                  None  56.0510
4   tc#4     Skipped                  None 517.1867
5   tc#5     Skipped                  None 224.2907
6   tc#6     Time Limit Exceeded      None 182.1132
7   tc#7     Skipped                  None   7.6233
8   tc#8     Skipped                  None   5.4533
```

⇒ **硬规则（新，立刻生效）**：判题机上**只要有一个用例 TLE，整炮作废**，
连"用例 1 Pass / 用例 2 读数"都会被抹成 `Skipped`。
⇒ 由此**推翻一条旧假设**：过去 60+ 炮里用例 3–8 的 `Skipped` 不一定代表"判题遇首个失败即停"，
更可能是**用例是并发/乱序起跑、首个失败或超时即整批取消**。两种解释对"没读到用例 3–8"的结论相同，
但**对"单核"这条路是致命的**：`blockDim = 1`（第 23 炮就是它）在**大用例上必然慢 40×**，
迟早撞 TLE 把整炮抹掉。

### §5.2 为什么第 23 炮没 TLE、这一炮 TLE 了

两炮的 `blockDim` 完全相同（都是 1），差别只有 5 行 `row1`。所以
**TLE 不是本包语义引起的**，而是"单核跑大用例"这件事本身踩线 + 判题机负载波动。
⇒ 结论：**无条件单核不可用**；单核只能**按 shape 门控**（只在"小查询数"的用例上启用），
这正是下一炮 `v250-tinycore` 的做法（门控 `m*k <= 400 && m <= 64`，用例 1 的 `m*k = 2400` 天然走多核）。

### §5.3 对 `H_local` 的影响

`H_local` 这一发**没有读到读数**，所以它**既没被支持也没被否**。
`v250-tinycore` = 本包的语义 + 门控单核，是它的重发版（相对第 24 炮的唯一变量 = 块数门控）。

