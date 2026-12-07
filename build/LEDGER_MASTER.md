# LEDGER_MASTER —— 全仓发炮台账合并（逐格 µs）

> 生成脚本：`build/ledger_merge.py`（只读既有台账，只新增本文件与 `LEDGER_MASTER.tsv`）。
> 一行 = 一个 `(sid, case)` 读数；**同一 `(sid, case)` 在不同台账里数值不同则全部保留**，
> 用 `source_file` + `source_line` 定位，不挑选、不平均、不插值。
> 时间统一为 `YYYY-MM-DD HH:MM`（本地 UTC+8）；原始时间串可在 `source_file:source_line` 逐字回读。
> `score` 列 = 该台账给的该 sid **均分**（不是逐格分）；空白 = 该台账未给均分。
> `us` 列 = 该行 case 的 µs 读数；`status` = 台账原文，后附 `[PROBE]` / `[INVALID]`。

## §0 口径与总计

- 抽出读数行：**9208**；不同 sid：**556**；来源文件：**18**。
- `(sid, case)` 冲突：原始 **499** 对；其中实质冲突（极差 >0.02 µs）**6** 对，其余是 2 位小数转抄。
- `[PROBE]` 行：**1078**；`[INVALID]` 行：**12**。
- 判据：`score = 100/(1+ln(t/tbest)/ln1.5)`，`tbest` 是跑步机 ⇒ 本表只比 µs，不把分数当能力。
- 基线（§3 的 now）：`v2401-c3grid` / `6b123a2b85ad43bbe0ae2ecd` / 12-04 12:01，逐格来自 `build/_histmin.py:81`。

## §1 台账清单（每个来源的行数 / sid 数 / 时间跨度 / 逐格数组 / 冲突）

| 来源文件 | 读数行 | sid 数 | 时间跨度（本地） | 逐格数组 | 实质冲突 (sid,case) 数 |
|---|---:|---:|---|---|---:|
| build/shotlog.tsv | 1632 | 400 | 2026-11-17 00:30 → 2026-11-29 23:52 | Y | 6 |
| build/revive-ledger/shotlog.snapshot.tsv | 1293 | 356 | 2026-11-17 00:30 → 2026-11-25 20:35 | Y | 4 |
| build/revive-ledger/ledger.csv | 1385 | 374 | 2026-11-17 00:30 → 2026-11-25 20:35 | Y | 4 |
| build/cellmix/shots_full.tsv | 985 | 225 | 2026-11-17 00:30 → 2026-11-22 16:37 | Y | 0 |
| build/v2220_dropped_wins/_scan/shots_scored.tsv | 743 | 105 | 2026-11-28 22:59 → 2026-12-02 19:23 | Y | 2 |
| build/v2220_dropped_wins/_scan/cells.tsv | 1776 | 222 | 2026-11-19 19:43 → 2026-11-29 23:52 | Y | 5 |
| build/retro/ledger_compact.tsv | 148 | 79 | 2026-11-17 00:30 → 2026-11-18 15:51 | partial(2) | 0 |
| build/T109_LEDGER.md | 40 | 5 | 2026-12-03 13:15 → 2026-12-03 17:15 | Y | 0 |
| build/DAY_20261203_TABLE.md | 80 | 10 | 2026-12-03 13:15 → 2026-12-03 19:32 | Y | 0 |
| build/LAST100_BEST_BY_CASE.md | 632 | 79 | 2026-11-30 05:43 → 2026-12-03 12:42 | Y | 0 |
| build/v2211_audit/PLATFORM_LEDGER_1202.md | 61 | 8 | 2026-12-01 15:11 → 2026-12-02 18:34 | Y | 0 |
| build/overnight/LEDGER_1130.md | 105 | 14 | 2026-11-30 10:22 → 2026-11-30 20:17 | Y | 0 |
| build/OVERNIGHT_SUMMARY_1203.md | 32 | 4 | 2026-12-03 06:06 → 2026-12-03 11:53 | Y | 0 |
| build/HIDDEN_CASES_PLAYBOOK.md | 192 | 24 | 2026-11-28 16:52 → 2026-11-29 13:13 | Y | 0 |
| build/POSTMORTEM_1204.md | 40 | 5 | 2026-12-03 19:32 → 2026-12-04 01:50 | Y | 0 |
| build/VERDICTS_1204.md | 40 | 5 | 2026-12-04 01:50 → 2026-12-04 08:54 | Y | 0 |
| build/OVERNIGHT_1204_STATUS.md | 16 | 2 | 2026-12-04 09:55 → 2026-12-04 10:56 | Y | 0 |
| build/_histmin.py | 8 | 1 | 2026-12-04 12:01 → 2026-12-04 12:01 | Y | 0 |

**未作为逐行读数、只用于元数据或交叉核对的文件**：

