# S2+S4 同排序（一次排序干掉 S2 3 次/点 + S4 2 次/点）—— 逐行施工图

日期 2026-12-03 ｜ 目标包名 `ops/radius/v2253-s2s4-sort/`（lead 原定 `v2253-s4sort-phase1`，**靶子已改**：S4-only 是净负的，见 §0）
基线 `ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp`（md5 `17eafcaff0625e77a16e9996beed97f9`，338 009 B，6 078 行）
状态：**设计完成到可施工；两个槽位活性未审计（§7.3），这是执行第一步必须先做的验证。**

---

## 0. 为什么不是 S4-only（止损依据，已报 lead 并采纳）

S4 的游标 `L4797-4805` 只值 **2 次 UB 访问/点**，换成排序后仍要 1 次读 ⇒ 净删 410 次 = 3 034 cyc；
而排序 1 400 + 键 600 + 游程 400 + 置换 `Gather` 4×250 = **3 650 cyc** ⇒ **净 +600 cyc（更慢）**。
必须让同一次排序同时干掉 S2 的 3 次/点（`cidA` 读 + `cAcc` 读改），才回本 ⇒ 本图即合并版。

**收益预期（`[UNVERIFIED]`，CPU shim 只证语义）**

| 形状 | 删（次/点×点） | 新增 cyc/核 | 净 cyc | 净 µs |
|---|---|---|---|---|
| c3（410 点/核） | 5×410×7.4 = 15 170 | ≈7 900 | −7 300 | **−4.1** |
| c4（615 点/核） | 5×615×7.4 = 22 755 | ≈9 700 | −13 000 | **−7.2** |
| c5（1 434 点/核） | 5×1 434×7.4 = 53 058 | ≈15 500 | −37 600 | **−20.9** |

（`7.4 cyc` = UB 标量访问价；`1 cyc = 0.5556 ns @1.8 GHz`，见 `build/OPLAW.md` §2）

---

## 1. 改动面（唯一变量：点直方图 + 点散点换族）

| 位置 | 现状 | 新路径 |
|---|---|---|
| **S2** 点循环（锚 L4514，体 L4516-4552） | 每点：`cidA.GetValue(t)` + `cAcc.GetValue(cid)` + `cAcc.SetValue(cid,+1)` + `cidP.SetValue(..)` = **4 次** | 排序 + 游程 ⇒ **只留 `cidP.SetValue` 与否**（见 §6.4），删 3 次 |
| **S4** 点循环（L4757-4818，`myf` 分支 L4798-4800） | 每点：`cAccI.GetValue(cid)` + `cAccI.SetValue(cid,dst+1)` = **2 次** | 读 `dst` 平面 **1 次**，删 1 次 |

**编译期闸**（其余组合逐字节走旧路）：
```
newPath = (DD == 2) && FP16 && myf && f16s && (!useHalo) && cidCache && (C <= 1024) && (len >= 64)
```
- `DD == 2 && FP16` ⇒ 覆盖 c3/c4/c5 的判题签名（c6 是 `kW`/`!spOK` 档，不依赖本路径）。
- `myf` / `f16s` / `!useHalo` / `cidCache` ⇒ 都是 S4 里已存在的运行期布尔，用在**块级**判断（不改语义，只选实现）。
- `C <= 1024` ⇒ `ftab` 容量闸（§5）。
- `len >= 64` ⇒ `Sort32` 要 `n % 32 == 0 ∧ n ≥ 64`（`nb = n/32 ∈ [2,64]`）；尾部块 `len < 64` 或 `len % 32 != 0` 时**整块走旧路**（≤ 31 点的尾块，成本可忽略）。
- **`!spOK` / `useHalo` / `kW` 不需要闸**（复合键保住格内 j 序，§4.2）。

---

## 2. `j` 序契约（为什么可以无条件换序）

- `RadiusSortPoolG`（L5081，`if (spOK && !useHalo)`）对**整池**按 `-j` 重排 ⇒ 池内 `ppj[0,real)` 严格 j 升序；
  同一池内 j 唯一 ⇒ 排序结果**与输入排列无关**。
