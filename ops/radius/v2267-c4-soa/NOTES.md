# v2267-c4-soa —— c4 全批化（SoA）：把「每查询一次 V→S」压成「每 8 条查询一次」

> **sid = 未发。** 本包只在本机跑过 CPU shim 门禁与插桩，**没有任何判题机读数**；
> 下面所有时间/收益一律 `[UNVERIFIED]`。

| 项 | 值 |
|---|---|
| 血统（整目录复制，一字不改） | `ops/radius/v2265-c5-postS-ign` |
| 底盘 4 文件 | host 22 801 B `3a9117f4cbec71b55c9dc38203abcd38` / tiling.h 1 562 B `1036a15004028cf2b3069319c56a7618` / tiling_key 3 430 B `afada4ae46bf3485043760dd0bd40bde` / kernel 343 185 B `94fe62d95b3e52ebaf3d16cc72872adb`；**合计 370 978 B** |
| 本包 4 文件 | host 22 801 B（**逐字节同底盘**）/ tiling.h 1 562 B（同）/ tiling_key 3 430 B（同）/ kernel **360 979 B** `f1ac627cb0a30f2e723b0d57acb380bb`；**合计 388 772 B**（红线 390 000，**余 1 228 B**） |
| 包 md5（4 文件按上序拼接） | `bdb9460aacf6c81ffdd5d27cecd91ebc` |
| 唯一变量 | `op_kernel/radius.cpp` 的 **8 个区间**（下表），其余 3 个文件零改动 |

## §1 唯一变量（逐区间，行号 = 本包口径）

| # | 区间 | 内容 |
|---|---|---|
| A1 | new L3643–3652 (+10) | `RadiusCsrUB` 里 DD==2 的落址常量 `oRA/oQA/oCA`（三张坡道） |
| A2 | new L3654–3657 (+4) | 三个 `LocalTensor<int32_t>` 声明 `pramp`/`qramp`/`pcast` |
| A3 | new L3702–3707 (+6) | 6 条 `static_assert`：坡道必须**恰好拼满** `[oPZ, oPJ)` 与 `[oRM, ubEndR)` |
| A4 | new L4927–4963 (+37) | 三张坡道的建表（`SetValue` + 倍长 `Adds<int32_t>`，**每核一次**） |
| A7 | new L5047–5055 (+9/−1) | 把 `u.ppz` 的池投毒**让开**坡道死区（只对 `<2,false>` 生效，见 §4②） |
| A5 | new L5172–5212 (+41) | 快路门 `soaBase/soaOK` + 坡道自检 + 池面 SoA 复制（每格一次） |
| A6 | new L5242–5362 (+121) | **SoA 批体**：`if (soaOK) { …每 8 条查询一批… } else {` |
| A6 | new L5633 (+1) | 旧 `while (q < qm)` 之后补上 `else` 的闭合 `}` |

**旧路一条语句都没动**（静态检查 ⑥ 逐行证明：本包相对底盘的 +229/−1 行**全部**能回指补丁器
`build/v2267_soa/apply_2267.py` 里声明的文本，唯一删除的那 1 行就是 A7 换掉的投毒）。
⇒ 除 c4 的命中格外，所有 shape 走的是**逐字节同一个旧路**。

## §2 为什么不是已封方向

`AGENTS.md` §0.5 闭的是「造表换形态」「blockDim」「屏障数量」「写端攒批」「FMA」「fp16 打包」
「块级 AABB 预筛 / 一维 F2 桶 / 标量 qgrid」。本包改的是**查询维的批处理粒度**（SoA 铺 lane），
即 §0.2 明确仍开着的第 ① 条（query-tile 向量化）里**唯一没做过的形态**：把 8 条查询铺满 2048 lane，
让 `CompareScalar`/`GatherMask`/`Cast` 一次服务 8 条查询，从而把「每查询一次 V→S」降为「每 8 条一次」。

## §3 设计

### 3.1 快路门（逐条都要，任一不满足 ⇒ 掉进旧路）

