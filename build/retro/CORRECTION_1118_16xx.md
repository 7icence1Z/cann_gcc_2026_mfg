# 2026-11-18 16:5x 订正三则 + 复打执行结果（A-min 四路断言 / hostsim 探针死代码 / `radius_ref.py` md5）

> 本文是**只读复核**的产物：没有改任何包语义、没有发新炮（唯一一发是 §4 的 `v267`，已计入台账）。
> 复核脚本：[`_amin_check.py`](../_amin_check.py)（只读 `tools/radius_ref.py` 的 `MATRIX` 与 `golden()`）。

---

## §1 「A-min 能在四种扫描窗口下产生 4 个不同输出」——**按仓库现有矩阵，此断言不成立**

### 1.1 一句话

**「四个格给出 4 个两两不同的输出」是真的；「四种扫描窗口给出 4 个不同输出」是假的。**
差别不在读数，在**格的选择**：`wrap` 在矩阵里只与 `excl = attrlocal`（且 `jframe = local`）绑定存在，
所以那"第四条路"同时动了 **window** 与 **excl** 两根轴。

### 1.2 矩阵事实（`_amin_check.py` 实测，69 格）

```
WINDOWS_ALL = ('full', 'suffix', 'closed', 'wrap')
-- 除 window 外其余轴完全相同、且四窗口都齐的组合 --  ⇒ 没有
-- 各窗口是否存在 excl=none & jframe=global 的格 --
  full    : ['full-none-global-scan', 'full-none-global-dist']
  suffix  : ['suffix-none-global-scan', 'suffix-none-global-dist']
  closed  : ['closed-none-global-scan', 'closed-none-global-dist', 'beyond-empty', 'beyond-clamp-last']
  wrap    : 无        ← 关键
```

⇒ **不存在"只变 `window`"的四格集合。** 想在四种窗口之间做单变量对照，**当前的 69 格办不到**。

### 1.3 用用户给的 A-min 输入复跑（`x` 3 点 / `y` 2 点 / `ptr_x=[0,1,2,3]` / `ptr_y=[0,1,2]` / `r=2` / `k=2`）

| 格 | `row0` | `row1` | 与前一格的差在哪 |
|---|---|---|---|
| `closed-none-global-scan` | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | — |
| `suffix-none-global-scan` | `[-1,-1,1,-1]` | `[-1,-1,2,-1]` | **window**（池 `[px[b], n)`） |
| `full-none-global-scan` | `[-1,-1,1,1]` | `[-1,-1,0,2]` | **window**（池 `[0, n)`） |
| `wrap-attrlocal-global-scan` | `[-1,-1,1,1]` | `[-1,-1,2,0]` | **window + excl 两根轴同时动** |

- 四个数组**确实两两不同**（用户自己列的就是这张表）⇒ 作为"四格判别器"它**能用**；
- 但第 4 格与第 3 格的区别是 `row1 = (2,0)` vs `(0,2)`，即 **`row1` 坐标系（全局号 vs 批内号）**，
  而不是"扫描池"本身；同时 `excl` 由 `none` 变成 `attrlocal`。

### 1.4 该输入的另一处**零分辨力**（用户指出的两对，已复核为真）

```
closed-none-global-scan  vs closed-attrlocal-global-scan  逐元素相同 = True
suffix-none-global-scan  vs suffix-attrlocal-global-scan  逐元素相同 = True
```

⇒ A-min 这份输入在 `closed` / `suffix` 两窗口上**完全看不出 `excl` 轴**（`attrlocal` 在该输入上不触发）。
若要用它做"四路判别"，必须先换成能让 `excl` 生效的输入（至少一个批内 `j == i` 的重合点），
否则"四路"里有两路是同一个输出换了名字。

### 1.5 可写进文档的正确措辞