| 文件 | 用途 / 为什么没有逐行读数 |
|---|---|
| `build/shots_pending.tsv` | 620+ 行发射元数据（pkg/sid/note/时间）；提供 sid→pkg/时间映射，不产生 µs 行；该文件 621 行里 **0 个空 sid**，从未发射的包另见 §5.3。 |
| `build/shots_pending.bak.tsv` | 同上，备份；不重复计入。 |
| `build/v2220_dropped_wins/_scan/records.md` | 逐格历史最低 + 包级汇总，**不是逐炮行**；仅用于 §2 交叉核对。 |
| `build/v2220_dropped_wins/_scan/packages.tsv` | 包元数据/`未发` 标志；用于 §5 的过期 `未发` 检查。 |
| `build/v2220_dropped_wins/_scan/name_join.tsv` | 包名映射，11 行；无读数。 |
| `build/v2220_dropped_wins/_scan/ab_vs_mainline.tsv` | 百分比 A/B，不是 µs 读数；不并入。 |
| `build/v2220_dropped_wins/_scan/unread.tsv` | 未读 sid 清单；用于 §5 缺口核对。 |
| `build/revive-numu/_shotlog_dump.tsv` | **排除**：紧凑 `8=S`/`8=P@...` 被误写成 `c7=8.000`（真 c8 在其后），与 `ledger.csv` 冲突；保留在清单外并在 §5 说明。 |
| `build/v2220_dropped_wins/_scan/pkg_with_readings.tsv` | 9 行包级索引；无逐炮读数。 |

**实质冲突最大的 `(sid, case)`（前 8 对，极差 >0.02 µs；全部行都保留在 TSV）**：

| sid | case | 不同 µs | 极差 µs | 来源 |
|---|---|---|---:|---|
| 6b0c411585ad43bbe07137f9 | c2 | 7.050 / 35.830 | 28.780 | build/shotlog.tsv<br>build/v2220_dropped_wins/_scan/cells.tsv<br>build/v2220_dropped_wins/_scan/shots_scored.tsv |
| 6b04395585ad43bbe0d7fe5d | c2 | 7.147 / 32.610 | 25.463 | build/revive-ledger/ledger.csv<br>build/revive-ledger/shotlog.snapshot.tsv<br>build/shotlog.tsv<br>build/v2220_dropped_wins/_scan/cells.tsv |
| 6b043a4585ad43bbe0dacab3 | c2 | 7.883 / 32.610 | 24.727 | build/revive-ledger/ledger.csv<br>build/revive-ledger/shotlog.snapshot.tsv<br>build/shotlog.tsv<br>build/v2220_dropped_wins/_scan/cells.tsv |
| 6b043a4585ad43bbe0dacab3 | c1 | 9.297 / 30.553 | 21.256 | build/revive-ledger/ledger.csv<br>build/revive-ledger/shotlog.snapshot.tsv<br>build/shotlog.tsv<br>build/v2220_dropped_wins/_scan/cells.tsv |
| 6b04395585ad43bbe0d7fe5d | c1 | 9.440 / 30.603 | 21.163 | build/revive-ledger/ledger.csv<br>build/revive-ledger/shotlog.snapshot.tsv<br>build/shotlog.tsv<br>build/v2220_dropped_wins/_scan/cells.tsv |
| 6b0c065185ad43bbe0be64c2 | c1 | 7.400 / 7.820 | 0.420 | build/shotlog.tsv<br>build/v2220_dropped_wins/_scan/shots_scored.tsv |

## §2 每格历史最优（已排除 `[PROBE]` / `[INVALID]`）

筛选条件：`status` 以 `Pass` 开头、无 `[PROBE]`/`[INVALID]`、同一 sid 取最小 µs。
**同炮 c1/c2 是窗口标尺**：若最优格的 c2 同时很低，说明那发撞上了好窗口，不能只读单格。

| case | best µs | pkg | sid | date（本地） | 同炮 c1 | 同炮 c2 |
|---|---:|---|---|---|---:|---:|
| c1 | 6.824 | v2189-host-qabstar | 6b0fa8eb85ad43bbe08f3a86 | 2026-12-02 13:13 | 6.824 | 7.113 |
| c2 | 6.440 | v2010-all8-unblock | 6b0bd0bd85ad43bbe0183883 | 2026-11-29 15:14 | 7.317 | 6.440 |
| c3 | 60.386 | v2188-c3-bulkarm | 6b0f9a4d85ad43bbe05adf9e | 2026-12-02 12:10 | 7.150 | 7.384 |
| c4 | 411.765 | v2185-us4-tu-pipe | 6b0f901d85ad43bbe0385102 | 2026-12-02 11:27 | 7.083 | 7.153 |
| c5 | 191.434 | v2185-us4-tu-pipe | 6b0f901d85ad43bbe0385102 | 2026-12-02 11:27 | 7.083 | 7.153 |
| c6 | 178.420 | v2328-us4-b10 | 6b110ce785ad43bbe08b87d3 | 2026-12-03 14:32 | 7.210 | 7.031 |
| c7 | 7.057 | v2202-c5-cidfold | 6b0fd26a85ad43bbe02bc0ab | 2026-12-02 16:10 | 6.890 | 7.097 |
| c8 | 6.817 | v2202-c5-cidfold | 6b0fd26a85ad43bbe02bc0ab | 2026-12-02 16:10 | 6.890 | 7.097 |

**每格 top-5 候选（同 sid 去重；含第二名的差距，便于判断是否“同带”）**：