```
soaBase0 = (DD == 2) && (!FP16) && spOK && (!useHalo) && (al <= 256u)
           && (a.k == 64) && (qn >= 8) && (!kW)
soaOK    = soaBase0 && (!postS) && 坡道自检
```

* `DD == 2 && !FP16` ⇒ 只对 `RadiusGlobalCSR<2,false,·>` 实例化出**真实代码**；`<3,·>`、`<2,true>` 里整段被编译期折死（**这些格零代价**）。
  ⇒ 八个用例里**只有 c4 可能命中**（c3/c5/c7/c8 是 D=3 或 fp16；c1/c2/c6 的 `k < 64`，`a.k != 64` 直接把门关掉）。
* `spOK` ⇒ `RadiusSortPoolG` 已把整池排好：`ppj[0,real)` 是 **j 严格升序**的哨兵、`ppx/ppy` 已按 j 重排。
* `!postS` ⇒ postS 腿跳过了整池排序，上面那条前提不成立（c4 里 39/45 个候选格就是被它抢走的）。
* `al <= 256` ⇒ 槽宽固定 256 lane，8 条查询恰好铺满 `wcap/2`。
* `a.k == 64` ⇒ `kk8 == kk == 64`，压实后每行 64 个 int64。

### 3.2 SoA 布局与三张**字节**坡道

`Gather(dst, src, idx, base, count)` 的 `idx` 装的是**字节**偏移（本仓 15 处调用点一致：`off8[i] = 8i`、
`base ∈ {0,4,8}` = 分量号×4）⇒ 三张表全部 **×4**：

| 表 | 定义 | 尺寸 | 落址 |
|---|---|---|---|
| `pramp` | `(j & 255) * 4` | 2048 × int32 = 8 KB | `[oPZ, 87040)` = `ppz` 前半 |
| `qramp` | `(j >> 8) * 4` | 2048 × int32 = 8 KB | `[87040, oPJ)` = `ppz` 后半 |
| `pcast` | `((j >> 6) * 256 + (j & 63)) * 4` | 512 × int32 = 2 KB | `[oRM, ubEndR)` = fp16 档 `rmp` 尾 |

* `pramp` ⇒ 池面复制：`dst[j] = src[j & 255]`，一次 `Gather` 把 `al ≤ 256` 的池面铺成 8 份；
* `qramp` ⇒ 查询广播：`dst[j] = qcb[(j>>8)*4 / 4]`，一次 `Gather` 把 8 条查询的 x（或 y）铺成 8×256；
* `pcast` ⇒ 压实归位：`[t*64 + s] ← [t*256 + s]`，一次 `Gather` 把 8 个 256-lane 槽的前 64 lane 拼成 512-lane 连续行。
* 建表只允许「8 个 `SetValue` + 倍长 `Adds<int32_t>`」：`Adds<int32_t>` 是判题机证实活着的原语（`v719-tabdouble` 8/8），
  而整型乘法 / 整型坡道生成 / `int`↔`float` 造表各自判负（v365/v370/v371/v640）。倍长时加数取 `(sp & 255)*4`
  而不是 `sp*4`（`sp ≥ 256` 后 `sp & 255 == 0` ⇒ 加 0 ⇒ 256 周期自然接上）。
  建表价 ≈ 45 条 op **每核一次**。

### 3.3 批体（每 8 条查询）

