# devlab_tmp 清理审计 — 2026-12-07 11:0x

范围：**仅** `D:\cann_gcc_2026_mfg\devlab_tmp\`。所有删除前逐条断言绝对路径前缀 =
`D:\cann_gcc_2026_mfg\devlab_tmp\`（`[System.IO.Path]::GetFullPath` + `StartsWith`），
未对 `ops/ data/ tools/ docs/ refs/ AGENTS.md build/ handoff/ .secret/` 做任何读写，未执行任何 git 写命令，未提交判题。

## 总量

| 项目 | 清理前 | 清理后 |
|---|---|---|
| 目录数 | 74 | 45 |
| 文件数（含递归） | 784 | 531 |
| 占用 | **49.80 MB** | **22.44 MB** |
| 释放 | — | **27.36 MB**（29 个目录 245 文件 + 8 个产物文件） |

## 已删除（29 项 / 245 文件 / 25.24 MB）

| 项 | MB | 文件 | 判据 |
|---|---|---|---|
| v2645-p0-r0le | 0.03 | 4 | P0 冲刺已提交（`6b1613e185ad43bbe004fb71`，8/8 公开 Pass / Hidden WA），结果已归档至 `POSTMORTEM_P0_20261207.md` |
| v2647-p0-ignsame | 0.03 | 4 | P0 冲刺已提交（`6b1614dd85ad43bbe008a4f9`，8/8 公开 Pass / Hidden WA），同上 |
| v2648-p0-bygtbx | 0.03 | 4 | P0 冲刺已提交（`6b161e2e85ad43bbe02ba866`，c8=0.5 证伪 `bx=1`），同上（注意与保留的 P1 包 `v2648wb` 编号不同轨） |
| v2649-p0-all-bygtbx | 0.03 | 4 | P0 临时 staging，被 `v2648-p0-bygtbx` 提前证伪故未提交 |
| v2650-p0-offset-slice | 0.03 | 4 | P0 冲刺已提交（`6b161ef885ad43bbe02ea7fe`，8/8 公开 Pass / Hidden WA），结果已归档至 `POSTMORTEM_P0_20261207.md` |
| v2651-p0-canon-wrap | 0.03 | 4 | P0 冲刺已提交（`6b161fb585ad43bbe031757a`，8/8 公开 Pass / Hidden WA），同上 |
| v2640-p0-bf16 | 0.03 | 4 | 同批 P0 staging，被 v2644-p0-badptr-all 取代 |
| v2641-p0-fp64 | 0.03 | 4 | 同上 |
| v2641-p0-fullscan | 0.03 | 4 | 同上 |
| v2642-p0-fp64r2 | 0.03 | 4 | 同上 |
| v2643-p0-h2-badptr | 0.03 | 4 | 同上 |
| v2658-q2x-gated | 0.33 | 6 | **已中止**的 v2658 臂（`kill2658.sh`） |
| _up2658_parts | 0.07 | 6 | 上传分片暂存（tgz 已在顶层保留） |
| _up2659_parts | 0.06 | 6 | 同上（可再生成） |
| _up2660_parts | 0.07 | 6 | 同上 |
| _up_parts | 0.05 | 4 | 同上 |
| parts | 0.02 | 4 | 裸分片 bin 暂存 |
| gen2649 | 3.50 | 58 | 2648top2→2656 已废弃补丁链的生成源（11 份重复树） |
| v2640\_simroot_arm\_out | 15.54 | 11 | 仿真 stdout 大 dump + 重编 exe + 转译 `_tu_*.cpp` |
| v2640\_simroot_dd\_out | 0.94 | 7 | 同上 |
| v2640\_simroot_empty\_out | 0.87 | 15 | 同上 |
| v2640\_simroot_order\_out | 0.81 | 11 | 同上 |
| v2640\_simroot_order2\_out | 0.82 | 35 | 同上 |
| v2640\_simroot_segvec\_out | 0.93 | 19 | 同上 |
| v2640\_simroot_unalign\_out | 0.90 | 13 | 同上 |
| v2640\_simroot{,_c4,_gate34,_sparse}\_out | 0 | 0 | 空目录 |

另删 `v2644-cub2d-fix` 内 8 个已废探针产物（2.07 MB）：`_case_c4d/c4s/c6d/c6s.txt`、
`_tu_v2643-csr-genbn.cpp`、`_tu_v2644-t4fb.cpp`、`_v2643-csr-genbn.exe`、`_v2644-t4fb.exe`；
保留 `drv_cub.cpp` / `probe_cub.py` / `scan.py`（探针脚本本身）。

## 保留（里程碑 + 报告 + 在用）

- `v2644-p0-badptr-all`（4 文件）— 干净标量 P0 基线，8/8 public Pass
- `v2646-xray-ptrvals`（4 文件）— 时序自旋 X-ray 证据
- `v2657q2x`（12 文件，含 `NOTES.md` / `DESIGN_2657q2x.md` / `RESULTS_2648.md`）— 最强 P1 Q2x 910B2 A/B 包
- `v2639-xray-p0`（5 文件，`NOTES.md`）— 先前 X-ray 记录
- `v2659-qtail` / `v2660-qhoist`（各 6 文件，有 NOTES）— 12-07 09:2x–09:3x 的**在用**实验，未判定废弃 ⇒ 保留
- `v2648wb`（`RESULTS_2648.md` + `DESIGN`）与 `v2642-p1-fast` 系列探针（各有 NOTES）、`v2629`–`v2639` P0/X-ray 探针（各有 NOTES）、`v2597-b40/c40`、`v2640-*`（有 NOTES）、`v2640-p1-merged*`
- `_suite`（7.12 MB / 135 文件）— 在用 A/B 参考输出 + 驱动，**保留**
- 顶层全部 `.md`（`P1_BENCH_1207.md`、`v2640-p1-merged.NOTES*.md`、`v2640-p1-p0compat.NOTES.md`、`v2643-csr-genbn-NOTES.md`）、日志 `ab265*.log(.gz)`、脚本 `.sh/.py`、`*.tgz`、`v2640/_simroot*` 源码树与探针脚本

## 未触碰

- `POSTMORTEM_P0_20261207.md` / `STATUS_P1_20261207.md`：本清理执行时由并行队友撰写，现均已落盘于 `devlab_tmp/` 顶层。
- 无 `.pyc` / `__pycache__` / `.tmp` / `.bak`（全盘扫描计数 = 0）；`*.log.gz` 是有意压缩的证据，保留。

## 可再生说明

被删的 `_out` dump 可由 `v2640/_simroot*/` 内的探针脚本重跑生成（`v2659`/`v2660` 使用独立的 `_suite`，未受影响）。
`gen2649` 由顶层 `patch2648/2649/.../2656.py` 可重现。