| case | rank | µs | pkg | sid | date（本地） | 落后第一名 µs |
|---|---:|---:|---|---|---|---:|
| c1 | 1 | 6.824 | v2189-host-qabstar | 6b0fa8eb85ad43bbe08f3a86 | 2026-12-02 13:13 | 0.000 |
| c1 | 2 | 6.853 | v2102-c3-csr-unlock | 6b0d5fa985ad43bbe099d529 | 2026-11-30 19:36 | 0.029 |
| c1 | 3 | 6.890 | v2202-c5-cidfold | 6b0fd26a85ad43bbe02bc0ab | 2026-12-02 16:10 | 0.066 |
| c1 | 4 | 6.930 | v2136-c2-thin-unlock | 6b0e733b85ad43bbe08f4fe4 | 2026-12-01 15:11 | 0.106 |
| c1 | 5 | 6.940 | v2104-combo-c3c6-csr | 6b0d696185ad43bbe0b9ed0b | 2026-11-30 20:17 | 0.116 |
| c2 | 1 | 6.440 | v2010-all8-unblock | 6b0bd0bd85ad43bbe0183883 | 2026-11-29 15:14 | 0.000 |
| c2 | 2 | 6.570 | v2088-t16-combo | 6b0d02d185ad43bbe0714e63 | 2026-11-30 13:00 | 0.130 |
| c2 | 3 | 6.583 | v1923-dma-tiling | 6b0ab6e085ad43bbe0181548 | 2026-11-28 19:11 | 0.143 |
| c2 | 4 | 6.593 | v2324-csr-qbatch | 6b110b9385ad43bbe0865d53 | 2026-12-03 14:26 | 0.153 |
| c2 | 5 | 6.597 | v2023-csr-turbo | 6b0bfdfa85ad43bbe0a521f9 | 2026-11-29 18:27 | 0.157 |
| c3 | 1 | 60.386 | v2188-c3-bulkarm | 6b0f9a4d85ad43bbe05adf9e | 2026-12-02 12:10 | 0.000 |
| c3 | 2 | 60.751 | v2227-c4c5-newarch | 6b103a9685ad43bbe0b09ac7 | 2026-12-02 23:34 | 0.365 |
| c3 | 3 | 61.128 | v2157-c6-csr-optc | 6b0f158585ad43bbe0d861fd | 2026-12-02 02:44 | 0.742 |
| c3 | 4 | 61.392 | v2144-c3-break | 6b0ea21f85ad43bbe031ac56 | 2026-12-01 18:31 | 1.006 |
| c3 | 5 | 61.400 | v2221-s4pack-c4dma | 6b102ab685ad43bbe0760ce8 | 2026-12-02 22:27 | 1.014 |
| c4 | 1 | 411.765 | v2185-us4-tu-pipe | 6b0f901d85ad43bbe0385102 | 2026-12-02 11:27 | 0.000 |
| c4 | 2 | 413.177 | v2142-c4-break | 6b0e9e0585ad43bbe0238844 | 2026-12-01 18:14 | 1.412 |
| c4 | 3 | 413.348 | v2227-c4c5-newarch | 6b103a9685ad43bbe0b09ac7 | 2026-12-02 23:34 | 1.583 |
| c4 | 4 | 413.372 | v2217-c4c5-ignlane | 6b0fff9585ad43bbe0d196a2 | 2026-12-02 19:23 | 1.607 |
| c4 | 5 | 413.466 | v2144-c3-break | 6b0ea21f85ad43bbe031ac56 | 2026-12-01 18:31 | 1.701 |
| c5 | 1 | 191.434 | v2185-us4-tu-pipe | 6b0f901d85ad43bbe0385102 | 2026-12-02 11:27 | 0.000 |
| c5 | 2 | 193.497 | v2151-c6-ub2d-safe | 6b0edfa485ad43bbe0125715 | 2026-12-01 22:54 | 2.063 |
| c5 | 3 | 194.153 | v2221-s4pack-c4dma | 6b102ab685ad43bbe0760ce8 | 2026-12-02 22:27 | 2.719 |
| c5 | 4 | 194.161 | v2167-c4-ignlane | 6b0f5db385ad43bbe09b37a5 | 2026-12-02 07:52 | 2.727 |
| c5 | 5 | 194.194 | v2136-c2-thin-unlock | 6b0e733b85ad43bbe08f4fe4 | 2026-12-01 15:11 | 2.760 |
| c6 | 1 | 178.420 | v2328-us4-b10 | 6b110ce785ad43bbe08b87d3 | 2026-12-03 14:32 | 0.000 |
| c6 | 2 | 179.860 | v2220-harvest-pack | 6b101e6185ad43bbe0458984 | 2026-12-02 21:34 | 1.440 |
| c6 | 3 | 179.890 | v2244-us4-combo | 6b104b5985ad43bbe0f3614b | 2026-12-03 00:46 | 1.470 |
| c6 | 4 | 180.017 | v2141-c6-vec | 6b0e8e7a85ad43bbe0ee30b2 | 2026-12-01 17:08 | 1.597 |
| c6 | 5 | 180.190 | v2234-s5evt-fix | 6b10435c85ad43bbe0d299ff | 2026-12-03 00:12 | 1.770 |
| c7 | 1 | 7.057 | v2202-c5-cidfold | 6b0fd26a85ad43bbe02bc0ab | 2026-12-02 16:10 | 0.000 |
| c7 | 2 | 7.073 | v2192-ms-tail3del | 6b0fb39b85ad43bbe0b92280 | 2026-12-02 13:58 | 0.016 |
| c7 | 3 | 7.077 | v2323-v2202-best | 6b11060585ad43bbe0723c3c | 2026-12-03 14:02 | 0.020 |
| c7 | 4 | 7.080 | v2141-c6-vec | 6b0e8e7a85ad43bbe0ee30b2 | 2026-12-01 17:08 | 0.023 |
| c7 | 5 | 7.157 | v2136-c2-thin-unlock | 6b0e733b85ad43bbe08f4fe4 | 2026-12-01 15:11 | 0.100 |
| c8 | 1 | 6.817 | v2202-c5-cidfold | 6b0fd26a85ad43bbe02bc0ab | 2026-12-02 16:10 | 0.000 |
| c8 | 2 | 6.873 | v2010-all8-unblock | 6b0bd0bd85ad43bbe0183883 | 2026-11-29 15:14 | 0.056 |
| c8 | 3 | 6.913 | v2090-f3-s24-scalar | 6b0d2e8f85ad43bbe0fc5f56 | 2026-11-30 16:06 | 0.096 |
| c8 | 4 | 6.917 | v2335-us4-fma | 6b11536185ad43bbe080b535 | 2026-12-03 19:32 | 0.100 |
| c8 | 5 | 6.930 | v2165-cidvec-base | 6b0f322485ad43bbe02a181c | 2026-12-02 04:46 | 0.113 |

