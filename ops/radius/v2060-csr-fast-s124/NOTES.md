# v2060-csr-fast-s124 —— CSR 臂三处提速（抽样 bbox ＋ 向量化格号 ＋ cid 缓存）

**血统**：`ops/radius/v2058-t8-halo2d-ycast`（整包 4 文件逐字节复制，**只改** `op_kernel/radius.cpp`）
**移植参考**：`ops/radius/v2048-csr-fast/op_kernel/radius.cpp`（只读）
**唯一变量**：`op_kernel/radius.cpp`（`op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` 三个文件 md5 与父包**完全相同**）

## 0. 文件指纹（LF，0 处 CRLF）

| 文件 | 父包 v2058 | 本包 v2060 | ΔB |
|---|---|---|---|
| `op_kernel/radius.cpp` | 363 754 B `A892BCC3B4FE6F527140D2F9718FD87E` | **372 207 B `341F011175223B8A6DFAFEF294C5F0CB`** | **+8 453** |
| `op_host/radius.cpp` | 18 571 B `7183FFB1ED4A26997B8CD76867FE3ABB` | 同左（未改） | 0 |
| `op_kernel/radius_tiling.h` | 1 562 B `1036A15004028CF2B3069319C56A7618` | 同左（未改） | 0 |
| `op_kernel/tiling_key_radius.h` | 3 430 B `AFADA4AE46BF3485043760DD0BD40BDE` | 同左（未改） | 0 |

**四文件合计 395 770 B**（上限 399 360 B = 390 KiB）⇒ 余量 **3 590 B**。
`workspace_bytes` 仍恒 0（host 一个字节没动）；GM scratch 仍只活在 `out0 = [0, 8·M·K)` 里（`oTot` 预算与父包同一套算式，未改）。
**`(float)(<无符号表达式>)` = 0 处**、**`Muls<int32_t>` = 0 处**（新增的偏移表只用 `Adds<int32_t>` + `Add<int32_t>`，同 v719-tabdouble 判题 8/8 的形态）。

## 1. 逐条改动（三处 ＋ 一处配套）

| # | 位置（本包行号） | 改动 | 为什么 |
|---|---|---|---|
| 1 | L4526–4541（阶段 1 bbox） | 逐点全扫 → **8 段 × 16 点抽样** | v2048 L4484–4517。全扫是 `n` 次标量 GM 读（73 cycle/次）；bbox 只要"够用的包络" |
| 2 | L4375–4394 新函数 `RadiusCsrGatherTab` | 8 个 `SetValue` 种子 + 倍长 `Adds<int32_t>` 造 `tab[i] = i·DD·4`（**字节域**） | v2048 L4292–4309。逐点 `SetValue` 造表是阶段 2 的前置税 |
| 3 | L4396–4421 新函数 `RadiusCsrCidPlanesF` | 3 次 `Gather`（`srcOffset` = 0/4/8 **字节**）+ 每维 `Adds(-mn)` / `Muls(iv)` / `Maxs(0)` / `Mins(gn[d]-1)` | v2048 L4316–4348，**但把它末尾的 `Cast(CAST_FLOOR)` 换掉了**（见 §2） |
| 4 | L4614–4637、L4640–4712、L4826–4895 | 阶段 2/4 接线：点/查询直方图改成向量化格号 ＋ **cid 缓存**（装不下 ⇒ fail-open 重算） | v2048 的缓存基址与偏移表位置在 v2058 的 UB 布局下**都踩雷**，必须换（见 §3） |

**为什么不是已封方向**：这不是"造表向量化"那条闭线（v365/v371/v370/v640 四发 RE）。四发 RE 的具体形态是
`Muls<int32>` / `int↔float Cast` / `ArithProgression` / `CreateVecIndex+Muls`，本包一个都没用；
新增的 `Adds<int32_t>` 是 v719-tabdouble 判题 8/8 Pass 里真跑过的原语。收益来源也不是屏障/流水，
而是**把"每点 3 维标量减乘夹取（≈12 条标量 op/点）"换成"每 512 点块 13 条向量 op"**。

## 2. 与 v2048 的三处**必须不同**（正确性，不是风格）

1. **不许 `Cast(RoundMode::CAST_FLOOR)`**：本仓 0 台真机先例（`CAST_FLOOR` 不在已证存的 `CAST_NONE`/`CAST_RINT` 之列）。
   本包全程在 float 域做夹取：`Adds(-mn) → Muls(iv) → Maxs(0.0f) → Mins((float)(gn[d]-1))`，
   末位再用**标量** `(int32_t)` 截断（截断方向 = 向下 ⇒ 与 `FLOOR` 同义）。`(float)(gn[d]-1)` 是 **int32→float**，不碰无符号红线。