> A-min 构造能在**四个指定的矩阵格**上给出 4 个互不相同的输出，其中 `wrap` 那一路同时改变了
> `excl`（`none → attrlocal`）与 `row1` 坐标系；**不能**表述为"四种扫描窗口的对照"。
> 若要做 window 单变量对照，当前矩阵只有 `closed / suffix / full` 三路可用，
> `wrap` 必须单独作为"窗口 × 剔除"的混合格处理。

---

## §2 hostsim **不进探针分支**：确认（探针相关的本地验收全部作废）

### 2.1 证据链（三处，逐条可复现）

1. `tools/radius_hostsim.py:326-349`：外层按 `bid` 自己算分块，构造 `RadiusCoreArgs a;`（默认构造），
   逐字段赋值后 **直接** `RadiusRunRange<DD, FP16>(a);` —— 从不调用 `Process()`。
2. `probe` 的**唯一赋值点**在内核的 `KernelRadius<DT_X>::Process()`：
   `ops/radius/v260-q2ref/op_kernel/radius.cpp:336`
   `args_.probe = !(m * k == 2400 && by <= 1 && bx <= 1);`
   `Process()` 的调用点在真机 `:357 op.Process();`，hostsim 里**没有**这一句。
3. `grep -c probe tools/radius_hostsim.py` = **0** ⇒ `a.probe` 恒为结构体默认值 `false`（`k/radius.cpp:53`）。
   ⇒ `kcap = a.probe ? 0 : a.k` 恒取 `a.k`，**探针路径 0 次执行**。

### 2.2 `--semantics probe` 救不了

`tools/pre_submit.py:57` 只是把它当**标签**用：`:122` 走"contract"分支对偏差硬判、`:133-137` 走"probe"分支
放宽 S4 并要求包内 `PROBE.md`/`NOTES.md` 写清预期与读法。**它不向 hostsim 注入 `a.probe`。**

### 2.3 后果（要写进纪律）

- `v255`–`v261`（锚点尺 7 炮）的"**本地与基线逐元素相同**"与"S6 = `wrap-attrlocal-global-scan`"
  **对探针分支零信息**：它们比的是**探针关闭时**的基语义（而基语义早就验过）⇒ **同义反复**。
- 因此"S6 通过"对那些包**不是**安全性证据；锚点尺的合法性只剩**真机读数自洽性**这一条腿
  （而 36/37 炮互差 4 槽已经把那条腿打折，见 `RETRO_1118.md`）。
- 今后凡涉及 `probe / kcap / SetTiling 门控`的包，**本地只能验基语义**；
  要么给 hostsim 补一条"按 tiling 门控置 probe"的驱动（改动 `tools/` 需单独立项），
  要么在 `NOTES.md` 明写"本包探针分支无本地证据"。

---

## §3 `tools/radius_ref.py` 的 md5：**`7451A646E7C85C8993F1444273626FF2`**（`AGENTS.md:315` 记的 `3a8af7ea…` 已失效）

```
Get-FileHash tools/radius_ref.py -Algorithm MD5  ⇒ 7451A646E7C85C8993F1444273626FF2
git log --oneline -- tools/radius_ref.py         ⇒ 26b85ac（仅此一条）
git status --porcelain tools/radius_ref.py       ⇒ 干净（未改）
```

⇒ 文件本身**没有**被绕过流程地改动过（自 `26b85ac` 提交后即这个哈希）；
错的是 `AGENTS.md:315` 那句"`e7134eab… → 3a8af7ea…`"——那个哈希是加 `wrap` 两格**当时**的值，
此后 `26b85ac` 又动过该文件，哈希变成 `7451A646…`，而文档没跟着改。
**纪律不变**：该文件仍属冻结件；只是今后引用 md5 一律写 **`7451A646…`**。

---

## §4 `v267-onecorerep` 复打结果：**TLE，用例表被清空，二分判据未执行**

| 项 | 值 |
|---|---|
| sid | `6afd661785ad43bbe0cdce1e` |
| 时刻 | 2026-11-18 16:47:19 |
| 结果 | `case5 Time Limit Exceeded`，`case1/2/3/4/6/7/8` 全部 `Skipped` |
| 与 `v247-onecore` 的关系 | 8 文件逐字节相同（含 4 个上传件），唯一变量 = 判题那一次运行 |

