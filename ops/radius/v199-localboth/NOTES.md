# v199-localboth —— row0 与 row1 都改成**批内局部号**（底座 `v198-localj`）

## 与 v198 的唯一区别（逐行）

| 行（`v198` `op_kernel/radius.cpp`） | v198 | v199 |
|---|---|---|
| L134 | `o0[slot + cnt] = i;` | `o0[slot + cnt] = i - yb;` |
| L142 | `o0[slot + cnt] = i;` | `o0[slot + cnt] = i - yb;` |
| L150 | `o0[slot + cnt] = i;` | `o0[slot + cnt] = i - yb;` |
| L158 | `o0[slot + cnt] = i;` | `o0[slot + cnt] = i - yb;` |
| L169 | `o0[slot + cnt] = i;` | `o0[slot + cnt] = i - yb;` |

- row1 已经是 `j - xb`（v198 改的），本包**不再动** row1。
- `yb` **已经是 `RadiusScanQuery` 的形参**（`v115` 就有了，值 = `a.seg ? a.py[b] : 0`）⇒ **不新增参数、不改签名、不改调用处**。
- 未动：扫描窗（后缀 `[xb, n)`）、剔除判据（`(j - xb) == (i - yb)`）、未命中槽尾填充 `(-1, -1)`、tiling、`op_host`。
- 相对 `v115`：`op_kernel/radius.cpp` 的 `git diff --no-index --numstat` = **+10 −10**
  （v198 那 5 行 row1 在本包也是"改过的行"，所以同样计入增删；每行都带注释）。

## 为什么需要这一枪

`AGENTS.md` §0.4 的两个坐标系假设是**并列**的：

| 假设 | row0 | row1 | 闭式（`matched = F + A`，`D = 2E`，满填 `F = E`） |
|---|---|---|---|
| `H_local`（= `v198`） | 全局 `i` | 局部 `j − px[b]` | **`p = (1+f₀)/2`** |
| `H_local_both`（= **本包**） | 局部 `i − py[b]` | 局部 `j − px[b]` | **`p = f₀`** |

`f₀` = 批 0 的槽占比。两式都只"批 0 全对"，因为 `px[0] == py[0] == 0` ⇒ 批 0 的局部号 ≡ 全局号。
⇒ **本包就是 `H_local` 的兜底**：若 `v198` 没到 1.0，说明 golden 的 row0 也可能是局部号，本包就是那一格。
（若 `v198` 已经 1.0，本包**不必发**——留着当备份。）

## 为什么 `by==1` 逐位不变（构造）

`by==1 ⇒ 只有 b=0`；`seg` 关时 `yb=0`；`seg` 开时 `yb = py[0] = 0`（CSR 首元素恒 0）⇒ `i - 0 = i`。
`b ≥ bx` 时 `xe=0`、循环不进。⇒ 与 `v115`/`v198` 在 `by==1` 上**逐位相同**，不需要 `by>1` 门控。

## 逐位同一性（实测）

`python build\shapemeter\casediff.py --base ops\radius\v115-suffixlocal --cmp ops\radius\v199-localboth`（2026-11-17 18:06:19，
`v199` 14462 B md5 `0197f2feb66b3a1f6fa267bc1a7e9078`；输出 `build/shapemeter/_casediff.txt`）：
518 条 × 4 bn = **2072 次 kernel 运行**：

- **`B==1` 的 501 条：0 条不同** ✓
- `B>1` 的 17 条：**5 条不同**（`#482 B=4 差 52`、`#488 B=3 差 34`、`#494 B=2 差 8`、`#486 B=2 差 2`、`#500 B=2 差 1`，
  四个 bn 计数一致），其余 12 条 `a.seg = c.ign = 0` ⇒ 0 差。

**变量隔离**（`--base ops\radius\v198-localj --cmp ops\radius\v199-localboth`，18:13，输出 `_casediff_v198_v199.txt`）：
`B==1` 501 条 0 差、`B>1` 只有 **4 条**不同（`#482` 26 / `#488` 17 / `#486` 1 / `#500` 1）——
正好是那 5 条 `ign=1` 里 `py[1] > 0` 的 4 条（`#494` 的 `py=[0,0,13]` ⇒ `yb=0`，row0 减 0，看不见）⇒
**本包相对 v198 真的只动了 row0 坐标系这一件事。**

## 预期（字面）

| 平台读数（用例 2 的 `precision`） | 结论 |
|---|---|
| **`1.00000`** | **`H_local_both` 成立**：golden 的 row0 = `i − py[b]`、row1 = `j − px[b]` ⇒ 用例 2 解开 |
| **`0.5–0.7`（与 `v115` 同档）** | `H_local_both` **否** ⇒ row0 不是局部号 |
| 其它中间值 | **不许解释**；中间值只能否证，且只能与**同一夜重交的 `v115` 对照炮**比方向 |