- `!spOK` 标量腿（L5297-5321）从 `u.hits`（=池顺序）**插排取前 kk 个 j** ⇒ 等价于"j 最小的 kk 个"，
  与扫描序前 kk 个一致 **当且仅当池内同格点保持 j 升序**。
- `sCnt[s] = cOff[c+1] - cOff[c]` 只吃计数 ⇒ 与格内顺序无关。
- ⇒ **本设计用复合键保证"格内 j 升序"这一条不变量**，于是**所有臂（`spOK` / `!spOK` / `useHalo`）逐位安全，无需第二闸**。

---

## 3. 复合键（fp32 精确，无法被舍入破坏）

```
key[i] = -( (float)cid_i * 2048.0f + (float)idx_i )      // idx = 块内下标 ∈ [0, len) ⊂ [0, 512)
```
- `Sort32`/`MrgSort` 是**降序**（`RadiusSortPoolG` L3813 `Muls(u.dd, u.ppj, -1.0f)` 就是为了把 j 翻成升序）
  ⇒ 键取负后"降序" = `cid*2048+idx` **升序** = 先按格、格内按 idx 升序 ✔
- **精确性**：`cid ≤ C-1 ≤ 1023`、`idx ≤ 511` ⇒ 最大值 `1023*2048+511 = 2 095 615 < 2^24 = 16 777 216`
  ⇒ fp32 尾数 24 bit **完全精确、零舍入** ⇒ `!spOK`/`useHalo`/c6 全部逐位安全。
- 若将来 `C > 1024`：闸门关掉走旧路（不降级、不丢点）。
- 补位：块长 `len` 已是 32 的倍数，`raw/cidA` 尾部 lane 是上一块的残值 ⇒ **补位键必须显式写 `-1e30`**
  （降序末位），且 `cid` 补位填 `C`（越界值只在 `cOff[cid]` 里被读到，见 §6.3 的"只写 `[0,len)`"保护）。

---

## 4. 键的构造（4 条向量 op + 2 张表，不用被禁的 `Cast`）

`(float)cid` 只能靠查表：`fcid = Gather(ftab, 4*cid)`，`ftab[i] = (float)i`。
`4*cid` 用本仓真机验过的形状（`RadiusCsrGatherTab` L3935 / L4495）：`Add(t2,cid,cid)` → `Add(t4,t2,t2)`。

```
1  Adds<int32_t>(t2, cid, 0, n8)              // 可选：先把 cid 搬进工作平面（若直接读 cidP 可省）
2  Add<int32_t>(t2, cidP, cidP, n8)           // 2·cid
3  Add<int32_t>(t4, t2, t2, n8)               // 4·cid
4  Gather(fcid, ftab, t4<uint32>, 0, n8)      // (float)cid
5  Muls(key, fcid, 2048.0f, n8)               // cid*2048
6  Add(key, key, ramp, n8)                    // + idx（ramp = float[0..n)，`Add` 不是 `Adds`）
7  Muls(key, key, -1.0f, n8)                  // 取负 ⇒ 降序排序后为升序
   PipeBarrier<PIPE_V>()
```
- `n8 = len`（已保证 32 B 对齐：`len % 8 == 0` 由 `len % 32 == 0` 蕴含）。
- `ramp` = float `[0..n)`：8 个 `SetValue` + 6 个倍长 `Adds`（照 `RadiusSortTabs` L3735 的写法），**一次/核**。
- `ftab` = float `[0..C)`：同上，**一次/核**（≈300 cyc）。
- 顺序注意：第 6 步 `Add(key, key, ramp)` 若 `ramp` 与 `key` 在同一平面会自身叠加 ⇒ ramp 必须独立。
- **对齐**：`ftab`/`ramp`/`t2`/`t4`/`fcid`/`key` 的基址必须 32 B（8×fp32/int32）对齐。

---

## 5. UB 槽位（DD==2 死区，**零增量**；DD==3 一律走旧路）

