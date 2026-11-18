# v181-pxlookup —— 「查询 → x 批号」映射探针

**派生自** `ops/radius/v115-suffixlocal`（当前最佳包），**唯一语义改动 1 处**。

## 改了什么

| 项 | v115 | v181 |
|---|---|---|
| 窗口左端 `xb` | `a.px[b]`，`b` 由 **ptr_y** 反查 | `a.px[bb]`，`bb` 由 **ptr_x** 反查 |
| `bb` 定义 | — | `searchsorted(px, i, 'right') - 1` |
| 窗规则 | `[xb, n)` | 同 |
| `b >= bx` 留空 | 是（按 `b`） | 同（仍按 `b`） |
| 剔除 | `(j-xb)==(i-yb)`，`yb=ptr_y[b]` | 规则同、`yb` 来源同；`xb` 随窗口移位 |
| row0 / row1 / 槽基址 / 未命中 | `i` / `j` / `i*k` / `(-1,-1)` | 全同 |

## 门禁

`python tools/pre_submit.py ops/radius/v181-pxlookup --semantics contract`

S6 **仍会报** `suffix-attrlocal-global-scan`：门禁是从窗口右端与剔除**表达式**推格的，
看不见批号映射的来源。**这是门禁的已知盲区，本包的门禁通过只能证明打包自洽，不能认证语义。**

## 用例 1 安全性

用例 1 的真机形状反推为 `bx>=2, by<=1, ign=0`（`build/cellrank/REPORT.md` §10.2）。
`by==1` ⇒ `b≡0` ⇒ 保留 v115 的全量窗行为；只要 `m < px[1]` 就有 `bb≡0` ⇒ `xb = px[0] = 0`。
⇒ 与 v115 在用例 1 上逐位相同。证据：`build/cellrank/v181_hash.log`。

## 红线

未提交、未执行任何 git 操作、未改动 v115 / v170 / `tools/radius_ref.py` / `tools/ref_api.py`。