```
① Gather(qxT, u.qcb[q], qramp, 0u, w)          // 8 条查询的 x 广播
   Gather(qyT, u.qcb[qw+q], qramp, 0u, w)      // 8 条查询的 y 广播      (w = nb*256)
② Sub(u.tmp, pxT, qxT, w); Mul(u.tmp, u.tmp, u.tmp, w)
   Sub(u.dd,  pyT, qyT, w); Mul(u.dd,  u.dd,  u.dd,  w)
   Add(u.dd,  u.dd,  u.tmp, w)                 // 不用 FMA（单次舍入会改末位 ⇒ 必 WA）
③ ignore_same_index：标量二分定位 `pLane[t]`，把 8 个自身槽位写成 `3.0e38f`；
   否则 6 条 op 的 `Adds/Mul/Mins/Adds/Muls/Add` 版（`-(float)(int32_t)qi2`）
④ CompareScalar(u.msk, u.dd, a.r2, CMPMODE::LE, w)      // 一次 2048 lane
   Duplicate(u.dd, -1.0f, w)                            // 见 §4①
⑤ for tq in 0..nb: GatherMask(ddI[tq*256], u.ppj, mskU[tq*8], true, al, {1,1,0,0}, nhv[tq])
                    （回读 `nhv[tq]` 在**一次** PipeBarrier<PIPE_ALL> 之后统一做）
⑥ Cast(tmpI, u.dd, CAST_NONE, w) → Gather(u.row32, tmpI, pcast, 0u, nb*64)
   → Cast(u.row64(), u.row32, CAST_NONE, nb*64)          // float→int32→int64，一次算完 8 行
⑦ SetFlag/WaitFlag<V_MTE3>，然后逐行 `pCN[qi]=cnt` + DataCopyPad(gO1[qi*kk], row64[tq*64], …)
```

`GatherMask` 之前先把整段查询面**填 float `-1.0f`**，压实只覆写 `[0, nh)` ⇒ `[nh, 64)` 天然是 `-1` ⇒ 行内
「空槽 `(-1,-1)`」的契约由**预填**保证，不需要逐槽清零。一条 `Cast` 把 `-1.0f` **数值**转成 `-1`（不是位重解释）。

### 3.4 等价性（为什么与旧路逐字节相同）

1. **候选顺序**：`RadiusSortPoolG` 之后 `ppj[0,real)` 是 j 严格升序；`GatherMask` 按 lane 升序压实
   ⇒ `[0, cnt)` 恰好是「按扫描序取前 K 个」——与旧路逐查询 `GatherMask` 的语义完全一致。
2. **`[real, al)` 与 `[al, 256)` 的死区**：前者是 `POISON`(1e30)，后者是上一格残留（可能是 NaN）。
   `1e30 - qx` 的平方仍溢出成 `inf`/`1e30²`，`NaN <= r2` 按 IEEE **恒假**
   ⇒ 两者算出的掩码位**恒 0**，永不进压实。⇒ 不需要给 `ppx/ppy` 额外投毒，也不会污染任何有效 lane
   （本包因此**没有**扩宽投毒范围：`L4987–4992` 逐字节未动）。
3. **`ignore_same_index`**：旧路是逐查询在 `ppj` 上标量定位自身 lane；批体改成一次标量二分求出 8 个 `pLane[t]`，
   再把距离写成 `3.0e38f`（> 任何 `r2`）⇒ 位恒 0，与旧路同一语义。
4. **写回**：`out0` 沿用旧路的整行 `Duplicate(row32, qi, nc8) + Cast`；`out1` 走批体算出的 64 lane。
   两者都只写 `[0, kk)`，`kk = 64`。

## §4 与派工指令的 3 处**偏差**（必须如实记录）

**① 侧行 `-1` 的预填用 float `-1.0f`，不是 `Duplicate(ddI, (int32_t)-1, 2048)`。**
`ddI` 是查询面 `u.dd` 的 int32 视图；若真按 int32 填 `0xFFFFFFFF`，随后 `CompareScalar` 把**同一块内存按
float 读**（`0xFFFFFFFF` = `NaN`），`GatherMask` 写进去的 float j 位又会被 `Cast` 按 int32 解释
⇒ 得到的不是 j 而是 j 的位模式。**唯一自洽的写法**是：float 面填 `-1.0f`、`GatherMask` 覆写 float j、
一条 `Cast` 数值转换 `-1.0f → -1`（`Duplicate<int64_t>` 判负，`Cast(int64←int32)` 已判题机证实可用）。
⇒ 语义与派工意图一致（侧行空槽 = `-1`），实现必须走 float→Cast。

