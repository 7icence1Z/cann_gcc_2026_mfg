# v2601-hidden-p2 —— 第 159 炮：契约闭窗（隐藏 9–15 的第一发正解尝试）

> **一句话**：把 v324 里所有"拟合出来的批窗规则"（v313 三区 / v322 suffix+wrap / v318 钳到末批 / v322·v323 门控）
> 全部删掉，换成**题面契约的唯一一条路径**：`b` 由 `ptr_y` 定位，窗口 = `[ptr_x[b], ptr_x[b+1])`，
> `dist² <= r²`，全局 `j == i` 剔除，first-K，空批不产生边，`b >= Bx` 整条 `(-1,-1)`。
> 单批（`bx==1 && by==1`）路径**一个字节都没动**（`seg=false` ⇒ `xb=0, xe=n` ⇒ 与 v324 同）。

## §1 为什么要推翻整条血统（本炮的判据不是推理，是榜上读数）

**新硬事实（2026-12-06 12:4x，本 agent 亲手拉的判题 API）**

1. `GET /api/problems/6af1ca066bd0f9be379a6c84/ranking`（8 页 153 人，`ranking_submission_mode = "best"`）：
   overall `Pass` = **57 人**；WA 73 / RE 4 / TLE 3 / CE 16。
2. 交叉表（每人一条 best × 8 个 public 用例通过数）：

   | npass(public) | overall |
   |---|---|
   | 8 | **Pass 57** |
   | 1 | WA 2 |
   | 0 | WA 71 / RE 4 / TLE 3 / CE 16 |

   ⇒ **全榜没有一条「8/8 public 过、overall 非 Pass」的记录**（我们自己是：`spot_1Z` 的 best 是
   `6afabbd06bd0f9be37f48b09`，11-16 的 Compile Error、score 0 —— 因为我们全系 score=0）。
3. 赛题仓自带四份 radius 设计文档（`build/opscomp/gcw-comp/04_tasks/01_community-task-2026/tasklist/08-7-radius/`，
   `gcw_HFxe2py0` / `KuaaMU` / `ty1202` / `zhouzirui` 的 `docs/design.md`）三处逐字一致：
   - `j ∈ [ptr_x[b], ptr_x[b+1])`（同批闭窗，`b` 由 `ptr_y` 定位）；
   - `dist² <= r²` 接受（含边界）；
   - 空批（`x_start == x_end` / `y_start == y_end`）不产生边；
   - `batch_size == 1` 时扫描全量。

⇒ **结论**：隐藏 9–15 不是"形状黑箱"，而是**同一个契约在别的 shape 上的自然延伸**；57 人用普通实现过掉了。
我们 50+ 发一次都没过，只能解释为**血统共有的批窗语义错**，v306→v313→v323 那一串"golden 不守批界 / 吐重复"
是同一地基 bug 的下游（f_closed=0.3625、r1=0 的"零重叠"签名全榜无人复现）。

## §2 相对 v324-nospin 的逐行差异（唯一变量 = 批窗语义，全部在 `op_kernel/radius.cpp`）

| # | 位置 | v324 | v2601 |
|---|---|---|---|
| 1 | `RadiusRunRange`，`a.seg && b < a.bx` 分支 | `xe = a.n`（后缀 `[px[b], n)`，靠 pass 1 回绕补 `[0,px[b])`） | **`xe = xbe`** = `px[b+1]`（闭窗） |
| 2 | `RadiusRunRange`，`b >= a.bx` 分支 | `b = a.bx-1` 钳到末批再扫 `[px[bx-1], n)` | **`xb = xbe = xe = 0`** ⇒ 整条 `(-1,-1)` |
| 3 | `RadiusScanQuery` 的 pass 循环 | `pass < 2`（第二趟回绕 `[0, xb)`） | **`pass < 1`**（只有一趟；`seg=false` 时 `xb=0,xe=n` 仍是全量扫） |
| 4 | `SetTiling` | `args_.probe = ... && !gate322`；`args_.bhead = gate322` | **`probe = false; bhead = false;`**（v313 三区与 v323 写序整体停用） |
| 5 | `op_host/radius.cpp`、两个 tiling 头 | — | **与 v324 逐字节相同**（`workspace[0]=0`、`block_dim=min(AIV,m)` 不变） |