> ⚠️ c8 的 `6.817` 来自 `v2202` 12-02 那一发；同一份代码 12-04 01:20 复测为 `7.114`
> （+0.297 µs，见 §4）⇒ **这个历史最优不可复现**，不要当成稳定能力。

> c6 的 `178.420` 来自 `v2328-us4-b10`（8/8 Pass）；`v2178-c6-bisect-s2` 的
> `102.671` 只有 5/8、且是 c6 bisect 仪器，按 `[PROBE]` 排除，**不是产能读数**。

## §3 每格与「now」的差距（baseline = 12-04 12:01 `v2401-c3grid`）

`gap = (baseline − best) / best × 100%`；正 = baseline 比历史最优慢（退步），负 = baseline 已是最优。

| case | baseline µs | best µs | gap | 绝对差 µs | 判定 | 备注 |
|---|---:|---:|---:|---:|---|---|
| c1 | 7.610 | 6.824 | +11.52% | +0.786 | 退步 | 超出重复性 |
| c2 | 7.053 | 6.440 | +9.52% | +0.613 | 退步 | 超出重复性 |
| c3 | 67.948 | 60.386 | +12.52% | +7.562 | 退步 |  |
| c4 | 420.812 | 411.765 | +2.20% | +9.047 | 退步 |  |
| c5 | 197.771 | 191.434 | +3.31% | +6.337 | 退步 |  |
| c6 | 183.340 | 178.420 | +2.76% | +4.920 | 退步 |  |
| c7 | 7.217 | 7.057 | +2.27% | +0.160 | 退步 | 在重复性内 |
| c8 | 7.377 | 6.817 | +8.21% | +0.560 | 退步 | 超出重复性 |

**结论：8/8 格为「退步」**。当前基线没有任何一格处在历史最优；c1/c2/c3/c8 的差距最大。

## §4 同包 / 同代码 A/A 记录：真实窗口噪声

同一 pkg（或明确同一代码）发了 ≥2 次时，逐格相减。片段间隔越短，越接近纯窗口噪声。

