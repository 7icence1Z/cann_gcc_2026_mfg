# v2078-t13-combo — T13 合包（底板 = `v2072-t11-combo`，只动 CSR 臂的两处）

- **状态**：已提交判题（2026-11-30 10:22:00 +08:00），**8/8 Pass，衍生均分 = 37.98**。本包 `sid` = `6b0cddcb85ad43bbe001aa53`。
  - 逐格 µs（同刻 `tbest = [5.130, 4.477, 32.367, 82.826, 67.390, 35.668, 5.197, 4.660]`）：
    `7.210 / 6.773 / 69.276 / 450.284 / 202.755 / 219.751 / 7.643 / 7.040`（`1.41× / 1.51× / 2.14× / 5.44× / 3.01× / 6.16× / 1.47× / 1.51×`）。
  - 命中预登记回滚线（`c4 = 450.284 >= 445` 且 `c5 = 202.755 >= 202`）⇒ **回滚 x-slab DMA 与向量查询直方图**，T14 基于 `v2072-t11-combo` 分叉。
- **4-file 体积**：`op_host/radius.cpp 19,091` + `op_kernel/radius.cpp 251,506` +
  `op_kernel/radius_tiling.h 1,562` + `op_kernel/tiling_key_radius.h 3,430` = **275,589 B**
  （预算 `399,360 B`，余 **123,771 B**）；4 个文件 `CRLF = 0`（逐文件实测）；`workspace[0] = 0`（host 未改）。
- **父包**：`ops/radius/v2072-t11-combo`（T11，`6b0cc52985ad43bbe0c2a2fc`，8/8 Pass，36.83）
  - 父包 md5：
    - `op_host/radius.cpp` `44e286f74326b895d7503961bce630d6`
    - `op_kernel/radius.cpp` `1337561687c56a50c35bcb28a1cbda5a`
    - `op_kernel/radius_tiling.h` `1036a15004028cf2b3069319c56a7618`
    - `op_kernel/tiling_key_radius.h` `afada4ae46bf3485043760dd0bd40bde`
- **本包 md5**（host / 两个 tiling 与父包**逐字节相同**，未改过一个字节）：
  - `op_kernel/radius.cpp` `93918fb8e7dc0599252af6e3c3be655f`（比父包 **+85 B**）

## 改动清单（全部在 `op_kernel/radius.cpp`，两处，互相隔 200+ 行、无共享状态）

### ① 阶段 2 查询直方图向量化（L3838–L3848，唯一变量）
`RadiusGlobalCSR` 阶段 2 的查询循环（`a.y`）原先逐查询调标量 `RadiusCsrCid(...)`
（3~5 条 UB/GM 标量读 + 逐元素 clamp + 乘加），现改成与**紧邻上方点循环 L3819–L3830 逐字同构**的向量形态：

```
RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);
PipeBarrier<PIPE_V>();
RadiusCsrCidPlanesF(DD, u.raw, cidTab, gmn, iv, gn, len, cidPX, cidPY, cidPZ);
PipeBarrier<PIPE_ALL>();
... cid = (int32_t)cidPX[t] + (int32_t)cidPY[t]*gx + ((DD==3) ? (int32_t)cidPZ[t]*gxy : 0);
```

安全性论证（逐条已读源核对，不是推断）：
- `cidTab` 在 L3806 由 `RadiusCsrGatherTab` 造一次，阶段 2 内**没有任何写入**（`RadiusCsrCidPlanesF`
  只写 `px/py/pz`，读 `src/idxt`），故点循环与查询循环共用同一张表安全。
- `cidPX = u.tmp`、`cidPY = u.hits`、`cidPZ = u.ppz` 三个都是**逐块重写的 scratch**，与
  `cidP`（= `u.dd` 的 int32 视图，缓存落点）不重叠；块长 `len <= pblk` 与点循环完全相同。
- 取整语义等价：标量 `RadiusCsrCid` 的 clamp 被向量 `Maxs(0)+Mins(gn-1)` 逐字替代，cid 公式与点循环
  同式（`gx` / `gxy`），故阶段 2/4/5 看到的 cid 与父包完全一致 ⇒ 输出不变（已由 34 例逐字节 A==B 证实）。
- 跨 pipe 同步：`PIPE_V`（DMA/Cast→Gather 读）与 `PIPE_ALL`（V 写三平面→S 读）两道，与点循环同。
- **UB 零增长**：全部复用已有 scratch。

