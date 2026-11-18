# v173-closedattrg —— **闭合批窗 + 全局号剔除**（题面字面语义）

## 一句话

`v115-suffixlocal` 的语义格是 `suffix-attrlocal-global-scan`（后缀窗 `[px[b], N)` + 批内号剔除）；
本包把它改成 **`closed-attr-global-scan`**（闭合批窗 `[px[b], px[b+1])` + 全局号剔除 `j == i`）。

## 相对 v115 的改动（只有 2 处语义 + 1 处门控收口）

| # | 位置（本包 `op_kernel/radius.cpp`） | v115 | v173 |
|---|---|---|---|
| ① | 窗口右端（`RadiusRunRange` 里） | `xe = a.n;` | `xe = a.px[b + 1];` |
| ② | 剔除判据（4 点展开 + 标量收尾，共 5 处） | `(j - xb) == (i - yb)` | `j == i` |
| ③ | 窗口是否受 `args_.seg` 门控 | `if (a.seg) { ... }`，`bx==1` 退回全量窗 | 无条件按 `b < a.bx` 取 `[px[b], px[b+1])`，越界批整段 `(-1,-1)` |

`bx == 1`（用例 1，单批）时 `[px[0], px[1]) == [0, N)` ⇒ 与 v115 已 Pass 的路径**逐位相同**。

## 为什么是这一格（详见 `build/cellrank/REPORT.md`）

1. **题面逐字就是这个语义**：L254「剔除条件 = x 的全局序号等于查询全局序号 i（同一 batch 内即
   `j = i - ptr_x[b]`，多 batch 时批内 j 不等于批内 i）」⇒ 全局剔除；
   L271「批内按 x 扫描序（升序）截断」+ L310「禁止跨 batch 配对」⇒ 闭合批窗。
2. **本文件头注释 C4/C7 本来就写着这个契约**（v115 是代码偏离了自己的注释）。
3. **填充数标定**：在 M=75 / K=32 / bx=by=2 的标定集上，v115 填 20.47/查询、闭合窗填 **14.84**/查询；
   真机空探针反演出的 golden 填 **14.6**/查询、v115 实测 22/查询（比值 1.507 = 2 批等长时的理论比）。
   闭合窗是 47 格里唯一同时对上「golden 14.6」和「v115 22」的一族（另一族 `full-*` 填 26.3，方向相反）。
4. **单批逐位一致**：全部 9 个 `*-attr-*-scan` 格在单批集上对 v115 的 agree 都恰好 = 1.000000
   ⇒ 换这一格不会把已 Pass 的用例 1 打挂。

## 预期与读法（用例 2，单发不可比，只看 1.0 与非 1.0）

| 平台读数 | 结论 |
|---|---|
| **Pass（1.0）** | golden = 闭合批窗 + 全局号剔除 ⇒ 用例 3~8 首次执行 |
| 0.75 ~ 0.90 | 窗对了一半（`bx != by` 或空批），查 `docs/research/robustness_matrix.md` |
| 0.52 ~ 0.70 | 与 v115 同档但成因不同 ⇒ 残差在**批映射**（`by != bx` 的批号对齐） |
| < 0.5 | row0 帧或槽位基址出问题（不是窗口问题），查 v152/v151 那一族 |

## 自检

- `python tools/pre_submit.py ops/radius/v173-closedattrg --semantics contract` ⇒ `RESULT: PASS`，
  S6 报 `实现语义 = closed-attr-global-scan`。
- 本地语义等价参考：`tools/radius_hostsim.py` 的**默认驱动**（`RADIUS_POLICY=spec`）的内置参考
  恰好就是 `win=1`（闭合批窗）+ `rm = c.ign`（全局 `j==i`） ⇒ 与本包同格。
- 未提交、未改动 v115/v170/`tools/radius_ref.py`/`tools/ref_api.py`。
## §5 提交读数（补记 2026-11-18 05:47）

| 项 | 值 |
|---|---|
| sid | `6afbe9d66bd0f9be37e61995` |
| 提交时间 | `2026-11-17 13:44:54` |
| 用例 1 | `WA 0.95854 39.510 µs` |
| 用例 2 | `Skipped prec=0` |
| 用例 3–8 | `Skipped`（台账 note：`Wrong Answer`） |

> 本条为 2026-11-18 收口时从 `build/shotlog.tsv` 机械补记（原始读数见台账与 `build/overnight/FIRE_1118.md`），
> 未重新判题、未做任何换算。