`RadiusCsrUB<DD>` 别名表（L3602-3638）算出的地址（DD==2，`ccap=1280`, `pcap=4096`, `pblk=512`）：
`oPX=46 080`、`oPZ=78 848`、`oPJ=95 232`、`oR3=172 544`、**`oOF=184 832`**、`oSA=188 928`、`ubEnd=188 928`、`oRM=188 928`、`ubEndR=190 976`。

| 槽 | 地址 | 大小 | 用途 | 依据 |
|---|---|---|---|---|
| `ftab`（float `(float)i`） | `oPZ + 5*pblk*4 = 89 088` | `C*4 ≤ 4 096` | 查表 | `ppz` 在 D=2 是**死平面**（L3624-3626），`cidA..cidE` 占 `oPZ..oPZ+10 240`，余 `6 144` ✔ |
| `ramp`（float）+ `idx0`（int32） | **`oOF = 184 832`** | 2 × `n*4` ≤ 4 096 | 键坡道 + 排序初值 | `oOF..oSA` 在 DD==2 空闲（`off8` 别名到 20480）✔ |
| `spA2/spB2`（排序对缓冲） | 待定，§7.3 | 各 `2n*4 ≤ 4 096` | `RadiusSortGP` ping-pong | **本图最大未决** |

对齐核对：`89 088 % 32 = 0` ✔、`184 832 % 32 = 0` ✔、`78 848 % 32 = 0` ✔。

**⛔ 三个"看起来能用、其实有毒"的槽（本图最要紧的发现）**
1. **`u.spB`（DD==2 = 30 720）不能在 S2/S4 用** —— 它与 `cAcc`（30 720..35 840）、`qAcc`（35 840..40 960）**重叠**；
   `cAcc` 在 S4 是写游标、`qAcc` 在 L4819 初始化 ⇒ 用 `spB` 会毁游标。
2. **`u.sramp`（DD==2 = 5 120）别名 `cMy`**、**`u.off8`（DD==2 = 20 480）别名 `qMy`** ⇒
   S5 里 `RadiusSortTabs(u.sramp, u.off8, …)` 会覆盖 `cMy/qMy`。**S4 依赖 `cMy`（L4750）** ⇒
   **新路径绝不能复用 `sramp/off8`，必须自带 `ramp/idx0`**（§5 表的第 2 行）。
3. `u.row32`（`oR3`，2048 int32 = 8 KB）在 S2/S4 时刻的活性**未审计** ⇒ 不要赌（§7.3 列为候选，需先核）。

---

## 6. 执行序列（每块，`!useHalo && DD==2 && FP16 && myf && cidCache`）

