# v134-closedlocal —— 闭合批窗 + 批内号剔除（窗×剔除 2×3 表的最后一格）

## 一句话
以 `v125-closedglobal` 为模板整目录复制，**只改 kernel 的 5 处剔除表达式**：
4 点展开的 `(j+0)==i … (j+3)==i` 与尾循环的裸 `j==i`，改成批内号
`((j+k)-xb)==(i-yb)` / `(j-xb)==(i-yb)`，与 `v115-suffixlocal` 的
`op_kernel/radius.cpp:133/141/149/157/168` **逐字一致**。
窗右端、host tiling（`seg = (td.ignoreSame != 0u)`，与 v125 相同）、分核、填充、
`ignSame` 开关全部不动。

本地门禁：`519 用例, 0 处不一致`（退出码 0）；`pre_submit --semantics contract` = `RESULT: PASS`。

## 为什么是这一枪
把「窗」×「剔除」做成 2×3 表（后缀窗 / 闭合窗 × 无 / 全局 `j==i` / 批内号），六格已上机五格：

| 窗 \ 剔除 | 无 | 全局 `j==i` | 批内号 `(j-xb)==(i-yb)` |
|---|---|---|---|
| 全量 `[0,N)`（表外参考行） | v12 0.4125 | v97 0.4875 | v98 / v111 |
| 后缀 `[px[b],N)` | v84 **0.66875** | v114 0.51875 | v115 **0.70**（历史最好） |
| 闭合 `[px[b],px[b+1])` | v22 0.56875 | v125（闭合+全局，参考读数 0.56875） | **v134 = 本格（唯一空格）** |

只有这一格没上过机：**闭合窗 `[px[b],px[b+1])` + 批内号剔除**。
v115 的 0.70（后缀+批内）说明「批内号」这个坐标系比全局号更贴 golden；
v134 检验的是把 v115 的后缀窗收紧成闭合窗后还能不能保住（或超过）0.70。

## 预期与读法（真机 S5）
参考读数：闭合侧 0.56875（v22 闭合无剔除；v125 闭合+全局同口径参考），后缀+批内 = 0.70（v115），后缀无剔除 = 0.66875（v84）。
**用例 2 每次提交都重新随机，σ≈0.1 ⇒ 只有 precision = 1.0（Pass）是硬结论**，
0.4~0.75 的中间值只能用来排除假设，不能用来排序「方向对不对」。

| 读数 | 含义 | 下一步 |
|---|---|---|
| **Pass（1.0）** | 闭合窗 + 批内号剔除就是 golden 语义 | 立刻转 c3–c8 健壮性 |
| ≈0.70（= v115） | 剔除形式对、窗还是后缀更像；闭合窗没起作用 | 回 v115 血统，攻别处 |
| ≈0.56875（闭合侧参考） | 批内号剔除没生效（用例 2 的 `ignore_same_index` 为 false，或剔除被跳过） | 剔除轴关闭 |
| 0.2~0.5 | 闭合窗本身就是错的（后缀的 0.70 已反证 golden 跨批） | 回 v115 |
| <0.2 | 明显退化（窗/剔除同时打偏） | 弃 |

## 本地门禁参数（这三个环境变量的确切取值）
v134 的 `SetTiling` 继承 v125：`args_.seg = (td.ignoreSame != 0u)`（不是 `bx > 1`），
所以 hostsim 必须用 **`RADIUS_BXMODE=0`（或不设）**；`RADIUS_BXMODE=1` 会把模拟器的
seg 换成 `bx>1`，在「多批 + ign=0」的用例上与变体不一致（实测 `519 用例, 36 处不一致`，
是环境串味，不是变体错）。

- `RADIUS_SEG=1`
- `RADIUS_BXMODE=0`（不设等价；**不要设 1**）
- `RADIUS_POLICY=closedlocal`（hostsim 新增 policy，编号 23 = 加入时现有最大值 22 + 1；
  之后其它变体已用到 24–31，互不冲突）

```powershell
$env:RADIUS_SEG='1'; $env:RADIUS_BXMODE='0'; $env:RADIUS_POLICY='closedlocal'
python tools\radius_hostsim.py --all --kernel ops\radius\v134-closedlocal\op_kernel\radius.cpp
python tools\pre_submit.py ops/radius/v134-closedlocal --semantics contract
```

注：`RADIUS_*` 只被本地 hostsim / pre_submit 读取，提交到判题平台时不需要（也不能）设置；
平台只跑 4 个源文件。

## 参考器改动（tools/radius_hostsim.py，policy=23）
- `pol_val` 增加 `'closedlocal': 23`，`--policy choices` 增加 `'closedlocal'`；
- `switch (G_POLICY)` 增加
  `case 23: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; break;`
  （= case 21 `closedg` 的闭合窗分支 + `rmlocal`，即把剔除判据从 `j==i` 换成 `(j-xb)==(i-yb)`）；
- `a.ignSame` 的策略白名单加入 `G_POLICY == 23`（否则 seg=1 时模拟器把 ignSame 清零）。

判别力自检：`closedg` 跑 v134 = `12 处不一致`，`closedlocal` 跑 v125 = `12 处不一致`
⇒ 新 policy 与旧 `closedg` 不是同一语义，门禁确实在验这一格。

## 零回归（改参考器后重跑）
- v115：`RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal` → `519 用例, 0 处不一致`
  （v115 的既有门禁本来就跑这个 policy，任务里写的 `suffix` 对应的是「后缀+无剔除」v84，不是 v115）
- v125：`RADIUS_SEG=1 RADIUS_POLICY=closedg`（**不设 BXMODE**）→ `519 用例, 0 处不一致`
## §5 提交读数（补记 2026-11-18 05:47）

| 项 | 值 |
|---|---|
| sid | `6afb9a7c6bd0f9be376398c1` |
| 提交时间 | `2026-11-17 08:06:20` |
| 用例 1 | `Pass 53.938 µs` |
| 用例 2 | `WA 0.4375 16.197 µs` |
| 用例 3–8 | `Skipped`（台账 note：`Wrong Answer`） |

> 本条为 2026-11-18 收口时从 `build/shotlog.tsv` 机械补记（原始读数见台账与 `build/overnight/FIRE_1118.md`），
> 未重新判题、未做任何换算。