### ② 阶段 5 邻域装载：格 → x 方向连续段（L4076 / L4095–L4119 / L4151–L4163）
`sCell[27] + sCnt[27]`（逐格）→ `sOff8[9] + sLen8[9]`（逐 `(dz,dy)` 行的 `dx∈{-1,0,+1}` 连续段）。
每段的池区间 `[cOff[xl+rowB], +Σ cTot)` 在 GM 上连续（`cOff` 是全核**密排**排他前缀
`cOff[c+1] == cOff[c] + cTot[c]`，`RadiusCsrPrefixVec`；空格 `cTot=0` 不破坏连续性），
所以 1 次 DMA 覆盖最多 3 格：`DataCopyPad` 次数 D=2 `9→3`、D=3 `27→9` 组。
- 段尾 padding 只在**段尾**做一次（`used += (sl+7)&~7`），池内 `wr` 仍按 8 float = 32 B 递进
  （32 B 写粒度约束保持）；`real` / `al64` / `spOK` / `qsArm` 门全部沿用父包算式，只换了「点数怎么装箱」。
- **UB 反而减少 144 B**：`sCell+sCnt = 216 B` → `sOff8+sLen8 = 72 B`。
- **`v2072` 的 L2 等查询分区原样保留**（关键）：`Q0i/Q1i` 二分（L4045–L4061）、`cLo/cHi`、
  `qLo = max(cLo,Q0i)` / `qHi = min(cHi,Q1i)` / `qn`、`qbase = qLo + qp` 全部未动。
  本包与 T12 的区别**只在**去掉 Design A（`TbB 4→8` + A1 批量 `GatherMask/Cast`）。

### ③ 明确不并入
- `v2073-c3-na4`（`RadiusTile4Scan` fp16 `na 2→4`）：T12 实测 c3 `68.721→74.228`，命中自己预登记的回滚线
  （`c3 >= 67` 即回滚）⇒ 弃。c3 的 `k%8 != 0` 使它进不了 CSR（host L89–91 的注释已把这条钉死），
  本包两处改动**都不碰 c3 的臂**。
- `v2076` Design A：T12 c4 `439.072→450.682`，命中预登记回滚线（`>= 430`）⇒ 弃。

## ⚠️ 对 T12 归因的更正（写报告用，避免误导）
v2077（T12）**并没有丢掉** `v2072` 的等查询分区：它的 `Q0i/Q1i`、`qLo/qHi/qn`、`qbase = qLo + qp`
全在（L4059–L4074、L4095–L4097、L4193）。所以 T12 的 c4 `+11.6 µs` **不能**记成"丢了分区"，
变量只有 Design A（`TbB=8`/A1 批处理，DD=2 专属）与 x-slab。归因证据：
- c5（DD=3）上 Design A 本应中性（v2077 NOTES 自述 DD=3 时 `TbB=1`），T12 c5 = `199.477` vs T11 `199.451`
  ⇒ **x-slab 单独在 c5 上不伤**（−0.03%，噪声内）；
- c4（DD=2）上 Design A 是唯一 DD=2 变量 ⇒ 回归最可能来自 Design A。
- ⚠️ 但 x-slab 从未单独上机，所以「c4 去掉 Design A 后能否回到 439 以下」**不是隔离证明**，
  这是本包的主要风险；预登记回滚判据见下。

## ⚠️ lead 要求 #1（恢复 `v2057` T7 的 `RadiusSmallDirect`）复核结论：**不需要改，改了也是 no-op**
- 逐函数 diff（全文 `build/_t13_smalldiff.txt`，32,630 B）：`v2057` vs `v2072` 的
  `RadiusSmallDirect` **代码 0 差异**，v2072 只是把注释删掉了；入口 `radius()` 的 us4 快路
  （`fastOk` / `qa` / `q0..q1` / `RadiusCoreArgs` 装配 / `RadiusSmallDirect` 调用）也**逐字同构**，同样只差注释。
- `RadiusAdwBcast` / `RadiusAdwHit` 是 **`RadiusUbDirect`（c6）** 的 helper，`RadiusSmallDirect` **从不调用**
  （v2072 根本没有这两个函数却行为一致，即为反证）。单独搬进来 = 死码，且会触碰 c6 路线 ⇒ **不搬**。
- T7→T11 的 us4 `+5%` 是**窗口漂移**，不是代码：us4 路径在 v2057…v2072 全链未变，而 T12（v2077，
  us4 代码同上）读数 `7.267 / 6.733 / 7.460 / 7.190` ≈ T7 `7.117 / 6.673 / 7.427 / 6.963`，
  T11 那发 `7.590 / 7.023 / 7.763 / 7.487` 是坏窗口（c2 窗口计同漂 +5.2%，c1/c7/c8 同幅）。
- 主机/tiling 复核：`op_host/radius.cpp` v2057 vs v2072 只差 v2066 的 kW `csr_shaped` 门
  （6 行非注释，全部在 `SMALL_US == 0u` 门内，**us4 不受影响**）；`radius_tiling.h` 与
  `tiling_key_radius.h` 的 md5 与 v2057 **完全相同** ⇒ 无 `SMALL_US` 侧遗漏。