### 6.1 S2 段（替换 L4516-4552 的点内层）
```
A. 建 ftab / ramp（一次/核，节 4 的尾注）
B. 键：节 4 的 1-7 步
C. 排序：res = RadiusSortGP<DD>(u, key, idx0<uint32>, n)
   —— 需 idx0[i] = i（元素下标，非字节偏移；`RadiusSortPoolG` 之后 `Add(h,h,h)`×2 才变字节）
D. 置换：Gather(perm, res<int32>, off8_local, 4, n)      // 取每对的第 2 lane = 原下标
          Add(perm, perm, perm, n) ; Add(perm, perm, perm, n)   // ×4 = 字节偏移
   （`off8_local` = 8i 坡道，与 `ramp` 同槽，一次/核）
E. 重排 cid：Gather(cidS, cidP, perm, 0, n)              // ← 第 1 次 Gather
F. 游程：d = Sub(keyS, keyShift)                          // keyS = Gather(key, perm, 0, n)（第 2 次）
   其中 keyShift[i] = keyS[i-1]（由 §5 的 `ramp` 槽做 1 lane 偏移的 `Gather`，第 3 次；lane0 填 dummy）
   t = -d ≥ 1；格内 t==1、跨格 t≥(2048-511)=1537
   isStart = Adds(Mins(t, 2.0f), -1.0f)                   // 格内 0、跨格 1（2 条 op，无 `Abs`、无比较）
   sv = Mul(iRamp, isStart)                               // iRamp = float[0..n)（复用 ramp 槽）
G. prefix-max（游程起点）：9 级倍长，`Max(dst+2^k, dst+2^k, dst[0..cnt))` 或 `Adds` 偏移写法
   —— 参照 `RadiusSortTabs` L3735-3740 的倍长用法（**真机已跑**），共 9×(1 op) + 9 道 `PipeBarrier<PIPE_V>`
H. rank = Sub(iRamp, runStart) ; dst = Add(rank, cOffG)  // cOffG = Gather(cMy<float>→int, 4·cidS)（第 4 次 Gather）
I. 计数散回（给 S3 的 40 核 reduce 用）：仅对 nrun（≤C≤1024，实际 ≈244）个 run 起点做
   `cAcc.SetValue(cidS.GetValue(rs), (float)runLen)` —— **2 次访问 × nrun**
```
### 6.2 S4 段（替换 L4797-4805）
```
dst = (int32_t)dstP.GetValue((uint32_t)t)        // 1 次 UB 读（原 2 次）
… 其余不动（PACKV 拼字 + pSJ 两次 GM 标量存保持原样）…
```
**注意**：S4 会重跑一遍 `RadiusCsrLoadPts` + 键 + 排序（S2 与 S4 各自一块、互不复用）⇒ **排序成本 ×2**。
若想省，把 `dst` 平面在 S2 时**落回 cMy 之外的全局缓冲**不可能（无 GM scratch）
⇒ 接受"排两次"。**这是本设计的主要浪费点，也是 §9 的反证条件之一。**

### 6.3 块尾保护
- 排序只对 `[0, n)` 有效，`n = len`（32 的倍数）；GM 写循环仍是 `for (t = 0; t < len; ++t)` ⇒ 补位永不被写出。
- `dst` 平面的补位 lane 会是垃圾值，但**不被读**。
- `pXY/pSJ` 的地址仍由 `cMy[cid]+rank` 决定，与旧路**逐点相同** ⇒ 输出逐字节可比。

### 6.4 `cidP` 那一写是否保留
旧 S2 每点写 `cidP[cidBase+pb0+t] = cid`（`cidCache` 用）。新路径已经有 `cidS`（排序后的 cid）
⇒ **若 `cidCache` 只服务 S4，可把 S4 的 `cid` 改成从 `cidS` 读（同一次置换）** ⇒ 再删 1 次/点。
**但**：`cidP` 是否被 S3/S5 读取必须先核（`§7.1`）。未核前**保留**，不要顺手删。

---

## 7. 执行前必须核的三件事（按顺序，做完才能写码）

### 7.1 `cidP` 的消费者审计
`grep -n "cidP" radius.cpp` ⇒ 列出所有读点。若只有 S4 读 ⇒ 走 §6.4 的"再省 1 次/点"；
若 S3/S5 也读 ⇒ 保留写入，本包只吃 3+1 次/点。

### 7.2 `C` 的运行期上限
`C` 是 `(uint32_t)C` 传进 `Adds` 的**运行期**变量，`ccap = 1280` 是表容。必须确认判题四格形状（c3/c4/c5/c6）
的 `C = gx*gy` 都 ≤ 1024；**任何一格 > 1024 ⇒ 该格自动走旧路**（闸门已写，但要报出实际 `C` 值）。
产出：`build/v2253_c/*.log` 里的 `C=...` 逐格记录。

### 7.3 排序对缓冲（`spA2/spB2`）的落址 —— **唯一未决**
`RadiusSortGP` 需要两块 `2n` float 的 ping-pong（n=512 ⇒ **各 4 096 B**）。DD==2 的已知死区：
`ppz` 尾 `6 144 B`（已被 `ftab` 占 ≤4 096 ⇒ 余 ≥2 048，**不够 4 096**）、`oOF..oSA` `4 096 B`（已被 `ramp+idx0` 占 4 096 ⇒ 满）。
三条出路，按优先级：
1. `u.row32`（`oR3`，8 KB）在 S2/S4 时刻若空闲 ⇒ **一块解决**（先 `grep row32` 核活性）。
2. **分两半排**（n=256）：对缓冲各 2 048 B ⇒ 塞进 `ppz` 尾 + `oOF` 剩余即可，代价是排序调用 ×2。
3. 把 `ftab` 缩到 `C ≤ 512` 的形状（c3/c4/c5 实测 `C` 未知，可能都在 244~576）⇒ 腾 2 KB。
**禁止**：动用 `spA/spB`（§5 的毒槽 1）、`sramp/off8`（毒槽 2）、越过 `ubEndR = 190 976`（自律线 188*1024 = 192 512，
新码本包只允许 +0 B，因为 190 976 已用掉 v2221 的坡道预算）。

