# PLAN — v1542-c6csr（c6 点表 + 定长候选槽 + 一次归序）

状态：**第 1 步（本文件）与预检已完成；预检结论 = 阻塞，见 [`BLOCKED.md`](BLOCKED.md)。**
本文件保留可直接复用的「逐行落点 + 已核常量」，下一轮解阻塞后照此施工，不必重读 SPEC。

## 0. 任务一句话

按 `build/cb01/c6arch/SPEC.md`（唯一设计真源）机械实施：c6 格从「每条查询全扫 n 个点」
换成「按 x 分桶的点表 + 定长候选槽 + 一次归序」，目标把 c6 从 `385.774 µs` 大幅压低。
**不许另起设计、不许简化 SPEC 任一步；发现 SPEC 与源码冲突 ⇒ 停，写 `BLOCKED.md`。**

## 1. 已知输入（用户给死，直接用；🟢 = 本轮已逐条复核）

- 基线包 `ops/radius/v940-c2vec/`；`op_kernel/radius.cpp` 2 201 行、md5 `3FDCDA816CE866E4E122719D2524F237`，**冻结，只作复制源**。🟢
- `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` 与基线**逐字节相同**（md5 自证）。
- c6 基线逐格：`8.850 / 7.240 / 69.754 / 584.988 / 266.638 / 385.774 / 8.983 / 7.297`；c6 `tbest = 38.860 µs`。
- 常量：`NB=2048` @L898；c6 派发档 `NB=512`（L949–950 `DD==2 ∧ !FP16 ∧ k<64`）🟢；
  `QM=GRID_QMAX=512`（L850/L953/L974–978）🟢；c6 每核 `1300.7` 查询 ⇒ 3 轮 `512/512/277`。
- c6 形状：`m=52028`, `B=40`, `k=16`, `D=2`, `n≈4100–4700`。
- 每查询 `534.75 cycle` = `437.75`（车道算术 `6n/64` 吃满）+ `97`（含 `46.2` 写地板）
  ⇒ 本包只能赚 **每查询真碰点数 P 下降**。
- 路由（L1799–1844 逐行核过）🟢：c6 `bx==1 ∧ by==1`，但 `armWorth`（L1815–1816）在 `n=4400` 上
  = `4400×0.109125 − 1400 − 4400×128/52028 = −930.7 < 0` ⇒ 不进 cells 臂；
  落 L1828 `!FP16 ∧ (!seg ∨ bx==1) ∧ n≥256` ⇒ **`RadiusGridScan<,false>`**（L1840）→ `RadiusVecGateScan`（L1842）。
- 判题 golden 是朴素全量扫、不读 `ptr_x`/`ptr_y` ⇒ 语义上每条查询必须对全部 n 个点判定；
  **任何按 `ptr_x` 收窄点窗 = 错**。
- 归序**不许用 `Gather`**（`1.19 cycle/元素` ⇒ `1218 cycle/帧`）；SPEC §2 用 `Adds` 平移当置换。
- **UB 布局（本轮逐偏移重算，NB=512/DD=2/!FP16/NRC_GM_PLANE=0/QM=512）** 🟢
  `oMK 0 → oC0 96 → oC1 2176 → oC2 4224 → oD2 4288 → oTT 6336 → oIX 8384 → oIXB 10432
   → oRAW 12480 → oQY0 16576 → oQY1 18624 → oQY2 20672 → oQCT 20736 → oQFL 22784`
  ⇒ **`ubEnd = 24 832 B`**；`oW0 24 832 / oW1 57 600` ⇒ **`wEnd = 90 368 B`**；
  静态闸 = `188 KiB = 192 512 B`（L989/L991）。
  c6 档 `nslot = nq·kk = 512×16 = 8 192 > WSLOT(4 096)` ⇒ `bs=false`（L1111–1114）
  ⇒ **那 64 KiB 写缓冲在 c6 上恒不被使用，可回收给点表。**

## 2. 六步（逐行落点，解阻塞后照此施工）

1. **读 SPEC**（已做）：`4 op/阶段 × 10 阶段 = 40 op/帧`、`45.6 cycle/查询`、`r 外扩格 + C=32`、
   `F6-1..F6-5` 降级、A/B 判据。⚠️ §2/§3 的三处自相矛盾见 `BLOCKED.md` R1–R3，**必须先定**。
2. **复制基线包**：`Copy-Item ops\radius\v940-c2vec ops\radius\v1542-c6csr -Recurse`，
   四个文件 md5 与基线一致（`op_kernel` 先一致，改完只有它变）。
