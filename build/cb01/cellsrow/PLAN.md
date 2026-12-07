# cb01/cellsrow —— c4/c5 `RadiusCellExact` 逐命中循环拆账计划

时间：2026-11-26 05:5x（本机无 NPU / 无 CANN ⇒ 全程 `[UNVERIFIED]`）
任务：把 c4 的 1 632 cycle/查询砍掉一大半。**先判"钱在哪一段"，再决定建不建包。**

## 0. 已知铁读数（不重测，直接引用）

| 项 | 值 | 出处 |
|---|---|---|
| c4 我们 / 榜首 | 584.988 µs / 85.356 µs = **6.85×** | 任务书 |
| c5 我们 / 榜首 | 266.638 µs / 67.390 µs = **3.96×** | 任务书 |
| `h`（每查询命中数） | **37.40**，三证人已核 | `build/cb01/rowcov/REFUTE_c4.md` |
| `k` | 64 ⇒ **永远填不满** ⇒ 逐命中循环跑满 `nh` | 已知 |
| 每查询碰点数 | 627（= n 的 3.13%）；榜首 1 900 | 已知 |
| 单位点价 | 我们 2.61 cycle/点，榜首 0.126 = 8/64 满向量化峰值 | 已知 |
| 块属主 | 格属主（80 格 × 23 slab 全扫，0 格 break） | 已知 |
| UB 标量访问 | ≈ 8.5 cycle | 单价表 |
| GM 标量存 | ≈ 0.53 cycle（fire-and-forget） | 单价表 |
| GM 标量读 | ≈ 71 cycle（阻塞） | 单价表 |
| 向量 op | ≈ 1 cycle / 64 lane(fp32) / 128 lane(fp16) | 单价表 |
| 2048-lane 块访问 | ≈ 1317 cycle | 单价表 |
| 同族处方 | `v1450-rowseg`：32 槽 × (2×8.5+4) ≈ 672 → 分组 8 槽向量写 ≈ 28~136 cycle | `ops/radius/v1450-rowseg/NOTES.md` |

## 1. 第一步（先做，不许写代码）

用 `read` 定位并**只读 ≤90 行**：`ops/radius/v940-c2vec/op_kernel/radius.cpp` 的
`RadiusCellExact`（约 L1526–L1615，重点 `L1603: for (int j=0; j<(int)nh && count<a.k; ++j)`）。

回答：
- **问题 A**：564.8 个候选点的命中判定是向量还是标量？
  - 向量 ⇒ 报每条候选的 op 数 + 向量长度 + 理论 cycle。
  - 标量 ⇒ 报每条候选执行的语句条数，逐条列行号。
- **问题 B**：`L1603` 循环体里每条命中做几件事、每条语句几 cycle？
  逐条列（行号 + 语句 + 分类：UB 标量访问 / GM 存 / 索引算术 / 条件分支）。
- **裁定**：把 1 632 cycle/查询拆成 `E`（候选判定）+ `H`（逐命中处理）+ `O`（其余），**残差 ≤10%**。
  一句话：`E/1632` 与 `H/1632` 各是多少。**用自己的语句计数 × 单价表算，不猜、不顺着任务书。**

产出：`build/cb01/cellsrow/VERDICT.md`。

## 2. 分支决策（由裁定决定，不预设）

- **H 主导** ⇒ 建 `ops/radius/v1470-cellsrow/`（从 `v940-c2vec` 整目录复制），
  唯一变量 = 把 `L1603` 逐命中标量处理改成"分组向量写"，
  参考 `v1231-idrow` L1328–L1446 与 `v1450-rowseg`，**按 cells 臂循环边界重写**。
- **E 主导**（且 E 尚为标量）⇒ 向量化候选判定。
- **E 已是向量 ⇒ 必须在 VERDICT.md 写明"钱不在 E"，回到 H。**
- **若 1632 主要落在 O，且 E/H 都已干净 ⇒ 直接判"不建"，交证据。**

## 3. 红线自检清单（每条都要在 NOTES.md 里留读数）

- `v940-c2vec` 里 `grep -c rowOK` = 0、`grep -c "(!a.seg)"` = 0 ⇒ **`rowOK` 不在父包，不许搬 idrow 的门。**
- 32 B 写粒度：向量写按 32 B 落盘、不按 calCount 截断；行跨步 32 B 整数倍 + 基址对齐。
- AICore 禁 `unsigned ↔ 浮点` 强转 ⇒ `(float)(int32_t)(x)`。
- 生成 `.cpp` 用 `newline='\n'`，写完数 `\r\n` 必须 0。
- 只新建 `ops/radius/v1470-cellsrow/` 与 `build/cb01/cellsrow/`；**既有文件一个字节不改**。
- 不上平台、不 git 写操作、不碰 `.secret/`。
- `check_scope.py --check` 预存在 FAIL（60+ 条）⇒ 不修。

## 4. 门禁（缺一不谈交付）

1. `python -B build\_suite_vec.py v1470-cellsrow` ⇒ 29/29
2. `python -B build\_suite_cells.py v1470-cellsrow` ⇒ 8/8
3. `python -B build\_suite_seg.py v1470-cellsrow` ⇒ 13/13
4. `python -B build\_golden_cmp.py v940-c2vec v1470-cellsrow` ⇒ 8/8 逐字节同
5. `python -B build\_prefire_check.py ops\radius\v1470-cellsrow` ⇒ PASS
6. `python -B build\hostwin\host_syntax_check.py` ⇒ PASS
7. `python -B build\v1032_pc.py v1470-cellsrow 40` ⇒ 8/8（判题拓扑 bn=40）
8. `python -B build\_codesize.py v940-c2vec v1470-cellsrow` ⇒ `code` 列差值

**门禁只证语义不证性能。** 本地用例 4/29 才 `m ≥ 512`、全 `bn=1` ⇒ 必须自造 c4-like / c5-like 夹具，
报"新分支真跑了几次 / 覆盖率"。

## 5. 负对照

只关掉新分支、其余逐字节相同的对照包（放在 `build/cb01/cellsrow/` 下，不落 `ops/`）：
- 输出与新包逐字节相同 ⇒ 没改语义；
- 新分支执行次数 = 0 ⇒ 门是活的；
- 能量到 cycle/指令差就报，量不到报"计数差"。

## 6. 交付

1. `build/cb01/cellsrow/PLAN.md`（本文件）
2. `build/cb01/cellsrow/VERDICT.md` —— A/B 答案 + E/H/O 拆分 + 残差
3. `ops/radius/v1470-cellsrow/` + `NOTES.md`
4. `build/cb01/cellsrow/` 夹具、日志、覆盖率脚本与报告
5. ≤200 字"如果我错了，最可能错在哪"