| A/A 对 | 间隔 | c1 Δ | c2 Δ | c3 Δ | c4 Δ | c5 Δ | c6 Δ | c7 Δ | c8 Δ | mean|Δ| | max|Δ| |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| v2202 12-02 → v2202 12-04 (0-line A/A) | 33.2 h | +0.090 | -0.093 | +1.978 | -1.092 | +1.428 | -3.286 | +0.130 | +0.297 | 1.049 | 3.286 |
| v2202 12-02 → v2323-v2202-best | 21.9 h | +0.460 | -0.107 | +2.228 | -5.845 | +3.211 | -4.406 | +0.020 | +0.246 | 2.065 | 5.845 |
| v2189 #1 → #2 (same code, 13 min) | 13 min | +0.330 | +0.284 | +2.307 | +6.750 | -0.023 | -0.543 | +0.193 | +0.217 | 1.331 | 6.750 |
| v2310 03:49 → 03:53 (same pkg, 4 min) | 4 min | -0.064 | -0.040 | +0.685 | +5.955 | +3.423 | +2.813 | -0.106 | -0.320 | 1.676 | 5.955 |
| v591-refire (same pkg) | 7 min | -3.244 | -1.657 | — | — | — | — | — | — | 2.450 | 3.244 |
| v587-bd4 (same pkg) | 9 min | +0.696 | +8.050 | — | — | — | — | — | +3.727 | 4.158 | 8.050 |
| v598-bd20mix (same pkg) | 10 min | +11.540 | +8.810 | — | — | — | — | — | +5.250 | 8.533 | 11.540 |
| v470-uball (same pkg) | 11 min | +3.214 | +6.040 | +3.426 | +3.320 | +2.807 | +2.913 | +0.176 | -0.420 | 2.789 | 6.040 |
| v2142-c4-break (same pkg) | 27 min | +0.440 | +0.003 | +1.246 | +8.148 | +0.903 | -1.317 | -0.213 | -0.031 | 1.538 | 8.148 |
| v723-qcells-nofp16d2 (same pkg) | 30 min | -0.470 | -0.017 | +2.427 | +3.014 | -4.904 | -6.944 | -0.427 | -0.356 | 2.320 | 6.944 |
| v725-qcells-ngate (same pkg) | 30 min | +0.510 | +0.240 | -8.531 | +321.952 | +0.654 | +2.509 | +0.570 | +0.436 | 41.925 | 321.952 |
| v731-qcells-ncfromm (same pkg) | 30 min | -0.053 | -0.283 | +1.891 | +0.593 | +548.095 | -8.048 | -0.160 | -0.134 | 69.907 | 548.095 |
| v732-qcells-nc80 (same pkg) | 30 min | -0.107 | -0.147 | -0.220 | -77.635 | -571.514 | +4.700 | +0.030 | -0.343 | 81.837 | 571.514 |
| v735-qcells-ncby-n (same pkg) | 30 min | +0.157 | -0.123 | -0.266 | +59.248 | -53.998 | +1.586 | -0.103 | -0.270 | 14.469 | 59.248 |
| v735-qcells-ncby-n (same pkg) | 30 min | -0.150 | -0.033 | -1.375 | -93.620 | -3.254 | +9.053 | -0.050 | -0.026 | 13.445 | 93.620 |
| v735-qcells-ncby-n (same pkg) | 30 min | +0.070 | +0.084 | -0.556 | -0.047 | -2.197 | -2.128 | +0.153 | +0.390 | 0.703 | 2.197 |
| v735-qcells-ncby-n (same pkg) | 30 min | +0.090 | +0.026 | -0.257 | +3.596 | +1.830 | -0.357 | +0.100 | -0.207 | 0.808 | 3.596 |
| v854-gateA (same pkg) | 30 min | +0.094 | +0.034 | +6.142 | +3.407 | +5.274 | +0.056 | +0.323 | -0.120 | 1.931 | 6.142 |
| v702-q3way (same pkg) | 39 min | +0.447 | +0.710 | +3.360 | -6.427 | -7.914 | -2.146 | +0.474 | +0.217 | 2.712 | 7.914 |
| v735-qcells-ncby-n (same pkg) | 60 min | -0.184 | -0.074 | +2.285 | +11.715 | -0.813 | +2.121 | -0.193 | -0.160 | 2.193 | 11.715 |
| v850-cells-pair (same pkg) | 60 min | +0.446 | +0.283 | -7.925 | +0.734 | -9.237 | +4.126 | +0.230 | +0.460 | 2.930 | 9.237 |
| v854-gateA (same pkg) | 60 min | -0.057 | +0.306 | -5.375 | +3.427 | -3.994 | +0.701 | -0.107 | +0.090 | 1.757 | 5.375 |
| v464-burstgrid (same pkg) | 73 min | +0.062 | +0.047 | +1.357 | -0.485 | -0.995 | +1.328 | +1.060 | -0.068 | 0.675 | 1.357 |
| v236-dgeneric (same pkg) | 3.3 h | +4.431 | — | — | — | — | — | — | — | 4.431 | 4.431 |
| v848-clamp-gridpair (same pkg) | 4.0 h | +0.010 | -0.307 | +0.973 | +10.644 | +0.650 | +2.220 | +0.117 | +0.313 | 1.904 | 10.644 |
| v2167-c4-ignlane (same pkg) | 4.1 h | -0.040 | +0.147 | -0.888 | -2.880 | -1.189 | +2.428 | +0.207 | +0.597 | 1.047 | 2.880 |
| v218-wrapscan (same pkg) | 6.0 h | +3.657 | — | — | — | — | — | — | — | 3.657 | 3.657 |
| v115-suffixlocal (same pkg) | 8.8 h | +7.528 | — | — | — | — | — | — | — | 7.528 | 7.528 |

**同包短间隔（≤30 min）连发的逐格绝对漂移（只统计有 8 格的配对）**：
大于 30 min 的配对已从本汇总剔除——那期间代码本身会变，不能当窗口噪声。

| case | 平均有符号 Δ | 平均 |Δ| | 中位 |Δ| | 最大 |Δ| | 配对数 |
|---|---:|---:|---:|---:|---:|
| c1 | +0.312 | 0.442 | 0.150 | 3.214 | 13 |
| c2 | +0.467 | 0.566 | 0.084 | 6.040 | 13 |
| c3 | +0.532 | 2.256 | 1.375 | 8.531 | 13 |
| c4 | +18.822 | 45.176 | 5.955 | 321.952 | 13 |
| c5 | -5.608 | 92.221 | 3.254 | 571.514 | 13 |
| c6 | +0.330 | 3.305 | 2.509 | 9.053 | 13 |
| c7 | +0.037 | 0.200 | 0.160 | 0.570 | 13 |
| c8 | -0.091 | 0.252 | 0.270 | 0.436 | 13 |