3. **改 `op_kernel/radius.cpp`（唯一改动面）**，落点：
   - 新分支入口：**L1828 那个 `if` 体内、L1840 `RadiusGridScan` 调用之前**加
     `if (RadiusC6CsrScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }`；
     `RadiusGridScan` 的派发门（L949–950）**一个字节都不动**。
   - 新函数体放在 `RadiusGridScan` 之前（`RadiusCellUB` 那一段之后），**独占自己的 UB 区间**，
     用绝对字节偏移（照 `RadiusCellUB` 的写法 L1422–1454），不碰 `cur` 累加链。
   - 阶段 1（**先不做归序**）：建表 → 每查询取格 → 定长 `Gather` 取候选 → 6 op 算 d2 →
     `CompareScalar` → `GatherMask` 压实 → 前 16 个落行。此阶段**只对 h<k 的数据正确**，
     用稀疏 fixture 验；`nh ≥ k` 一律 `return false`（fail-closed，不写一个字节）。
   - 阶段 2（再加归序）：补 SPEC §2 的 `Adds` 平移置换 + `Min/Max/Select`，宽度见 R3 的决策。
4. **UB/对齐/屏障自查**：逐段核偏移；行跨步 32 B 整数倍、基址对齐（`o0 & 31 == 0` 已有）；
   相邻 UB 读写之间插 `PipeBarrier<PIPE_V>()`；**禁 `(float)(<无符号>)`**，一律 `(float)(int32_t)(x)`。
5. **六条门禁**（顺序固定）：
   `python -B build\_suite_vec.py v1542-c6csr` → `_suite_cells.py` → `_suite_seg.py` →
   `python -B build\_golden_cmp.py v940-c2vec v1542-c6csr` →
   `python -B build\_prefire_check.py ops\radius\v1542-c6csr --parent=ops\radius\v940-c2vec` →
   `python -B build\v1032_pc.py v1542-c6csr 40`。
   另跑（不在六门里但 SPEC §5 指明）：`python -B build\_fx_c6gate0.py v1542-c6csr`（c6 专用，含 bn=1 与 bn=40 两格）。
6. **插桩三条 + 三密度 A/B**：每核 `ok=0/1` 与进臂核数、`Σnq == m`、`bn=40` 另跑、
   新分支在 8 个判题形状上的**真执行次数**；三密度 `r ∈ {0.1, 0.126, 2.0}` 逐字节 `A==B`
   （⚠️ 这三档在本仓 fixture 上不可区分，见 `BLOCKED.md` R4）。

## 3. 硬红线（自查清单）

一个包只改一个机制（c6 点表/候选槽/归序）；禁 `unsigned↔浮点`；行跨步 32 B 整数倍且基址对齐；
相邻 UB 读写插 `PipeBarrier<PIPE_V>`；禁 CRLF（写完数 `\r\n==0`）；**零平台提交 / 零探针包 / 零 git 写 / 零设备**。

## 4. 时间收益报账口径（每一条都走四步）

比值 → `÷0.405465` → `+1` → `100÷`；**两端各算一遍分再相减**，不许用斜率乘跨度。
单位清单（写任何乘法进 NOTES 前并排写单位）：`73` cycle/op（GM 标量读）、`0.036` cycle/lane、
`0.0156` cycle/lane（峰值）、`1.19` cycle/元素（Gather）、`7.4` cycle/UB 标量、`64` lane/op（fp32）。
⚠️ `73 × 40 = 2920 cycle/帧` 隐含「每 op 2048 lane = 32 op 的 64-lane 工作量被压成 1 op」，
即 op 价按 **2048 lane/op** 记；这个乘数与 SPEC 的 `0.036 cycle/lane` 口径**不是同一套**（`0.036×2048 = 73.7`）
—— 两者恰好自洽，但只能选一套用，不许混。

## 5. 交付

- `ops/radius/v1542-c6csr/`：4 文件 + `NOTES.md`（血统 md5 / 唯一变量到文件行 / 非已封方向 / 预期增益+预登记判据 / 六门读数 / 三条插桩 / 三密度 / F6 逐条）。
- `build/cb01/v1542b/`：`PLAN.md`（本文件）、`cap_calc.py`+`cap_calc.log`（容量预检）、`BLOCKED.md`、`REPORT.md`、插桩脚本。

## 6. 禁读区（纪律）

`build/cb01/{cliff,cliff2,usprep,usfour,redund,gmask}/` 一律不读；`SPEC.md` 是唯一允许的外部设计输入。
读 `v940` 按函数读，`read` 窗口 ≤90 行，禁从头通读 2 300 行。