## 为什么必须合在一起发
两处都只作用于 `USE_CSR==1` 的臂（c4/c5/c6；c3 因 `k%8!=0` 不进 CSR，c1/c2/c7/c8 是 `SMALL_US` 档），
且分别位于阶段 2 与阶段 5，状态零交叉；T13 只有一个提交窗口，分开发等于放弃一次机会。
两者各自都有独立的 34 例 40 线程逐字节证据。

## 本地门禁（**只证语义**；本机无 NPU，一切时间 `[UNVERIFIED]`）
1. `python -X utf8 -B build/_prefire_check.py ops/radius/v2078-t13-combo` →
   `[WARN] v2078-t13-combo (0 err / 0 warn) ← 无 --parent，只体检` / `RESULT: PASS`
2. `python -X utf8 -B build/v2078_gate/gate_v2078.py` → **`GATE PASSED ON v2078-t13-combo!`**
   - `[0/3] RadiusCsrPrefixVec 单元测试：160 组 bad=0 -> PASS`
   - `[1/3] prefire (parent = v2071-c6-c3-base)：新增/改动 60 行 / 0 err / 0 warn -> PASS（可发）`
   - `[2/3] 34-case 40-thread A/B matrix`：**34/34 PASS**，每例 `A==B: True`（逐字节）、
     `ok=40/40`、`nqsum=<m>/<m>`、`unw=0/0`、`viol=0`；**均衡分区证据：27/27 命中例
     `AFTER max_q == ceil(m/40)`**；kW 证据：`k%8!=0` 真进 CSR 8 例 + fail-closed 4 例；
     id10 向量前缀和每例 80 次；光环臂（T9）关闭
   - 关键两例（lead 指定的形状）：`halo-c4-real n=20480 m=22272 d=2 k=64 r=0.13 f32` →
     `A==B True  ok=40/40 nqsum=22272/22272 viol=0`；`c5-d3-f16-n61k n=61440 m=5120 d=3 k=64 fp16` →
     `A==B True  ok=40/40 nqsum=5120/5120 viol=0`
3. `python -X utf8 -B build/_suite_vec.py v2078-t13-combo` → **A 列编译通过；B 列编译失败**，
   原因**与 v2078 无关**：本地 shim（`build/research/2dtile/shim2dt.h`，冻结区）不实现
   `Sort32` / `MrgSortSrcList` / `MrgSort` / `Cast(float←int32)`，报错行落在 `RadiusSort256` /
   `RadiusSortCalib`（v2072 就有、本包没碰）。已用**冻结父包复现**同一错误：
   `_suite_vec.py v2072-t11-combo` 同样 `MrgSortSrcList was not declared` 而失败，
   且 `_suite` 目录里 v2066/v2071/v2074 也都只有 `_A.exe`、没有 `_B.exe`（同一缺口，7:51 起就存在）。
   ⇒ 该两列套件对本谱系（含 Sort32/MrgSort 的 CSR 包）结构性不可用，**不是本包回归**。
4. 硬门自查：4 文件 `CRLF=0`、总 `275,589 B < 399,360 B`、`workspace[0]=0`、新增行**零处**
   `(float)(<无符号>)` 强转（只新增 `(uint32_t)(sl*4)` 这类"有符号→无符号"）、32 B 对齐保持
   （`wr += (sl+7)&~7`）、连续同张量向量 op 之间已有 `PipeBarrier<PIPE_V>`、
   跨 pipe 有 `PipeBarrier<PIPE_ALL>`、UB 净减 144 B。

## 预登记判据（`[UNVERIFIED]`，判题机出来当天对账）
- 期望：`c4 < 439.072`（去掉 Design A 后至少回到 T11；x-slab+向量查询直方图的净收益
  目标是 `< 430`）；`c5 <= 199.451`（x-slab 在 T12 已证明不伤，向量查询直方图应再省一点）；
  `c3 ≈ 68.7`（**结构性不受影响**，只因窗口浮动）；`c6 ≈ 218.5`（kW 臂也走 CSR，可能小赚）；
  us4 四格回到 `~7.1–7.5`（T11 是坏窗口，不应再差）。
- **回滚/反证线**：任何 WA/RE ⇒ 立即回滚；`c4 >= 445` ⇒ x-slab 在 T13 形态下无益
  （下一步只留向量查询直方图）；`c5 >= 202` ⇒ 同上；`c3 >= 72` ⇒ 说明改动意外污染了非 CSR 臂；
  `c6 >= 222` ⇒ kW 臂受影响。
- 注意 c2 是窗口计：us4 只看 c1/c7/c8 与 c2 是否同向漂。

## 其它
- 未改 `data/` `tools/` `docs/` `refs/` `AGENTS.md` 与任何既有包；未跑任何 git 写命令。
- 本地无法验证的三件事（与既往包相同）：AICore 的 `unsigned↔float` 编译禁令（本包新增行无此形态）、
  `tiling_key_*.h` 宏内容（未改）、真机时序。