2. **缓存基址不能从 `u.dd[0]` 起**：DD==2 光环在阶段 3 把 `u.dd` 当**字节坡道** `4p` 写满 `[0, gpA)`（v2058 L4618–4630）
   ⇒ 基址必须躲到 `gpA` 之后：`cidBase = useHalo ? ((gp+7)&~7) : 0`；容量 = `pcap - cidBase`（DD2 最坏 `4096-1360 = 2736`，DD3 `2048`）。
3. **偏移表不能放 `u.spA`**（v2048 的选法）：DD==2 的阶段 3 光环把 `u.spA` 当 `gHOff` 表写满 `[0, gp]`。
   本包改放 `u.row32[3·pblk, 4·pblk)`（512 条 × 4 B = 2 KB），`u.row32` **只在阶段 5/6 用**（L5103 起），阶段 4 用完即弃。

## 3. UB 生命周期（**零增长**：没有新增任何张量，没有移动任何偏移）

| 张量 | 槽数 | 本包新增用法 | 为什么安全（谁在什么时刻会碰同一块） |
|---|---|---|---|
| `u.dd`（int32 视图 `cidP`） | `pcap` = 4096(D2) / 2048(D3) | 阶段 2 写 `[cidBase, cidBase+npt+nq)`，阶段 4 读 | 基址避开阶段 3 坡道 `[0,gpA)`；`u.dd` 下一次被写 = **阶段 5** L5377（`DataCopyPad` 载 `gCN`） ⇒ 缓存的生命期 `[阶段2, 阶段4末]` 之间只有阶段 3 光环碰 `[0,gpA)` |
| `u.row32` | 2048 int32 | `[0,3·pblk)` = 建表工作区、`[3·pblk,4·pblk)` = 偏移表 | 阶段 5/6 才整段使用（L5103/L5126/L5238…） ⇒ 阶段 4 之后可以随便被覆盖 |
| `u.tmp` | 4096 float(D2) | 平面 X 前 `pblk=512` 槽 | 阶段 3 只在 `useHalo` 时把它当 `iP`（坡道平移副本，只写 `[0,gpA)`）；阶段 5 `tB`（L5060）。平面**逐块重算**，不跨阶段 |
| `u.hits`（float 视图） | `pcap` int32 | 平面 Y 前 512 槽 | 阶段 5 L5121 才写；阶段 2/3/4 全程没人碰 |
| `u.ppz` | 2048 float | 平面 Z 前 512 槽 | 阶段 3 光环 `hblk` 会整个冲掉它 ⇒ 平面**每块重算**，无跨阶段依赖 |

`pblk = 512`、`qblk = 128` 均为 `RadiusCsrUB<DD>` 里的既有常量，一块 512 点 = 512×3 次标量 `GetValue`
换 13 条向量 op；`Duplicate/Adds` 的 `PIPE_V` 屏障纪律 0 逐条满足（每个相邻同张量向量 op 之间都有 `PipeBarrier<PIPE_V>()`）。

## 4. 抽样 bbox 的正确性论证（阶段 1）

`bbox` 只通过 `cellSize_d = max(r, span_d / G)` 影响**网格划分**，不影响任何点的归属判定本身：
- `gn_d = clamp(ceil(span_d / cellSize_d))`；抽样只会让 `span` **偏小**（抽样包络 ⊂ 真实包络）⇒ `cellSize` 偏小或不变 ⇒ `gn` 偏大或不变。
- 若偏小到 `gn <= 2` ⇒ `bad = true` ⇒ **40 核一致**退回通用臂（`bad` 只读 sync#1 之后无人写过的 `gBB`，40 核同值）。
- `gn` 最多 32/10（`G`），`RadiusCsrCid` 把越界点**夹到边缘格**；夹取是 1-Lipschitz（`|clamp(a)-clamp(b)| <= |a-b|`）
  ⇒ 两个真实距离 `<= r` 的点，其夹取后的格号差 `<= ceil(r/cs)` ⇒ 3×3 邻域仍然覆盖每一次命中。
  ⇒ **不会漏命中**，只会让某些边界点"多进一个邻格"（多算 = 结果被 `r2` 判据过滤掉，不影响输出）。

## 5. 门禁结果（本机，`python -X utf8 -B build/v2060_gate/gate_v2060.py`）

