# v2248-csr-s4sort 施工图（**未建包、未跑门禁** —— 供下一轮直接执行）

日期 2026-12-03 ｜ 基线 `ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp`（md5 `17eafcaff0625e77a16e9996beed97f9`）
状态：**设计已逐行核对到可施工；本 agent 上下文耗尽，未写码、未跑 34/34、未在 `ops/radius/` 建任何目录。**

## 1. `spOK` 时序（lead 问 #1）—— **它在 S5 里，S4 看不见它 ⇒ 复合键不是可选项，是必须项**

- L4956 `bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= nmax));`
- L4962 `RadiusSortTabs(u.sramp, u.off8, nmax);`
- L4963 `spNmax = RadiusSortCalib<DD>(u, spPBase, u.sramp, u.off8, spLeg96);`
- L4966 `spOK = spCal && (al64 <= spNmax);`
- L5081 `if (spOK && !useHalo) { RadiusSortPoolG(...); }`

⇒ `spOK` 在**阶段 5（L4889 起）**才定，而 S4 在 L4740-4855。**S4 的散点无法按 `spOK` 分支**
⇒ 「只在新路径上设闸」不可行 ⇒ **必须让新路径无条件保持"同格内 j 升序"**，正是 lead 提的复合键。

## 2. 复合键 `-(cid * 2048 + local_idx)` —— 精确性确认（lead 问 #1 的第二半）

- 排序器是**降序**（`RadiusSortPoolG` L3813 `Muls(u.dd, u.ppj, -1.0f)` 就是为了把 j 翻成升序）
  ⇒ 键取负后"降序"= `cid*2048+idx` **升序** = 先按格、格内按 `idx` 升序 ✓
- fp32 尾数 24 bit ⇒ `cid*2048 + idx < 2^24` 当 `cid < 8192 ∧ idx < 2048`。
  实测 `local_idx` 是**块内**下标（`pblk = 512`）⇒ `idx < 512`；`cid < C ≤ 1024`。
  ⇒ 最大值 `1023*2048+511 = 2’095’615 < 16’777’216` ⇒ **全程精确、零舍入**。
  ⇒ `!spOK` 标量腿（L5297-5321 从 `u.hits` 插排取前 kk 个 j）、`useHalo`、`kW`(c6) **全都逐位安全，不需要第二闸**。
- 新增的硬约束：`Sort32` 要求 `n % 32 == 0 ∧ n ≥ 64`（`nb = n/32 ∈ [2,64]`）⇒ 块长要补到 32 的倍数，
  补位键取 `-1e30`（降序末位）⇒ **排序结果的前 `len` 位就是真实点**，GM 写循环只跑 `[0, len)` 即可，
  补位永远不会被写出。

## 3. 置换怎么拿（这是让第一阶段可写的关键）

`RadiusSortGP(u, sf, idx, n)` 返回**成对数组**（值, 原下标交替，2 lane/元素）；`RadiusSortPoolG` 的用法是
`Gather(u.hits, res<int32>, off8, pbase=4, n)` ⇒ **直接拿到"排序后位置 → 原下标"的置换**，
再 `Add(h,h,h)` ×2 变字节偏移，就能 `Gather` 重排**任意平面，包括 int32 的 `cidP`** ⇒
`cOff[cid]` 只需再一次 `Gather`（`Add(t2,c,c)`×2 造 `4·cid`）⇒ **完全不需要 `(float)cid` 的逆运算、不需要 Cast**。

## 4. 唯一的未决阻塞点：`(float)cid` 的合法来源

排序键要 float，而 `cid` 只有 int32。三条路：
1. `Cast(float←int32)` —— **禁用**（v371 RE）。
2. `Gather(ftab, 4·cid)`，`ftab[i] = (float)i` —— 合法且快（8 个 `SetValue` + 6 个倍长 `Adds` ≈ 300 cyc，
   **一次/核**），但要 **4·C 字节的 UB 槽**（`C ≈ 244` ⇒ 976 B；若 `C = 1024` ⇒ 4 KB）。
   **这个槽位还没审计**（`RadiusCsrUB` 的 188 KB 布局里没有现成空位，`RadiusCsrGatherTab` L3935 只产
   **int32 字节偏移表**，不是 float 表）⇒ **下一步第一件事：在 `RadiusCsrUB` 里找一个 ≥C floats 的活槽**
   （候选：`u.tmp`/`u.dd` 在 S4 时刻是空闲的，但 S5 要用；`u.row32` 是 int32 且只在 S5/S6 用）。
