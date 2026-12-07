# `v1601-qvbat` 落包记录（**已建、未发**）

时间：2026-11-26 12:3x (+08:00)　包：`ops/radius/v1601-qvbat/`　父包：`v940-c2vec`

## 1. 指纹

| 文件 | 父包 md5 | 本包 md5 | 改? |
|---|---|---|---|
| `op_host/radius.cpp` | `0EF3BB2B…63611DA5` | 同 | 否 |
| `op_kernel/radius_tiling.h` | `1036A150…C56A7618` | 同 | 否 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0…EB2FEFC3` | 同 | 否 |
| `op_kernel/radius.cpp` | `3FDCDA816CE866E4E122719D2524F237`（134 063 B / 2 201 行） | **`E9547F2679C754A447A214DF86DF17B2`**（142 498 B / 2 319 行） | **是** |

## 2. 门禁（本机）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -X utf8 -B build/_suite_vec.py v1601-qvbat` | **PASS 29/29** |
| 2 | `python -X utf8 -B build/_suite_cells.py v1601-qvbat` | **PASS 8/8** |
| 3 | `python -X utf8 -B build/_suite_seg.py v1601-qvbat` | **PASS 13/13** |
| 4 | `python -X utf8 -B build/_golden_cmp.py v940-c2vec v1601-qvbat` | **PASS 8/8 逐字节相同** |
| 5 | `python -X utf8 -B build/_prefire_check.py ops/radius/v1601-qvbat --parent=ops/radius/v940-c2vec` | **PASS（0 err / 0 warn，差分 +119 行）** |
| 6 | `python -X utf8 -B build/cb01/qvs2/pc40.py v1601-qvbat v940-c2vec` | **PASS（21 次运行全部字节相同；`bn ∈ {1,20,40}`）** |
| 7 | CRLF 计数 | **0**（三处新改文件都 0） |
| 8 | `python -B handoff/gpt/tools/check_scope.py --check` | **FAIL（既有噪声，与本包无关）**：`3969` 越界改动全部是 `build/*`、`2_roxy/*`、`AGENTS.md` 等**本人接手前**已存在的改动；分支在 `main`（非 `overnight`）、HEAD `0307e013a3`。`[FAIL]` 行里**零命中** `v1601` / `qvs2`。 |

## 3. 插桩（`pc40.py`，判题拓扑）

| 用例 | `bn` | 进批路径? | `gmsk` | `cmp` | `bar` |
|---|---|---|---|---|---|
| c1like-sparse（n448/m75/D3/k32/r6） | 1 | 是 | 75→75 | 75→75 | **230→99** |
| 同上 | **20** | 是 | 75→75 | 75→75 | **325→195** |
| 同上 | 40 | 是 | 75→75 | 75→75 | **425→320** |
| c1like-dense | 1/20/40 | 是 | 75→75 | 75→75 | 同三档 |
| c1like-r0 | 1/20/40 | 短路 | 0→0 | 0→0 | 2→2 / 40→40 / 80→80 |
| c1like-fullk（m=n=448） | 1 | **否（segGate 真）** | 448→448 | 448→448 | 1349→1349 |
| 同上 | **20** | 是 | 448→448 | 448→448 | **1444→668** |
| c1like-ign | 1 否 / 20 是 | — | 448→448 | 448→448 | 1349→1349 / **1444→668** |
| c1like-d2（`NB=512`） | 1/20/40 | **否（容量 1 槽）** | 75→75 | 75→75 | 230→230 |
| c8like-d2-n1024（m=20） | 1/20/40 | **否（`nq=1`）** | 40→40 | 40→40 | 128→128 / 280→280 |

`Σnq == m` 断言：`15×4 + 5×3 = 75 = m` ✓（`bn=20`）。
`bar` 降幅闭合：`75 + 56 = 131`（每查询少 1 道 `PIPE_V` + 每批省 3/4 道 `PIPE_ALL`）vs 实测 `130`。

## 4. 两条**必须记住**的更正

1. **本包不减 `GatherMask` 调用次数**（`75 → 75`）。前一版 REPORT 写的"`GatherMask` 75→20"是错的，
   只对 Design B（`repeatTimes=T`）/ Design C（带 tag 的一次压实）成立。已改 `REPORT.md` §4/§5/§6。
2. 因此能捕获的只有 `2.75 · F_drain`（**排空**价），不是 `2.75 · F`（**`GatherMask` 固定价**）。
   → 期望均分从 `+0.8~+1.2` 下调到 **`+0.4 ~ +1.0`**，区间仍写 `+0.0 ~ +1.5`。
   → 判据阈值**一个都没改**（预登记在 `START.md` 与 `REPORT.md` §7.2）。