1. **prefire**：`python -X utf8 -B build/_prefire_check.py --parent=ops/radius/v2058-t8-halo2d-ycast ops/radius/v2060-csr-fast-s124`
   ⇒ `[OK] 0 err / 0 warn`、`RESULT: PASS（可发）`；差分 = **新增/改动 120 行**。
   （C1 NOTES、C2 全 LF、A1/A2/A3/A4 DMA 与 UB 对齐、B2 新增 flag 编号全过）
2. **40 线程判题拓扑 A/B**（`bn=40`，A 列 = 出厂标量链 / B 列 = 本包 CSR 臂）⇒ **18/18 PASS**，见 §6。
3. `build/_suite_vec.py`（29 用例）对本血统**不可用，且不是本包引入**：父包与子包编译诊断**逐类逐条完全相同**
   （7 类 / 29 条，全部是 `MrgSortSrcList/MrgSort not declared`）—— 该脚本的 shim 没有排序族桩，
   而排池分支从 v2041 起就在 CSR 臂里。⇒ **不能用 `_suite_vec` 判定本血统**，改由 §6 的 40 线程门禁承担。

## 6. 40 线程判题拓扑门禁结果（`build/v2060_gate/gate_v2060.py`，18 个用例）

`RESULT: PASS   (18 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环真跑 + cid 缓存双向覆盖)`

- 18/18 **A==B 逐字节相同**（含两条新增 fail-open 用例）；`viol=0`、`unwritten=0/0`、`Σnq == m` 全过。
- `ok=40/40` 于全部 CSR 档；`ok=0/40` 于三条退化档（`r0-allminus` / `degenerate-bigr` / `k2048-d3-degrade`）
  ⇒ 入场门与退化门仍**一致**退回标量链。
- **光环仍真跑**：探针 id5 = `c4-real 256 / c4-ign 196 / c4-pool(超密) 16 / c4-r005 1021 / c4-gp1360 1022`；
  `c5-d3-f16-n61k` / `c5-d3-f32-n61k` / `nofit-n20k-m2k` 的 `halo == 0`（DD==3 与 scratch 预算门 fail-closed 未破）。
- **cid 缓存双向覆盖**（新增探针 id8 = 本核走缓存 / id9 = 本核 fail-open 重算）：
  `c4-real 40/0`、`c4-gp1360 40/0`（`cidBase = 1360` 最坏档仍全核缓存）、`c5f16 40/0`；
  新增两条 `npt + nq > pcap` 用例 **`nofit-cid-d3`（D=3 n=81920 m=5376 ⇒ 2048+135 > 2048）0/40**、
  **`nofit-cid-d2`（D=2 n=163840 m=1024 k=512 ⇒ 4096+26 > 4096）0/40** ⇒ 缓存装不下时走重算，输出逐字节不变。
- 判题形状读数（语义，不是性能）：`c5-d3-f16-n61k` `sort32=4188 / mrgsort=7670`、`c5-d3-f32-n61k` `4308 / 7444`
  ⇒ 排池/归并结构自洽（`1 <= nmrg/nsrt <= 12`）。

## 7. 预期收益 `[UNVERIFIED]`

本机无 NPU ⇒ **一切时间数字都是 `[UNVERIFIED]`，没有真机读数**。预期（依据：阶段 2/4 的逐点标量算术被向量化，
判题 c4/c5 的 `npt ≈ 512`、`nq ≤ 134`，每核每块省 `512×3` 次标量减乘夹取 ≈ 1536 条标量 op → 13 条向量 op）：

| 格 | 形状 | 预期 | 反证条件 |
|---|---|---|---|
| c5 | D=3 n=61440 m=5120 fp16 | 阶段 2/4 的标量算术占比小 ⇒ 预期 **−3 % ~ −8 %** | 若 sr 机读数落在 ±1 % ⇒ 该段本来不是瓶颈，这条线关闭 |
| c4 | D=2 n=20480 m=22272 fp32 | 同上，且 c4 的 `npt` 更小 ⇒ 预期 **−2 % ~ −6 %** | 同上 |

**预登记判据**：8/8 Pass 且 c5 `µs` 降幅 ≥ 2 %（c4 ≥ 1.5 %）才算兑现；否则视为"不是瓶颈"并回滚到父包。
⚠️ 抽样 bbox 在**小 n**（c6 `n < 8192` ⇒ 每核 ≈200 点）上收益为 0，8 段 × 16 点抽样仍要读 128 点
（≈ 同量级）⇒ 本包**不解决 c6**，也不解决 µs 四格（那四格根本不进 CSR 臂）。