详见包内 [`NOTES.md`](../../ops/radius/v267-onecorerep/NOTES.md) §5。**两个新事实**：

1. **判题确实会跑到 `case5`。** `v247`（10:49）读到用例 2 就 WA，用例 3–8 显示 `Skipped`；
   本炮同字节却在 `case5` 超时 ⇒ `Skipped` 是**显示层**在失败之后打的标，不是"没跑"。
   （`v249-localone` 11:00 的 `case6 TLE` 是同一现象。）
2. **一个用例 TLE ⇒ 整张用例表被清成 `Skipped`**（第二次实证）⇒ **单核路线在"测量"意义上不可用**，
   必须做规模门控。
   ⚠️ **归因订正（2026-11-18 17:3x，用户提示"可能是服务器因素而非我们的因素"）**：三发单核的对照是
   `v247` **无 TLE** / `v249` **`case6` TLE** / `v267` **`case5` TLE**（`v267` 与 `v247` 8 文件逐字节相同）
   ⇒ **炸哪一格不可复现** ⇒ 触点含"节点负载 / 该次输入大小"这类变量，不能断言"我们的实现必然超时"。
   配置仍是必要条件（`2/3` vs `0/81`，Fisher `p ≈ 8.6e-4`）⇒ **操作性结论不变**（单核不可用于测量，
   须做规模门控），但**归因改成"踩线 + 触发不确定"**。详见 [`FIRE_1118.md`](../overnight/FIRE_1118.md) §4.49 的"归因订正"块。

**额度**：当日 **41/50**（`v267` 之后），剩 **9**。

---

## §5 复打的可行改法（**已造方案，未发射，等裁决**）

**方案 G（规模门控）**：唯一改动 = `op_host/radius.cpp` 里那一行块数：

```cpp
// 变量名按本仓 op_host 的口径：**n = x 点数（池大小）、m = y 点数（查询数 = 并行轴）**
//   （原稿此处把 n/m 写反了：kernel 按 `args_.q0 = m*bid/bn` 切查询 ⇒ 并行轴是 m。
//    落地版 `v268-gated` 已按 m 实现，见 `ops/radius/v268-gated/NOTES.md` §1.1。）
//   ⇒ n*m = 查询数 × 池大小，单核耗时的正比量
int64_t work = n * m;
int32_t block_dim = (n <= 64 && work <= 300000) ? 1 : static_cast<int32_t>(std::min<int64_t>(num_cores_aiv, n));
```

设计依据：
- **用例 2**：查询数约 `20`（台账 `m₂ = 20` 的唯一反解），池大小未知（历史探针给过 75，已作废）；
  两种取值下 `work = 1500` 或 `7e4`，都 `< 3e5` ⇒ **仍是单写者** ⇒ 与 `v247` 的 `0.81875` **可直接比**；
- **用例 1**：`v247` 单核跑 `441.317 µs` 已证能过；门控后若 `work > 3e5` 反而走多核（更快），
  若小于门限则维持单核 —— **两种情况都不会 TLE**（441 µs 是实测值，不是估计）；
- **大用例**：`work ≫ 3e5`（或查询数 `> 64`）⇒ 多核，恢复 `v218` 的速度 ⇒ 不再出现 `case5 TLE`；
- 两个条件同时用，是为了覆盖两种"大"：**多查询**（第一条件）与**大池**（第二条件）。

判据与 `v267` 的 §3 完全一致：读 `0.81875` ⇒ 输入每发重抽（H1）成立；读别的 ⇒ 输入固定、摆动是我方的。

**残余风险（必须承认）**：若 `case3–8` 中存在 `work ≤ 3e5` 的用例，它会被单核跑（但仍是个小用例，
单核耗时按 `v247` 的 441 µs/规模 折算，量级在几百 µs）；不能 100% 排除再次 TLE。

**成本**：1 发；当日剩 9 发。