---

## 8. 门禁（缺一不可）

1. `python -B build/v2202_suite/run_suite.py v2253-s2s4-sort` ⇒ **34/34**（逐字节对拍）。
2. **`bn=40` 判题拓扑**：每核 `ok` 计数 + `Σnq == m`（AGENTS.md 纪律 ⑳，参照 `build/v1032_pc.py`）。
3. **触发计数校验**：插桩统计"新路径真跑了多少次 / 每块 `n` 的分布"，必须 **> 0 且覆盖全部点块**；
   按 AGENTS.md ⑳ 的教训（`v1231-idrow` 七门全绿但机制只真跑 2 条）⇒ **只报"全绿"不合格**。
4. 红线：4 文件总 < 390 000 B、`CRLF = 0`、`currentWorkspace[0] = 0`、32 B 写粒度、
   禁 `PRINTF`/`getenv`/`ArithProgression`/`Duplicate<int64_t>`/`unsigned↔float` 强转（要 `(float)(int32_t)x`）。
5. **UB 布局 `static_assert`**：`ftab/ramp/idx0/spA2/spB2` 互不重叠且不与 `cAcc/qAcc/cMy/qMy/ppz/cidA..cidE` 重叠
   （照 L3688-3689 的写法）。
6. 与基线逐格比 `g_n_get/g_n_set`（预期每核 −1 230 次 on c3）。
7. **严禁提交平台。**

---

## 9. 预登记反证条件（跑完必须逐条对）

| # | 反证条件 | 判定 |
|---|---|---|
| 1 | c3 实测 **> 61.4 µs**（比 `v2221` 慢） | 排序成本被低估，`MrgSort` 提议价不对 |
| 2 | `bn=40` 出现任一核 `ok=0` | 闸门/补位有洞，整块回退 ⇒ 收益归零 |
| 3 | 34/34 出现任一 `mismatches > 0` | 复合键/游程语义错（优先查 `isStart` 的 t==1 判据与跨格 t 下界） |
| 4 | 新路径触发次数 < 点块总数 | 闸门过严（`len>=64` 或 `C<=1024`），机制没被验证 |
| 5 | c5 改善 < 10 µs | 散回成本或 `Gather` 价被低估 ⇒ 该族只值 c5 的 4% |

**止损线**：若 §7.3 的槽位审计做不出"零增量 + 互不重叠"的方案 ⇒ **直接放弃本设计**，
退回"`cidCache=0` 变体"（已验证形态，S2 少 1 次/点 ≈ −1.7 µs）。

---

## 10. 逐行的"为什么不是已封方向"

- 不是"造表向量化"（§0.5 第 1 条）：本包不换任何表的构造形态，`ftab/ramp` 用的是**真机已跑**的
  `SetValue + 倍长 Adds`（`RadiusSortTabs` L3735、`RadiusCsrGatherTab` L3935）。
- 不是"写端攒批"（§0.5 第 4 条）：GM 逐点标量存**一次都不动**（那 16 400 cyc/核仍是 S4 最大单项）。
- 不是"空间重排点"族：不按空间重排，只在**核内块**里按 `(cid, idx)` 排，且**保持格内 j 序**。
- 不是 `v1032`/`v1290` 那类"依赖每核工作量的分支"：闸门是 `C<=1024` + `len>=64`，与核数无关；
  但**仍须按纪律 ⑳ 跑 `bn=40`**。