> ⚠️ `v725` / `v731` / `v732` 的 c4/c5 出现 **+321.952 / +548.095 / −571.514 µs** 级差，
> 这不是窗口噪声，而是同一包名下的代码/输入变了（或某发走了不同分支）⇒ 噪声带看**中位 |Δ|**，
> 平均值只用来暴露异常。短间隔 8 格配对的中位 |Δ| 才是可用的窗口噪声量级。

### §4.1 `v2202-c5-cidfold` 的 0 行 A/A（12-02 16:10 vs 12-04 01:20）

| case | 12-02 µs | 12-04 µs | Δ（后−前） |
|---|---:|---:|---:|
| c1 | 6.890 | 6.980 | +0.090 |
| c2 | 7.097 | 7.004 | -0.093 |
| c3 | 63.061 | 65.039 | +1.978 |
| c4 | 421.185 | 420.093 | -1.092 |
| c5 | 196.500 | 197.928 | +1.428 |
| c6 | 191.500 | 188.214 | -3.286 |
| c7 | 7.057 | 7.187 | +0.130 |
| c8 | 6.817 | 7.114 | +0.297 |

**逐格结论**：8 格中 **5 格变慢、3 格变快**；平均有符号 Δ = **-0.068 µs**，平均 |Δ| = **1.049 µs**，最大 |Δ| = **3.286 µs**。

**明确判断：`39.13` 是窗口/跑步机运气，不是能力。** 理由：
1. 同一份代码（0 行改动）两天后复测，8 格 Δ 的**符号不一致**：c3 `+1.978` / c5 `+1.428` 变慢，c6 `-3.286` / c4 `-1.092` 变快，c1/c7/c8 小幅变慢，c2 变快。没有一致的机制方向。
2. 同一代码的分数从 `39.13` 掉到 `38.46`（−0.67），但逐格平均 Δ 只有 `-0.068 µs` ⇒ **分数变化来自 ms 格逐格漂移（c3/c5/c6 各 1–3 µs）叠加 `tbest` 跑步机；逐格没有单向变慢，所以不能把 39.13 当能力上限**。
3. `v2323-v2202-best` 12-03 14:02 复测的 8 格（`7.350 / 6.990 / 65.289 / 415.340 / 199.711 / 187.094 / 7.077 / 7.063`）与 12-02 的差也是**c3/c5 变慢、c4/c6 变快**的同一窗口指纹（见上表）⇒ 不是单发偶然。
4. `v2189` 的两次同码发射只隔 13 分钟，c4 就漂 `+6.750 µs`、c3 `+2.307 µs`（见上表）
   ⇒ ms 格的“几 µs”差异在同窗口内都不可当机制证据。

**可复现的能力区间**：`v2202` 这一族在 12-03/12-04 的重复读数落在 **38.19–38.46 均分**、µs 四格约 `6.98–7.35 / 6.99–7.10 / 7.06–7.19 / 7.06–7.11`；
`39.13`（以及 `shots_scored.tsv` 的 `39.38`）是单次好窗口 + 当时 `tbest` 的合成，不能当能力上限。

> 另：`v2202` 12-02 的 c2 是 `7.097`，不是某些旧文档里 `6.570`；`6.570` 是 `v2088` 的 c2，
> 被误拼进 `v2202` 的“全格最优”复合数组。本表按实际 shot 行取数，故 §2 的同炮 c2 与 §4 的 Δ 都已改正。

## §5 数据完整性与 TODO

### §5.1 有分数但缺逐格读数的 sid

| sid | 台账分数 | 已抽出格数 |
|---|---|---:|
| 6b0b060885ad43bbe0071d26 | 31.54 | 6/8 |
| 6b0b664885ad43bbe0effb09 | 43.55 | 2/8 |
| 6b0b741985ad43bbe00db65c | 30.40 | 6/8 |
| 6b0b7b2d85ad43bbe01dd001 | 31.51 | 6/8 |
| 6b0b9f2d85ad43bbe0805d76 | 46.39 | 2/8 |
| 6b0bdef585ad43bbe044fbc2 | 44.00 | 3/8 |
| 6b0c065185ad43bbe0be64c2 | 47.22 / 7.40 | 3/8 |
| 6b0c5fdf85ad43bbe0d1e2f4 | 55.30 | 1/8 |
| 6b0ceec785ad43bbe034c22f | 36.09 | 5/8 |
| 6b0d1f5885ad43bbe0cc855b | 39.01 | 4/8 |
| 6b0dd96885ad43bbe0fecc99 | 46.06 | 2/8 |
| 6b0e178385ad43bbe07edcf9 | 37.68 | 5/8 |
| 6b0e3f4485ad43bbe0e7c9b2 | 46.45 | 2/8 |
| 6b0ed8a785ad43bbe0f80bd7 | 56.53 | 1/8 |
| 6b0f1c9b85ad43bbe0ee825a | 36.18 | 5/8 |