⚠️ **本包读数不能单独当"坐标系"证据**：`H_local` 与 `H_local_both` 的预测区间重叠（`(1+f₀)/2` vs `f₀`，
`f₀` 未知）⇒ 只有 `1.0` 可判。若 `v198` 与 `v199` 都是中间值，**发 `v196b-emeter-end` 用仪器判 row0**，别再猜。

## 读法（纪律）

1. 只有 `1.00000` 算成功。用例 2 每次提交都重新随机（同族散布 0.34–0.70）。
2. 不能用来推 `E`/`K`/`M`（`AGENTS.md` §0 禁止绝对槽数换算）。
3. 顺序：`v198` → `v200` → **本包**。本包只在 `v198` 未命中时发；它比 `v198` 多改一维（row0），
   但**是在 `v198` 基础上**加的一维，不是三变量（窗/起点/剔除都没动）。
4. `v193-localboth` 是**反例**（三变量、底座 `v191`、`b≥bx` 退回全局号），已作废；本包与它没有代码关系。

## 门禁（`python tools\pre_submit.py ops\radius\v199-localboth --base ops\radius\v115-suffixlocal`，2026-11-17 18:13）

逐字（全文 `build/shapemeter/_gate_v199_raw.txt`）：

```
== 提交前门禁: ops\radius\v199-localboth (contract 语义, 参考 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 23573 B
  OK   [S3] 相对 v115-suffixlocal 变化 1 个文件: op_kernel/radius.cpp"
  FAIL [S6] kernel 与语义矩阵里任何一格都不逐元素全等 ⇒ 本炮语义无法归因
  没有任何一格逐元素全等；最接近的是 suffix-attrlocal-local-scan（错 243 个元素）
  FAIL [S4] contract 语义要求全绿，本地字面参考实际 64/519 不一致
RESULT: FAIL 不许提交
```

**这两条 FAIL 是构造性的（矩阵缺维度），不是本包缺陷：**

- `tools/radius_ref.py` 的矩阵只有「窗 × 剔除 × **row1** 坐标系 × 发射序」四维，
  **row0 坐标系根本没有维度**——所有格的 row0 都写死 `out[0] = i`（`radius_ref.py` golden 的 `out[0, slot] = i`）。
  ⇒ 任何 `row0 = i − yb` 的实现在矩阵里**不可能有一格**，S6 必然 FAIL。最接近的是
  `suffix-attrlocal-local-scan`（= **`v198` 的那一格**），差 **243** 个元素；
  **这 243 个已逐元素归因（`build/shapemeter/v199_243_attrib.py`，输出 `build/shapemeter/_v199_243_attrib.txt`）：**

  | 检查 | 实测 | 判据 |
  |---|---|---|
  | 错元素合计 | **243** | 与门禁/S6 报的数一致 |
  | 其中 `row1` 错 | **0** | 本包只动 row0 ⇒ row1 必须与 `v198` 逐位相同 ✓ |
  | 落在 `py[b] == 0` 的批（即批 0）上 | **0** | ⇒ **243 全部落在 `yb ≠ 0` 的批上** ✓ |
  | 每个错元素的位移 | **全部满足 `want − got = py[b]`**（`py[b] ∈ {2,3,4,6,7,8,9,12,16}`） | ⇒ **纯 row0 差，一个别的差异都没有** ✓ |

  一句话：**最近格差 243 个元素，且这 243 个全是 `yb ≠ 0` 的批上的纯 row0 差**（批 0 上局部号 ≡ 全局号 ⇒ 差 0 个）。
- S4 的 `64/519` 与 `v115`/`v198` 同数 ⇒ 偏差没变大；S4 FAIL 只是被 S6 连带（`contract` 语义要求能归因）。
- S1/S2/S3 全绿；`radius.cpp` 14462 B（8 文件合计 23573 B，远低于 390 KB 悬崖）。
- S6 的处理口径按 `build/overnight/PREFLIGHT_CHECKLIST.md` §0 的**「半阻断」**：本包 `S6: FAIL(最近=suffix-attrlocal-local-scan, 距离=243 元素)`，
  三项放行条件 **(a)** 最近格名 + 距离（本节）、**(b)** 单一语义差异解释（矩阵无 row0 轴，`v199` = `v198` + row0 局部号，且已在 §上方逐元素证明差 243 全是 row0）、
  **(c)** `B==1` 的 501 条与 `v115` 逐位同一（`build/shapemeter/_casediff_v198_v199.txt`）已齐备。
  **不新增 row0 维度**（lead 18:30 决定：这一维信息量最低、`v196b` 的末尾校准区已经能直接读 row0 坐标系）。