**② `u.ppz` 的池投毒被让开（`Duplicate(u.ppz, POISON, al)` ⇒ `if ((DD==3) || FP16 || f16s)`）。**
三张坡道落在 `[oPZ, oPJ)` = `ppz` 面。底盘在**每一格**（A5 之前，L5046）无条件给 `u.ppz` 投毒，
把坡道盖成 `1e30` ⇒ `Gather` 把 `1e30` 当字节偏移 ⇒ 越界（本地 `0xC0000005`，§5）。
对 `<2,false>` 实例，`ppz` 全文件只有这 6 处触及：`RadiusSortPoolG` 的 3 个 z 腿（`DD == 3`）、
阶段 5 的 `Cast/Gather` 解交错腿（`f16s`）、`RadiusCsrCidInt`/`RadiusCsrPrefixVec` 里的 `pz`/`E`
（两者在本文件**无调用点**）⇒ **该实例里 ppz 只被写、从不被读**。条件全是编译期/常量布尔 ⇒ 零运行时代价。
风险与反证：若某个我没审到的 shape 在 `<2,false>` 里读 `ppz`，A/B 会立刻 DIFF（§6 已对 5 个 fixture 逐字节相同）。

**③ 每格加 6 次 UB 标量读的坡道自检。**
`pramp[0]/[2047]`、`qramp[0]/[2047]`、`pcast[0]/[511]` 各查一次（期望 0/1020、0/28、0/7420）。
不匹配 ⇒ 本格 `soaBase = false` ⇒ **掉回旧路**（旧路永远正确），而不是把垃圾当字节偏移越界。
价 ≈ 45 cycle/格 ≈ 0.4 %（只对本来要进快路的格付）。这是"真机上不能再靠读代码保证不越界"的兜底。

## §5 本包最贵的知识：一次 `0xC0000005` 的根因

初版 34/34 全绿却在一个 c4 fixture 上 **exit `-1073741819`（`0xC0000005` access violation）、stderr 全空**。

* 先用「关掉快路」的临时副本证明改动 A1–A4（选址/声明/断言/建表）**行为中性**（输出与底盘逐字节相同）；
* 再在**生成的 TU**（`build/` 产物，非冻结文件）里插 9 个 `fprintf` 标记 + 重编
  （`build/v2267_soa/locate_2267.py`）⇒ 最后打印的是池面复制 `S0`，`S1`（第一处查询广播 `Gather`）一次都没到
  ⇒ 崩在「建坡道之后、用坡道之前」。
* 对照：底盘 L5046 `Duplicate(u.ppz, POISON, al)` 每格无条件执行，而坡道正落在这个面上
  ⇒ `pramp` 被灌成 `1e30`，`shim` 的 `Gather` 是 `dst.p[i] = src.p[srcOffset[i]/4]` **无边界检查**
  ⇒ 远读 ⇒ AV。**这一类「数据被踩」在 CPU shim 上永远表现为 AV，不是错值** —— 定位靠标记法，不靠价。

## §6 本地门禁（最终产物 `f1ac627c…` 上跑的）

1. **34/34 PASS**（`python -X utf8 -B build/v2202_suite/run_suite.py v2267-c4-soa`）：
   `用例 34/34 PASS`；排序链覆盖 Sort32 11 / MrgSort 11 / `RadiusSortPoolG` 3；单元自检 PASS。
   ⚠️ 这 34 个用例**没有一格格子命中快路**（§6.2 的 b8 行同理）⇒ 全绿只证「旧路没被碰」，
   **不证新分支**。新分支的证据是下面第 2 条。
