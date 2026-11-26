# v1290-qtile8 —— 8 条查询一组的整行组装 + 一次 `MTE3_V`（cells 臂）

**状态：未发（无真机、无判题额度）。本地七门全绿 = 只证语义，不证性能。**

## 1. 血统

- 父包：**`ops/radius/v940-c2vec`**（整目录复制）。
- 父包 `op_kernel/radius.cpp`：**134 063 B**、`md5 3FDCDA81…`（2201 行）。
- 本包 `op_kernel/radius.cpp`：**138 839 B**、`md5 E4C23C9209DE9D2B63CDC14E0E1D9471`、
  `crc32 C8A302F8`、2271 行、`\r\n = 0`。
- **`op_kernel/radius_tiling.h`（`1036A150…`）、`op_kernel/tiling_key_radius.h`（`617ECDA0…`）、
  `op_host/radius.cpp`（`0EF3BB2B…`）与父包逐字节相同**（md5 已核）。
- 父包的设计论证（ab 包络、段压实、格路由）仍有效，见 `ops/radius/v940-c2vec/NOTES.md`，本文件不重复。

## 2. 唯一变量（具体到行）

只改 `op_kernel/radius.cpp` 的 `RadiusCellExact`（本包 L1552 起）：

- 外层 q 循环由 `for (q=0; q<nq; ++q)` 改成 `for (q0=0; q0<nq; q0+=8)` + 组内 `for (qq=0; qq<rem; ++qq)`；
- 父包 L1581–1601（每条查询 `Duplicate` + 3×`Cast` + 5 个屏障 + 2×`DataCopyPad` + **一条查询等一次 `MTE3_V`**）
  改成：命中的查询只把原料搬进 tile 的第 `qq` 段（`Duplicate(i32tie[qq*kk], i, kk)`、
  `Adds(idtie[qq*kk], ids, 0.0f, kk)`），8 条定下来后**一次** 512 lane 组装
  （`Cast(o0tie←i32tie)` / `Cast(cvtie←idtie, CAST_ROUND)` / `Cast(o1tie←cvtie)`）
  + 16 次单块 `DataCopyPad` + **一次** `SetFlag/WaitFlag<HardEvent::MTE3_V>(0)`（L1681/L1682）。

**逐字节等价的依据**：`GatherMask`、干跑校验（末位非负 + `ignSame` 二分）、
逐命中标量循环、first-K 同序、`counts` 记账 —— **全部是父包那几行原样搬家**，只把 lane 基址换成 `qq*kk`；
`Adds(x,y,0.0f,k)` 对"非负升序整数"是恒等拷贝（干跑已保证非负），故 `o1` 仍走父包的
float→int32(`CAST_ROUND`)→int64 原路。

**两条 fail-closed 回退**：① `tiles = (kk<=64) && ((kk&7)==0)`（`k=128` 装不下；`kk&7` 是真机 32 B
基址要求，cells 臂本身已要求 `k%8==0`）；② 末组 `rem<8` ⇒ **整组**回退逐查询原路（不跑半组）。
任何一条不满足都回到父包原文，结果同值。

**UB**：`o0tie`/`o1tie`（int64 512 lane）落在 `plane(1)` 的死区 `[24576,32768)`；
`idtie`/`i32tie`/`cvtie`（各 2048 B）落在空闲尾 `[182272,188416)`；UB 尾 188416/192512。两条 `static_assert` 守着。
`plane(0)`（v809 缓冲占用）、`plane(2)`（DD 相关）、`raw`/`halves` **一律不碰**。

## 3. 为什么不是已封方向

`AGENTS.md` §0.5 第 4 条明确写着写端"没测过"的正是**「命中先攒进 query-tile 的 UB、再按输出行落盘」**，
并要求"并进 query-tile 路径当配套阶段"——本包就是那个配套阶段的**组装/落盘一半**。
已封的三种是「QMc 收窄窗口」「靠空槽比例吃收益」「只换一种批量 `DataCopy`」，都不是本包做的事。

## 4. 预登记判据（施工前写死）

- 语义：七门全绿。已达成 → 见第 5 节。
- 覆盖：`bn=40` 必须有核真正进批量分支且 `Σnq == m`。已达成（`build/cb01/qtile/`）。
- **价值（照实）**：判题机 c4/c5 是 `h=37 < k=64`（`build/cb01/qvs/REPORT.md` L102/L103），
  而本包的批量门是父包的 `nh >= a.k` ⇒ **判题密度下触发次数 ≈ 0 ⇒ 预期收益 ≈ 0**。
  本地实测翻越点在 `h ≈ k`（r=6→0%、r=12→12.9%、r=20→95.6%），与此判定一致。
  **⇒ 本包不要单独发；它的价值是"组装/落盘这条路已证逐字节等价"，供阶段 2/3（Q=8 把候选拼进同一条
  向量 op，替掉 `ids.GetValue`×37 + 74 次 GM 标量存）在真机上继续。**
- 反证条件：若真机在**稠密**（h≫k）fixture 上 c4/c5 不降 ⇒ 说明 `MTE3_V` 等待本来不是成本项（DMA 已在飞）；
  若判题读数变慢 ⇒ 说明 8 条一组的屏障/组装反而贵于逐查询。

## 5. 本地门禁（都是 CPU 桩，只证语义）

`_suite_vec 29/29` / `_suite_cells 8/8` / `_suite_seg 13/13` / `_golden_cmp 8/8 逐字节` /
`v1032_pc <本包> 40 → 8/8` / `_prefire_check 0 err 2 warn` / `host_syntax PASS`。
2 条 warn 是新增 `MTE3_V(0)`：父包那一对（L1597/1598）正是本包替换掉的那段，事件号 0 全文件独享、无嵌套 ⇒ 不冲突。
施工全过程、覆盖度逐核读数、价值判定的完整账在 **`build/cb01/qtile/NOTES.md`**。