- 共 **25** 个 sid 有分数但不足 8 格；前 15 个见上表。最典型：`v2178-c6-bisect-s2`
  只有 6 格（c7/c8 缺）且 5/8 Pass；它的 c6 `102.671` 是 c6 bisect 仪器，已按 `[PROBE]` 排除。

### §5.2 只有一个来源的读数

- `(sid, case)` 只有一个 `source_file` 的：**798 / 3417**（23.4%）。

| sid | case | 唯一来源 |
|---|---|---|
| 6b1196a185ad43bbe0856f71 | c1 | build/POSTMORTEM_1204.md |
| 6b1196a185ad43bbe0856f71 | c2 | build/POSTMORTEM_1204.md |
| 6b1196a185ad43bbe0856f71 | c3 | build/POSTMORTEM_1204.md |
| 6b1196a185ad43bbe0856f71 | c4 | build/POSTMORTEM_1204.md |
| 6b1196a185ad43bbe0856f71 | c5 | build/POSTMORTEM_1204.md |
| 6b1196a185ad43bbe0856f71 | c6 | build/POSTMORTEM_1204.md |
| 6b1196a185ad43bbe0856f71 | c7 | build/POSTMORTEM_1204.md |
| 6b1196a185ad43bbe0856f71 | c8 | build/POSTMORTEM_1204.md |
| 6b119dbd85ad43bbe0a0a730 | c1 | build/POSTMORTEM_1204.md |
| 6b119dbd85ad43bbe0a0a730 | c2 | build/POSTMORTEM_1204.md |
| 6b119dbd85ad43bbe0a0a730 | c3 | build/POSTMORTEM_1204.md |
| 6b119dbd85ad43bbe0a0a730 | c4 | build/POSTMORTEM_1204.md |
- **§4 的 12-04 A/A、§3 的 baseline 都只有单一来源**（`POSTMORTEM_1204.md` / `_histmin.py:81`），
  没有第二个独立台账可对；这是本表最大的可复核性缺口。

### §5.3 sid 为空的包 / 过期 `未发`

- `ops/radius/` 下 **1245** 个包目录，`shots_pending.tsv` 里有发射记录的 **594** 个；**653** 个从未进入 `shots_pending`（因此台账里没有 sid；不是空 sid 的读数行）。
- 未发示例（最新编号）：`v970-tplkt`、`v971-tabfloat`、`v972-nbk8`、`v975-vslat`、`v981-tabfloatfix`、`v990-probe-cellload2x`、`v991-probe-cellbar2x`、`v992-probe-cellpingpong`、`v994-nbpipe`、`v998-vecout`。
- **过期 `未发` 标志 90 个**（`packages.tsv` 写 `未发`，但 `shots_pending.tsv` 已有 sid）：
  `v1950-clean-combo` (packages.tsv:2)、`v1951-shape-ruler` (packages.tsv:3)、`v1965-all8-breakthrough` (packages.tsv:9)、`v1975-all8-breakthrough` (packages.tsv:14)、`v1978-all8-clean` (packages.tsv:17)、`v1982-all8-record` (packages.tsv:20)、`v1986-c5-widemagic` (packages.tsv:24)、`v1987-all8-newrecord` (packages.tsv:25)。
  `v2401-c3grid` 的 `ops/radius/v2401-c3grid/NOTES.md` 也仍写 `未发`，但 12-04 11:57 已发
  （`shots_pending.tsv:620`，sid `6b123a2b85ad43bbe0ae2ecd`）⇒ **NOTES 状态过期，不能当未发证据**。

### §5.4 分数冲突（同一 sid 不同台账的均分不同）

| sid | 不同均分 | 来源（文件: 值） |
|---|---|---|
| 6b0fd26a85ad43bbe02bc0ab | 39.13 / 39.38 | build/LAST100_BEST_BY_CASE.md: 39.13<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 39.38 |
| 6b0d1bbd85ad43bbe0c0fd58 | 36.47 / 36.71 / 37.01 | build/LAST100_BEST_BY_CASE.md: 36.47<br>build/overnight/LEDGER_1130.md: 37.01<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 36.71 |
| 6b0d2e8f85ad43bbe0fc5f56 | 38.02 / 38.24 / 38.53 | build/LAST100_BEST_BY_CASE.md: 38.02<br>build/overnight/LEDGER_1130.md: 38.53<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 38.24 |
| 6b0d383c85ad43bbe01c75cf | 37.44 / 37.68 / 37.98 | build/LAST100_BEST_BY_CASE.md: 37.44<br>build/overnight/LEDGER_1130.md: 37.98<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 37.68 |
| 6b0d422e85ad43bbe03dad75 | 36.34 / 36.57 / 36.86 | build/LAST100_BEST_BY_CASE.md: 36.34<br>build/overnight/LEDGER_1130.md: 36.86<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 36.57 |
| 6b0d4aed85ad43bbe058f27f | 38.01 / 38.23 / 38.53 | build/LAST100_BEST_BY_CASE.md: 38.01<br>build/overnight/LEDGER_1130.md: 38.53<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 38.23 |
| 6b0d545985ad43bbe07738a9 | 37.35 / 37.58 / 37.88 | build/LAST100_BEST_BY_CASE.md: 37.35<br>build/overnight/LEDGER_1130.md: 37.88<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 37.58 |
| 6b0d5fa985ad43bbe099d529 | 38.54 / 38.76 / 39.06 | build/LAST100_BEST_BY_CASE.md: 38.54<br>build/overnight/LEDGER_1130.md: 39.06<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 38.76 |
| 6b0d696185ad43bbe0b9ed0b | 38.02 / 38.24 / 38.53 | build/LAST100_BEST_BY_CASE.md: 38.02<br>build/overnight/LEDGER_1130.md: 38.53<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 38.24 |
| 6b0aec4285ad43bbe0b6c78f | 9.00 / 9.07 | build/HIDDEN_CASES_PLAYBOOK.md: 9.07<br>build/v2220_dropped_wins/_scan/shots_scored.tsv: 9.00 |