3. 绕开 float：把 `cid` 塞进 `j` 的低位？**不行**，`j` 是契约量、会被写出。

## 5. S4 改造的精确落点

- 现行 S4 点循环 **L4757-4818**，块 `[pb0, pb1)`（`pblk = 512`），`cid` 取自 `cidP` 的 `cidBase + pb0 + t`。
- 现循环每点 4R+1W（PACKV 后 3R+1W）UB 标量 + 2 次 GM 标量存（`pXY`/`pSJ`）。
- 新路径每点：**1R（`dst` 平面）+ 3R（排序后的 x/y/j）**，游标的 `1R+1W` 消失 ⇒ **−2 次/点 = 820 次/核**
  = 6 068 cyc；**GM 那 2 次存一分不省**（16 400 cyc，仍是最大单项）。
- **`u.sramp`/`u.off8` 现在在 L4962（S5）才初始化，在 S4 之后** ⇒ 第一阶段必须把
  `RadiusSortTabs(u.sramp, u.off8, nmax)` **上移到 S4 之前**（它只建表、无副作用；约 600 cyc）。
  或者给 S4 单独调一次（更稳，避免影响 S5 时序）。

## 6. 成本重算（比我先前的预估低：S4 的省被新增向量工作抵掉一部分）

| 项 | cycle/核 (c3) |
|---|---|
| 删：游标 1R+1W × 410 | **−6 068** |
| 加：`RadiusSortGP` 410 元素（13 `Sort32` + ~8 `MrgSort`，按本包实测 `mrgP` 价） | +1 400 |
| 加：复合键（`Gather`+`Muls`+`Add`+`Muls` + 1 lane 偏移读） | +600 |
| 加：游程 = 1 次移位读 + `Sub`+`Mins`+`Adds`+`Mul`，prefix-max 9 步 × (`Adds` 偏移 + `Max`) | +400 |
| 加：置换重排 cid / `cOff[cid]` / `dst` 拼装 ≈8 op | +300 |
| 加：`RadiusSortTabs` 上移（一次性） | +600 |
| **净** | **≈ −2 800 cyc ≈ −1.6 µs** |

⇒ **第一阶段 c3 只有 −1.6~−2.2 µs**（我上一封信写的 −3.4 是高估，因为漏算了排序/游程/建表）。
c4 ≈ −2.5、c5 ≈ −5.6 µs。**真正的钱在第二阶段**（S2 直方图并入同一趟排序：−4~−7 µs，且排序成本被摊薄一半）
⇒ 第一阶段的定位应诚实写成「**为第二阶段买保险的架构步**」，不是靠它自己兑现分数。

## 7. 第一阶段门禁清单（下一轮直接照做）

1. 新包 `ops/radius/v2248-csr-s4sort/` = `v2221-s4pack-c4dma` 整目录复制；kernel md5 记录在 NOTES.md。
2. `RadiusCsrUB` 里加 `oFT`（float `(float)i` 表，`C` 个）＋ 槽位审计（`static_assert` 互不重叠，照
   L3688-3689 的写法）；新码只在编译期签名 `DD == 2 && FP16` 下产生，其余分支逐字节不动。
3. `python -B build/v2202_suite/run_suite.py v2248-csr-s4sort` 必须 **34/34**；
   再跑 `bn=40`（判题拓扑）报每核 `ok=1` 计数与 `Σnq == m`。
4. 红线：源码 `< 390 KB`、`CRLF=0`、`workspace[0]=0`、32 B 写粒度、`bn=40`、无 `PRINTF`/`getenv`。
5. 插桩对比：新包 vs `v2221` 的 `g_n_get/g_n_set` 每核计数（预期 −820）。
6. **严禁提交平台。**