2. **A/B + 插桩（`build/v2267_soa/ab_2267.py`）**：底盘 vs 本包，同一 fixture 逐字节对拍，`bn = 40`（判题拓扑）：

   | fixture | ign | 输出对拍 | spOK A/B | poolG A/B | 候选格 | 快路格 | 落回旧路 | 批次数 |
   |---|---|---|---|---|---|---|---|---|
   | `p8-c4-n24k-m25600` (24576/25600/d2/k64/f32) | 0 | **SAME** | 1060/1060 | 1039/1039 | 1063 | **1024** | 39 | **3586** |
   | 同上 | 1 | **SAME** | 1061/1061 | 1033/1033 | 1063 | **1018** | 45 | **3592** |
   | `p8-c5-n57k-m5120-f16` (57344/5120/d3/k64/f16) | 0 | **SAME** | 1653/1653 | 0/0 | 1671 | 0 | 1671 | 0 |
   | 同上 | 1 | **SAME** | 1369/1369 | 0/0 | 1668 | 0 | 1668 | 0 |
   | `ab-c4-bn8`（同 c4，8 块） | 0 | **SAME** | 0/0 | 0/0 | 0 | 0 | 0 | 0 |

   *「候选格」= 走到门那一行的格数；「快路格」= `soaOK` 为真；「落回旧路」= 候选 − 快路。*
   ⇒ ① 新分支**真跑了**（c4 两档共 7 178 个批次 ≈ 每格 3.5 批 = 24 条查询 ÷ 8，数量自洽）；
   ② 落回旧路的 39/45 格是 `postS` 抢走的小格（`qn ≤ 8`），正是预期；
   ③ c5 全部落回旧路、`poolG` 与底盘同为 **0**（`DD==3` 编译期折死，连坡道建表都不生成）；
   ④ 五格**逐字节相同** ⇒ 旧路零回归 ＋ 快路与旧路**逐字节等价**。
   ⚠️ `bn=8` 那行「候选 0」说明**门对每核工作量敏感**（8 块时 `qn < 8`），这也是 AGENTS.md ⑳ 要求的
   「不许只跑 `bn=1`」在本包上的具体表现。
3. **静态红线（`build/v2267_soa/static_2267.py`，8 个截面）RESULT: PASS**：
   4 文件 388 772 B < 390 000（余 1 228）；逐文件 `CRLF = 0`、无 `<0x20` 控制字符；
   `workspace[0] = 0` 且 host 与底盘逐字节相同；`noinline` 5 = 底盘；
   `PRINTF`/`getenv`/`(float)(unsigned`/`ArithProgression` = 0；
   `CAST_FLOOR`/`Select(`/`Muls<int32_t>`/`Duplicate<int64_t>`/`And<uint8_t>`/`And<int32_t>`/`Or<uint16_t>`
   与底盘等量且**只出现在注释里**；`SyncAll`/`DevSyncAll` 次数与底盘一致（**零新增同步**）；
   diff 账目 +229/−1 全部可回指补丁器声明（**夹带 0**）；所有 `static_assert(... <= N)` 的 N ≤ 192 512。

## §7 预期增益 `[UNVERIFIED]`（没有 NPU，只有 CPU shim）

**口径提醒：本包只可能动 c4 一格。** 判题分数对 c4 是「每 1 % 提速 ⇒ +0.009 均分」（`AGENTS.md` §0.2 表）
⇒ 即便 c4 真降 15 %，均分也只有 **+0.13** 量级。

**两种计价读法给出方向相反的答案，必须两边都摆出来：**

* **按 lane 计价（模型 `73 + 0.036·L`）**：批体每 8 条查询 ≈ 23 300 lane（池面广播 2×2048、算术 5×2048、
  cmp+预填 2×2048、`GatherMask` 8×224、压实三连 2048+512+512）= **2 912 lane/查询**；
  旧路同口径 ≈ 1 800 lane/查询（5 条 op × 224 + cmp + `GatherMask` + 预填）⇒ **批体反而多 ≈ 35 % lane**
  （槽宽 224→256 的padding + 两次广播 `Gather`）。**按这一种读法本包是负的。**
* **按 op 数 / 串行价计价**：旧路 ≈ 9 条向量 op + **1 次 V→S** 每查询；批体 ≈ 3.5 条 op + **1 次 V→S 每 8 条**
  ⇒ 每查询省下 ≈ 5.5 条 op 的发射价与 7/8 次 V→S 停顿。`AGENTS.md` §0.1 已把「每查询一次 V→S」
  列为 µs 四格的**共同结构因**，这也是本包唯一想验证的机制。
* 额外固定价：每候选格 2 次 `Gather`（4096 lane ≈ 147 cycle）+ 6 次 UB 标量读 ≈ 45 cycle
  ≈ **8 cycle/查询**（c4 每格 ≈ 24 条查询）—— 这笔要被上面省下的钱盖住才为正。

