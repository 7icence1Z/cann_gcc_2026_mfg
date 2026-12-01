# v2056-csr-halo2d — `RadiusGlobalCSR` 2D 光环零排序（c4 主炮）+ 静态 `C` 格号 bug 修复

- **血统包**：`ops/radius/v2053-t6-combo`（**只读**，本包由它整目录复制后改 1 个文件）。父包 4 文件 md5/大小：
  - `op_host/radius.cpp` `7183ffb1ed4a26997b8cd76867fe3abb` 18 571 B
  - `op_kernel/radius.cpp` `b2a58e3ffd28d86dd2b36c2754f119d1` 368 412 B
  - `op_kernel/radius_tiling.h` `1036a15004028cf2b3069319c56a7618` 1 562 B
  - `op_kernel/tiling_key_radius.h` `afada4ae46bf3485043760dd0bd40bde` 3 430 B
- **本包**：只有 `op_kernel/radius.cpp` 变（`fcccf54aacc9c80f4a67121330e92702`，365 181 B），其余 3 文件**逐字节不变**。
  4 文件合计 **388 744 B**（限 392 000，余 3 256 B）；`\r\n == 0`；`workspace[0] = 0`（host L154–156 未动）。
- **目标**：`RadiusGlobalCSR` 的 c4（`D=2, n=20480, m≈22272, k=64`，`DD==2` 臂）与 c5（`D=3`）。
- **sid**：未发（本机无 NPU / 无判题额度，包内所有时间与增益一律 `[UNVERIFIED]`）。

## 1. 唯一变量 ①（主）：2D 光环零排序 —— 每格池「生来就是 j 升序连续段」

**结构**：CSR 现有 Stage 5 每格要**排池**（`RadiusSortPoolG`，`pcap` 2048~4096 lane）并把 27 个邻格的段用 ≈36 条 `DataCopyPad` 拼进 UB。
光环把它换成：Stage 3 一次算出 padded 网格的 3×3 邻域点数表，Stage 4 让**每个点自己写 9 个 padded 邻格**，
于是每个实格的点池在 GM 里**本来就是一段连续内存、且严格 j 升序**（核内 j 升序 × 核号升序），Stage 5 只需 3 条连续 `DataCopyPad`。

- 落点（`op_kernel/radius.cpp`）：
  - 预算/闸：L4412–4446（`HALO_GP = 1361` L4415、`pSH = 36n` L4419、`haloG` L4424、`oTot` 判据 L4426–4432 ⇒ 放不下就 `haloG = false`）
  - **几何（只读 40 核同值的 `gn`）**：L4550–4560 `gxa = (gx+9)&~7`、`gyp = gy+2`、`gp = gxa*gyp`，`gp > HALO_GP` ⇒ 同样 `useHalo = false`
  - **Stage 3 卷积**：L4621–4724。两次 pass：pass0 输入全核 `tot`（`u.cAcc`）⇒ `gHC` = 全局每格点数 + 前缀 `gHO`；pass1 输入 `pre`（`u.hrow`，本核之前各核之和）⇒ `H1`。
    `H = (cnt ⊛ (1,1,1)_x) ⊛ (1,1,1)_y`，padded 布局（实格在 `(x+1,y+1)`，守卫行列是 0）⇒ 边界天然正确。
    **`Gather` 的 `srcOffset`/`srcBaseAddr` 是字节域**（`build/research/2dtile/shim2dt.h` L230–237，同 `refs/others` 真机码）⇒ 坡道写 `4p`（L4629–4636）。
  - **Stage 4 散布**：L4732–4743（S 清零，见 §3）+ L4754–4771（光环 9 写 `pSX/pSY/pSJ[B + S[hp]++]`）
  - **Stage 5 取池**：表 DMA 回 `spA/spB` L4807–4813；`hstart/real` L4826–4836（探针 id 5 = 池长）；`spOK = true` L4871–4873；
    3 条连续 `DataCopyPad` L4906–4910；`spOK && (!useHalo)` 才排池 L4925（`qsArm`/`spLeg96`/`RadiusSortCalib` 在光环下**全关**，L4880/L4893）
  - **超密兜底**（`al64 > pcap`）：L5160–5195 标量扫 `[0, real)`，`d2 <= r2` 即写、满 `kk` 立刻 `break`（池已 j 升序 ⇒ 精确）
- **为什么不是已封方向**：不是块级 AABB 预筛、不是一维 F2 桶、不是标量 qgrid（§0.5 闭的三条），也**不改候选顺序**（题面 first-K 扫描序契约照旧：
  池内顺序 = 扫描序、无重复，故 `spOK = true` 是**精确**，不是近似）。它不是「排池更快」，是**把排序从存在性上删掉**。
- **代价**：Stage 4 每点 9 次标量 GM 存（`9n`，c4 = 184 320 次）＋ Stage 3 两次 `gp` 长卷积（`gp ≤ 1360`，两次 pass 各 ≈10 条 V op）。
  收益侧同格删掉的是「每格一次池排序（`GetSortLen` 级联 + `MrgSort`）＋ 27 段 ≈36 条 `DataCopyPad` ＋ `RadiusSortTabs/Calib` 自检」。
- **预期（`[UNVERIFIED]`）**：c4 `444 µs → < 240 µs`；qblk 侧的 `RadiusSortCalib` 与 `spLeg96` 自检在光环格上全部消失。
- **预登记反证**：
  1. c4 `>= 400 µs` ⇒ 9n 次标量 GM 存（49 cyc/次）与两次卷积把排序收益吃光，光环**净负**；
  2. c4 落在 `240–400 µs` ⇒ 机制成立但兑现不足，需要把 9 写压成 3 写（x 向只写本格 + 左右邻由 `Gather` 合成）；
  3. c5 变慢 ⇒ 说明 `DD==3` 被误开（`haloG` 门必须严格 `DD == 2`）；
  4. 任一用例 A/B 输出不逐字节相同 ⇒ `spOK = true` 的「池序 = 扫描序」论证有洞，立刻 `haloG = false`。