- 最典型：`6b0fd26a85ad43bbe02bc0ab`（v2202 12-02）在 `shots_scored.tsv:106` 记 **39.38**，
  在 `LAST100_BEST_BY_CASE.md:180` 记 **39.13**（`T109_LEDGER.md` §3 也引用 39.13）。两行都保留在 TSV。
- 另有大量“同一 sid、不同日期”的均分差（如 v2098 38.53 vs 38.01、v2090 38.53 vs 38.02），
  这是 `tbest` 跑步机导致的复算差，不是台账抄错；**跨日期只能比 µs，不能比分数**。

### §5.5 已知解析/口径异常

1. **`revive-numu/_shotlog_dump.tsv` 的 c7 `8.000` 是解析 artifact**：紧凑 `8=S` / `8=P@...`
   被当成 c7 数值，真正的 c8 在其后。本表**不采用**该文件，避免把假 8.000 记成读数。
2. **T109 §3.1 的“v2202 全格最优”是复合数组**（c2 `6.570` 来自 v2088、c3 `60.386` 来自 v2188 等），
   不是同一炮的 8 格。本表已按 `shots_scored.tsv:106` 的实际 shot 行取 `v2202`，
   并在 §4 明确写出 c2 实际为 `7.097`。
3. **probe 关键词的良性误伤**：`v322-unprobe`、`v350-noprobe1` 等包名含 `probe` 子串但并非探针；
   按“子串命中”规则仍标 `[PROBE]`，以免漏掉真探针；它们都不在 §2 的 top-5 里，不影响最优表。
   另外 `notexact`（非精确语义）与 `c4stage5`（跳过阶段 5+6）还额外标 `[INVALID]`，
   即使 status 是 Pass 也不得进入 §2 的最优候选。
4. **`v2414-c6spgate` / `v2415-armclass`** 在 12-04 11:27 / 12:27 已进入 `shots_pending.tsv`，
   但截至本表生成时没有任何台账含它们的逐格读数 ⇒ **不能当数据**；§3 的 now 仍用 12:01 的 v2401。
5. **时间冲突**：0 个 sid 在不同台账里的本地时间相差 >2 min（多为同一发的 UTC/本地混写或补录）；
   本表保留每个来源的时间，不强行合并。
6. **2 位小数转抄**：`shots_scored.tsv` 只存 2 位小数，同一读数会与 3 位台账差 0.001–0.005 µs；
   本表保留全部行（TSV 不挑选），但 §2 的 best/top-5 按“最细精度”取该 sid 的读数，避免 `6.820` 压过 `6.824`。
7. **实质冲突 6 对（极差 >0.02 µs）未消解**：例如 `6b0c4115…` 的 c2 在 `shotlog.tsv:464` 是 `35.830`、在 `cells.tsv:11` / `shots_scored.tsv:32` 是 `7.050`；
   `6b043955…` 的 c1 在 `shotlog.tsv:316` 是 `30.603`、在 `cells.tsv:156` 是 `9.440`。
   这两类差 20–28 µs，**不是舍入**（早期 `shotlog` 的 c1/c2 与 `shots_cache` 的 c1..c8 不是同一批读数）；
   本表两行都保留（见 §1 冲突表），但 §2 取最小值前必须人工复核这些 sid，不能直接当产能。

### §5.6 TODO（按重要性）

1. **给 §2 的 top-5 / §4 的 A/A 补独立第二来源**：尤其 c8 `6.817`、c6 `178.420`、
   v2202 12-04 A/A、baseline 12:01 这四组；现有抄录多为同一份数据的转抄，不是独立复测。
2. **回捞 `v2354` / `v2357` 的原始 `GET /api/submissions/<sid>`**，
   确认 `POSTMORTEM §1.2` 的逐格值（这两发只有该表一个来源）。
3. **修正 `revive-numu/_shotlog_dump.tsv` 的 c7 artifact**（或正式废弃该文件），
   否则任何按该文件统计 c7 的脚本都会把 `8.000` 当读数。
4. **更新 `v2401-c3grid/NOTES.md` 的 `未发` 状态**，并把 12-04 12:01 的 8 格 baseline
   从 `_histmin.py:81` 搬进正式台账（现在它只存在于一个脚本常量里）。
5. **统一 `score` 口径**：同一 sid 在 `shots_scored` 与 `LAST100/T109` 的 39.38 vs 39.13
   必须标注各自 `tbest` 快照；否则跨文件比分数必错。
