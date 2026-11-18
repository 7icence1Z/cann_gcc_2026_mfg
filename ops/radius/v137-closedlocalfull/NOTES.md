# v125-closedglobal —— 题面字面版：闭合批窗 + 全局 `j == i` 剔除

## 一句话
与 v22 只差 6 处：`args_.ignSame` 从强制 false 恢复为 `(td.ignoreSame != 0u)`，
以及 5 处剔除判据从**批内号** `(j-xb) == (i-yb)` 改成**全局号** `j == i`。
门禁 519/519（`RADIUS_SEG=1 RADIUS_POLICY=closedg`）。

## 为什么是这一枪（02 点的第 10 枪）
把「窗」×「剔除」做成 2×3 表，六格我们打过五格：

| 窗 \ 剔除 | 无 | 全局 `j==i` | 批内号 |
|---|---|---|---|
| 全量 `[0,N)` | v12 **0.4125** | v97 **0.4875** | v98 / v111 |
| 后缀 `[px[b],N)` | v84 **0.66875**（历史最好） | v114 **0.51875** | v126（已造未发） |
| **闭合 `[px[b],px[b+1])`** | v22 **0.56875** | **v125 = 本枪（空格）** | — |

题面（`data/statements.md:254,271,279`）逐字写的是：
- 「y[i] 只在 x 的同一个 batch 里找（由 ptr_x/ptr_y 定义）」⇒ **闭合批窗**
- 「剔除条件 = x 的**全局**序号等于查询全局序号 i」「跳过 `j == i` 的索引对」⇒ **全局剔除**
两句话同时成立的那一格，就是 v125，从未上过机。

## 已关闭的轴（不要重试）
`out[1]` 改号（本地号 0.43125 / y 坐标 0.38125 / 环形 0.3875 / 全局 ✓ 最好）、
「补命中数」、`py` 左端（v86 0.325）、`i<N` 截断、末批夹位、批号夹位、`by>bx`。

## 预期与读法（S5）
- **c1**：`by`/`bx` 侧只影响 seg 与剔除；用例 1 的 ptr 数值一致（v120 已证），预期仍 Pass，42~57 µs。
- **c2**：
  | 读数 | 含义 | 下一步 |
  |---|---|---|
  | **Pass** | 题面字面命中 | 立刻转 c3–c8 健壮性（首次执行；TLE/大 shape 是主风险，先查 UB 预算与核数） |
  | ≈0.41（= v12） | 说明 case2 的 `ignore_same_index=false`，seg 没开、退化成全量窗 | 排除轴关闭，改攻「配对批号」 |
  | ≈0.56875（= v22） | 剔除未生效（`ignoreSame=false`） | 同上 |
  | 0.45~0.55 | 剔除生效但方向错 | 剔除轴关闭 |
- **c3–c8**：仍 Skipped。


## 门禁环境变量（必须在**同一条命令**里 export）

```
$env:RADIUS_SEG='1'; $env:RADIUS_POLICY='closedlocal'
python tools\radius_hostsim.py --all --kernel ops\radius\v134-closedlocal\op_kernel\radius.cpp
python tools\pre_submit.py ops/radius/v134-closedlocal --semantics contract
```

⚠️ **不要带 `RADIUS_BXMODE`**。v134 的切批开关是 `args_.seg = (td.ignoreSame != 0u)`（不看 bx），
而 `RADIUS_BXMODE=1` 会把参考器的 bx/by 改成按 ptr 数组长度算，与内核取值不一致 ⇒ 伪失败 36/519（已亲踩）。

## 预期与读法

- 本格 = 2 窗 × 3 剔除形式 组合里**唯一没上过机**的一格（闭合批窗 + 批内号剔除）。
- 同族已知读数：闭合窗无剔除 = 0.56875，后缀窗无剔除 = 0.66875，后缀窗 + 批内号 = **0.70**，后缀窗 + 全局号 = 0.51875。
- **用例 2 每次提交都重随机，单枪 σ≈0.1**（已用逐位相同的 v89/v84 证明）⇒ **只有 1.0（Pass）才是硬结论**，0.5～0.7 之间的一位小数区分不了窗族与剔除形式。
- 若本格也落在 0.5～0.7，则 6 格全扫完仍无 1.0 ⇒ 说明错的不是“窗 + 剔除”这两个维度，应转向「查询与批的配对方式」与「填充数」（参见 v135 探针）。


## v137 与 v134 的唯一差别

`by > bx` 越界批：v134 走 `xb=0; xe=0`（空窗），v137 走 `xb=0; xe=a.n`（全量窗兜底）。

## 门禁环境（同一条命令，**不要带 RADIUS_BXMODE**）

```
$env:RADIUS_SEG='1'; $env:RADIUS_POLICY='closedlocalfull'
python tools\radius_hostsim.py --all --kernel ops\radius\v137-closedlocalfull\op_kernel\radius.cpp
python tools\pre_submit.py ops/radius/v137-closedlocalfull --semantics contract
```