## 2. 唯一变量 ②（副，纯性能 bug 修复）：Stage 5 用静态 `C` 划分实格

`C = 1024`（`DD==2`）而实格数 `S = gx*gy`；c4 是 `32×32 = 1024` 恰好相等，但**稀疏/小 `r` 档 `gx*gy << 1024`** ⇒
`cB = C*bid/40, cE = C*(bid+1)/40` 会让一部分核被派到**不存在的格**（`u.qOff[c]` 越界读 0 段）⇒ 空转。
改成 L4803–4806：`const int32_t S = (DD == 2) ? gxy : (gx*gy*gz); cB = S*bid/40; cE = S*(bid+1)/40;`（`S` 只由 sync#1b 后的 `gn` 决定 ⇒ 40 核同值）。

## 3. 主控直审抓到的 4 个 bug（全部已修，全部本地可复现证据在案）

1. **`B` 用了错的卷积**：`B = gHOff + H1` 必须在 pass1（`pre` 的卷积）之后算；原实现在 pass0 里用 `tot` 的卷积算 ⇒ `B = 段尾` ⇒ 每核都写到邻格区域。
   现 L4719–4722 在 pass1 分支里 `spA += ppj`。**另**：`gHO/gHC` 的 `DataCopyPad` 只给 `a.bid == 0`（40 核同写同地址是官方点名的「同地址访问冲突」）。
2. **`Gather` 字节域**：坡道必须 `4p`、平移量 `±4`、末端自指 `(gpA-1)*4`（原写元素下标 ⇒ 卷积全错）。
3. **`spB` ↔ `cAcc`/`qAcc` 别名雷（最险）**：`DD==2` 的 `spB`(30 720..38 912) 同时别名 `cAcc`(30 720..35 840)+`qAcc`(35 840..40 960)，
   而 `gp = 1360 > 1280`（`gx=32` 档）⇒ `spB[1280,1360)` 就在 `qAcc` 里；阶段 3 刚把**非零**查询直方图累进 `qAcc`，
   S 若在阶段 3 清零就被污染 ⇒ 散布起点错、越界写。现在 S 的清零搬到**阶段 4 点散布正上方**（L4736–4742），
   `qAcc` 反正会在查询散布前被 `Duplicate` 清零 ⇒ 零副作用；非光环路仍 `Duplicate(u.cAcc, 0, C)`。
4. 阶段 3 `Duplicate(z)`/`SetValue(z)` 之间原本只有 `PIPE_V` ⇒ 跨队列（V→S）无栅栏，已改 `PIPE_ALL`。

## 4. 本地门禁（`build/v2056_gate/`，40 线程真并行 shim，`A = 本包` vs `B = 父包` 逐字节对拍）

`python -B build/v2056_gate/test_v2056.py` ⇒ **RESULT: PASS（16/16）**，退出码 0。逐用例 `A==B: True` + `ok=40/40` + `Σnq == m`：

| 用例 | 形状 | 结果 | 光环 |
|---|---|---|---|
| `halo-c4-real` | 20480/22272/D2/k64/r=.126 | PASS，`sort32=0` | id5 命中 **256** 格 |
| `halo-c4-gp1360` | 20480/8192/D2/k64/r=.04（`gx=32 ⇒ gp=1360`） | PASS | id5 **1022** 格（§3.3 雷区已覆盖） |
| `halo-c4-pool-d2` | 20480/6144/D2/r=.50（超密 ⇒ 标量兜底） | PASS | id5 **16** 格（每格都超 `pcap`） |
| `halo-c4-r005-d2` | 20480/6144/D2/r=.05 | PASS | id5 **1021** 格 |
| `c5-d3-f16-n57k` / `c5-d3-f32-n57k` | 57344/D3/fp16·fp32 | PASS（`sort32=4263/4384` 即父包老路仍活） | **0**（正确关闭） |
| `nofit-n20k-m2k` | 20480/2048（光环布局 2.62 MB 放不下） | PASS | **0**（fail-closed 生效） |
| `r0-allminus` / `degenerate-bigr` / `k2048-d3-degrade` | 退化门 | PASS（`ok=0/40` 一致回退） | 0 |

其他：`python -B build\_prefire_check.py ops/radius/v2056-csr-halo2d` ⇒ `[WARN] (0 err / 0 warn)` / `RESULT: PASS`（WARN 只因带 `--parent` 比范围）。
`halo` 命中数为 0 的 8 个用例（med-d2 的 m=4096 也放不下光环布局）**全部逐字节走父包老路** ⇒ 本包在这 8 格上等于父包。

## 5. 未验证 / 风险

- **`t0 / 实测 µs / 均分一律 `[UNVERIFIED]`**：本机无 NPU、无 CANN，本地 shim 只证**语义等价**，不给时间。
- 体积：4 文件 388 744 B。为腾出这 16 KB 只删了 **纯历史注释块**（10 块共 17 463 B，`build/v2056_gate/trim_v2056.py` 内逐行断言「整行注释、无续行反斜杠」），**一行代码未删**。
- 光环布局的 UB 零增长靠复用在阶段 3/4 已死的 `spA/spB/ppx/ppj/ppz/dd/tmp`，**未新增任何 UB 张量**；`gpA ≤ 1368` 与 `3n ≤ 16777216`（float 精确）两道闸都在 tiling 里 fail-closed。