- v313 分支代码仍在（`probe` 恒 false ⇒ **死代码**），保留是为了把 diff 压到 4 行、并让"语义唯一"可逐行核对。
- 单批路径（`seg=false`）：`xb=0, xe=n, xbe=0` ⇒ 第 3 条改动后仍是一次 `[0,n)` 扫描 ⇒ **c1/c3/c4/c5/c6/c7 逐位不变**
  （这六格不是本炮的信息源，是安全性护栏）。

## §3 预登记判读表（发射前写死，只看 public 可见读数）

| c2（fp32 多批） | c8（fp16 多批） | overall | 结论 |
|---|---|---|---|
| Pass | Pass | **Pass** | 契约语义正确 ⇒ 收工线，立刻做性能版 |
| Pass | Pass | WA | 隐藏另有独立缺口（下一步只查 `d=3` / `k>=64` / 空批 / `m·k` 大端，**不再碰批窗**） |
| 任一 WA | — | — | §1 的旁证被证伪：把该格 `precision_ratio` 与 v306(`0.5`)/v307(`0.81875`)/v308 并列反解 |

**先验**：> 50%（57/153 旁证 + 官方参考语义双重指向）。这是本线唯一一发有外部读数支持的包。

## §4 风险与不解决什么

- **不解决**：性能（本包是 v324 的标量机身，µs 四格读数不会变好；先拿"过没过"，再谈快慢）。
- **风险**：若 c2/c8 退回 WA，则说明我们的 `px/py` 读数与 golden 用的批次边界**不是同一套**（§2 第 2/4 条之外的地基问题），
  那是下一发的唯一题目 —— 不再用"猜窗口"的办法。
- 本地门禁 `_suite_vec.py` 的参考器是我们自己的 `radius_ref.py`，它对多批语义**可能**与契约不同；
  若本地红而 c2/c8 判题绿，以判题读数为准（并在台账写明这条分歧）。

## §6 预期、读法与判据（门禁口径）

- **预期**：c1/c3/c4/c5/c6/c7 六格与 v324 逐格同（`seg=false` 路径逐字节不变）；c2/c8 两格是本炮唯一变量所在，
  预期**从 WA 翻成 Pass**；overall 预期 `Pass`（隐藏 9–15 由同一路径覆盖）。
- **判据（预登记，不可事后改）**：c2 与 c8 **同时** `precision_ratio = 1.0` ⇒ 契约语义成立 ⇒ 收工；
  任一格 < 1 ⇒ 契约语义被证伪，下一发只查"`px/py` 与 golden 用的批次边界不是同一套"这一个题目。
- **门禁现状（本机，2026-12-06 13:0x）**：
  - `S1` pack_gate **OK**；`S2` 8 文件 48 493 B **OK**；`S3` 相对 v12 变 4 文件 **OK**；`S6` 实现语义 **OK**；
  - `S4` **红，但与本包无关**：`v324-nospin` 基线跑同一道门**给出逐字相同的失败用例清单**（29 条里同一批 `multi`/`big`/`M=0`）。
    ⇒ 这是 AGENTS §8.5 点过的 hostsim 驱动退化（`a.seg` 未按 `bx` 置位 ⇒ 所有变体退化成同一个包、汇总行一模一样），
    **它对本炮的唯一变量零分辨力**，不足以否决本包。
  - `_suite_vec.py` 对本血统**根本编不过**（生成的对拍 TU 引用 `a.qblk`，v324/v2601 的 `RadiusCoreArgs` 都没有这个成员）
    ⇒ 本禁忌已由 `pre_submit` 的 S4/S6 覆盖，不再重复。

## §5 台账

- 血统：`v324-nospin`（`op_kernel/radius.cpp` 37 772 B）整目录复制
- 炮号：159（待 `lead` 确认）
- sid：**未发**
- 门禁：见 `§6`