**预登记（沿用 `build/v2267_soa/SPEC_2267_soa.md` §5，不事后改口）**

| c4 实测 | 判定 |
|---|---|
| ≤ 300 µs（自 415 µs 起） | 兑现，+0.25 均分，继续做 c5/c3 的 SoA 化 |
| 300–360 µs | 部分兑现，机制成立但摊销不够，转攻「每格固定价」（合并 `Gather`/省自检读） |
| > 360 µs 或**持平/变慢** | 机制证伪 ⇒ 退役本包，`V→S` 批量化这条路记为「lane 价压倒发射价」 |
| 任何 WA / RE | 立即退役（本地只有 shim，真机未验） |
| c5 `poolG ≠ 0` 或 c5 变慢 | 立即退役（编译期折死应当在 c5 零代价） |

**我的判断（`[UNVERIFIED]`）**：落 **330–395 µs** 的概率最大（按 op 数口径省 5.5 op/查询 ≈ −90 cycle，
但要多付 lane 与每格固定价）；**≤ 300 µs 大概率达不到**。之所以仍值得发一发：它是对
「`V→S` 能不能从每查询降到每批」这个**四格共因**的第一次直接实验，读数的价值大于分数。

## §8 已知风险 / 反证条件

1. **真机 32 B 写粒度**：`GatherMask` 写到 `ddI[tq*256]`（基址 1024 B 对齐）、`pcast` 压缩到 `row32`（512 B 对齐）——
   所有基址与步长都是 32 B 整数倍，但**本机 shim 查不出对齐违规**（`AGENTS.md` §7 盲点 ①）。
2. **`GatherMask` 的 `rsvdCnt` 语义**：批体只读 `nhv[tq]`（数组），不再逐查询回读；真机上 `selectCnt` 的写回
   时机依赖 `PIPE_ALL`（本包只在 8 条都发完之后放**一道** `PipeBarrier<PIPE_ALL>`）。
3. **`Gather` 的字节偏移契约**是本设计的地基：若真机上某档 `Gather` 的 `idx` 是**元素**而不是字节，
   则三张表全部差 4 倍 ⇒ 越界或错值。依据：本仓 15 处调用点（`off8[i] = 8i`、`base = 4u` 取 y 分量）
   全部一致；`pcast` 的 `×4` 与 `pramp` 的 `(j & 255) * 4` 同源。
4. **`[oPZ, oPJ)` 在 `<2,false>` 是死区**这条是"读出来的"而不是"测出来的"，所以 §4③ 的 6 次自检是兜底；
   如果哪天真机上自检大面积不过，读数会表现为「快路格数骤降 + c4 无收益」，不会崩。
5. 体积余量只有 **1 228 B**：后续任何注释/断言都要先看 `static_2267.py` 的合计行。

## §9 本机可用脚本（都在 `build/v2267_soa/`，不改冻结区）

| 脚本 | 用途 |
|---|---|
| `apply_2267.py` | 幂等补丁器（A1–A7，`--check` 只查不写）；**每次从 `v2265` 整目录重拷后再跑** |
| `brace.py` | 花括号深度追踪（底盘 0 ⇒ 本包必须 0） |
| `static_2267.py` | 8 截面静态红线（含 diff 账目/夹带检查） |
| `ab_2267.py` | 底盘 vs 本包逐字节 A/B + 快路/落回/批次插桩（`bn = 40`） |
| `locate_2267.py` | 生成的 TU 里插 `fprintf` 标记定位 AV（本包 §5 就是这么查出来的） |
| `diag_2267.py` | 单 fixture 诊断（打印全部 `parse_all` 键 + 崩溃时 dump stderr 尾巴） |
| `SPEC_2267_soa.md` / `PATCH_2267.md` | 设计/补丁原文（§1.3 的 UB 落址方案**已作废**，以 A1 为准） |
| `peek.py` | `python -B -X utf8 build/v2267_soa/peek.py PATTERN [ctx]` 定点看源码 |
