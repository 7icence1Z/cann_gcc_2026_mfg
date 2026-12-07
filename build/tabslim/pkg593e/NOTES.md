# v593-tabvec —— 「造表」换成两条向量指令（吸收 `v572-scratch-floor` 的「不造表」思想）

**sid：未发**（本包一次 `cannjudge.py` 都没调；本文件只写自己这一炮的 sid）

---

## §0 一句话

血统包 `ops/radius/v574-reblood536`（kernel md5 `578A5F72D1078AB46483E2DB7076E1DA`，140 591 B，
真机 8/8 Pass，判题 c1 `19.687` / c2 `16.873`）的**唯一变量**：把 `RadiusGridScan` 里每核必执行的那趟
**标量造表**（`ceil(ntab/2)` 次 64 位 `SetValue`，n=1025 → 513 次，n≥2048 → 1024 次）换成
**两条向量指令**（`CreateVecIndex` + int32 `Muls`，逐字抄真机跑过的 `v326-vecgate`），
造出来的表**逐位相同**，UB 槽位/容量/对齐**一个字节没动**。

## §1 唯一变量（具体到文件与行）

文件：`op_kernel/radius.cpp`（本包唯一被改的源码文件，其它 7 个文件与 `v574-reblood536` 逐字节相同）。

### 1.1 被替换的（基线 `v574-reblood536` L1119-1128，在 `RadiusGridScan` 里）

```cpp
{
    const uint32_t st = (uint32_t)(DD * 4);
    uint32_t e = 0;
    for (; e + 1u < ntab; e += 2u) {
        const uint64_t lo = (uint64_t)(e * st);
        const uint64_t hi = (uint64_t)((e + 1u) * st);
        ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
    }
    if (e < ntab) { ix.SetValue(e, e * st); }
}
```

（外加随之不再需要的同址 64 位视图 `LocalTensor<int64_t> ix64(...)` 一行 —— `LocalTensor` 只是视图、
不占 UB，删它**不改变任何槽地址**。）

### 1.2 换成的（本包；逐字抄自 `ops/radius/v326-vecgate/op_kernel/radius.cpp:562-568`）

```cpp
{
    const uint32_t nv = (uint32_t)(((ntab + 63u) / 64u) * 64u);
    LocalTensor<int32_t> off32 = ix.ReinterpretCast<int32_t>();
    CreateVecIndex(off32, int32_t(0), (int32_t)nv);
    PipeBarrier<PIPE_V>();
    Muls(off32, off32, (int32_t)(DD * 4), (int32_t)nv);
    PipeBarrier<PIPE_V>();
}
```

`v326-vecgate` 是第 132 炮、真机 8/8 Pass；它那段是**本仓唯一一处"向量造 Gather 字节偏移表"的活代码**，
同一个语义（`ix[e] = e*ped*4`）、同一个 `DD*4`、同一种表（`LocalTensor<uint32_t>` → 视角转 int32）。
`ix.ReinterpretCast<int32_t>()` 在本包基线里就已被读侧用着（L1269 `GatherMask(sel, ix.ReinterpretCast<int32_t>(), ...)`），
不是新 API。

## §2 为什么这不是已封的那几条方向

| 已封方向 | 封它的事实 | 本包为何不同 |
|---|---|---|
| **A 路 plane DMA（真"不造表"，`v380-notab`）** | 真机测得 2~3× 慢：D=3 n=1024 30.36→**105.94** µs、D=3 n=16385 39.9→97.3、D=2 n=16385 39.7→49.3（`build/devlab/notes/TABLE_CLOSED.md` §1 永久关闭） | 本包**没动搬运**：还是"一次 `DataCopy` 进 `raw` + `Gather` 按表取"，只把**造表那趟标量活**换成向量 |
| **B 路向量造表（5 发 0 胜、4 发 RE）** | 157 `Muls(int32)` / 159 `Cast` / 160 `ArithProgression` / 163 `CreateVecIndex`——**四次全崩在 `oIX` 槽位** | 那四发的**位置**是 `oIX`（v355 摘掉 `ixs` 后留下的**空槽**，只按 64 B 对齐、当包末尾的仓底）；本包落在 **`oIXB`**——基线里**一直承载这张表的正式槽**（`NB*4` = 8 192 B，恒 64 B 对齐），历史上只被标量写过 ⇒ 位置风险与那四发**不是同一个** |
| **int32 `Muls` 造偏移表 = RE** | 第 157 炮 c1 首格崩 | 同上：那发的崩点是位置。且 `build/devlab/notes/RE_TABLE_PROLOGUE.md` 用 910B3 / CANN 9.2.1 **最小内核**证过：`CreateVecIndex`/`ArithProgression`/`Duplicate` **和**标量写 int32 表，在 64 B 对齐的 ≤2048 项槽位上（UB 160 KB、ntab 8–2048、offset 0–17344）**全部 rc=0 且逐元素 PASS** ⇒ "原语有毒"不成立，只剩"位置有毒" |
| **`ix`/`ixs` 合表** | 两表语义不同（一张字节偏移、一张恒等），`GatherMask` 改吃字节表后 `ixs` 已无消费者（`v355`） | 本包不碰表的张数 |

### 2.1 指令里的 A/B/C 三个候选为什么**做不出来**（不是嫌麻烦，是消费者不允许）

指令给的三个候选是：**A** 只造 64 项、其余用 `base + 64·k` 算；**B** 不造表、消费者现算；**C** 只在 `n > 阈值` 时造表。
它们都要求「表的项可以**按需现算**」。但表的两个消费者都是**向量原语**，它们吃的是**物化好的 `LocalTensor`**：

```cpp
// v574 L1221-1223（= 本包 L1228-1230，行号因注释变化略移）
Gather(c0, raw, ix, 0u, nvu);   Gather(c1, raw, ix, 4u, nvu);   if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
// v574 L1269-1270
GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
```

- `Gather(dst, src, idx, srcBaseOffset, count)` 的 `idx` 是**一个** `LocalTensor`，硬件对其中每项做
  `ShiftRights(idxReg, 2, ...)` 取元素号 ⇒ **`nvu` 个字节偏移必须在 UB 里连续物化**，函数签名里没有
  「基址 + 步长」这种参数，也**没有**任何"向量按 i 生成偏移"的原语能替代这张表（除 `CreateVecIndex` 本身）；
- `GatherMask` 那一处更硬：表既当索引又当**输出落点**，`sel.GetValue(r) / (DD*4)` 直接反解命中位置
  （`v574` L1277）⇒ 它的项必须**就是** `t*(DD*4)`；
- 唯一能"不物化"的写法是把 `Gather` 拆成 32 项一组的循环现算，那会**保持同样的 lane 数**却多出
  `nvu/32` 次标量循环控制 ⇒ 净收益 ≤ 0，且这是**改臂结构**，不是"换一种等价造法"。

⇒ **A / B / C 在"消费者必须持有一张物化表"这条硬约束下不成立**；**能省的只有"怎么把这张表填进去"**，
这就是本包做的事。同理，B（彻底不造表）的唯一合法形态就是 plane DMA，而它已被真机测成 2~3× 慢。

## §3 语义等价（逐条可验）

1. **表内容**：标量版与向量版都产出 `ix[e] = e*(DD*4)`（`e ∈ [0, ntab)`；向量版多造 `[ntab, nv)`）。
   `nv = ceil(ntab/64)*64` 是 64 的倍数（本臂向量长度的既定粒度，同 `al = ((valid+63)/64)*64`，L1219）且 `nv ≥ ntab`。
2. **读点界**：只读 `[0, nvu)`，而 `nvu = valid = min(n - nbase, NB) ≤ min(n, NB) = ntab`（`v373` 的界证明）
   ⇒ 被读到的**每一项**与标量版逐位相同；`[ntab, nv)` 的项多写但永不读。
3. **槽位不变**：仍是 `oIXB`、仍 `NB` 项、仍 64 B 对齐 ⇒ `ubEnd`（L1030 闸）与 `wEnd`（L1032 闸）读数不变，
   UB 布局与本包基线**逐字节相同**（`ix64` 只是视图，删它不动布局）。
4. **屏障**：向量写后仍是基线那句 `PipeBarrier<PIPE_ALL>()`（表后第一句消费者之前），未改。
5. **路由 / 向量臂 / 写端 / tiling 一律未动**（本包与基线的 diff 只有 §1 那两处）。

## §4 预期增益与判据（[UNVERIFIED] —— 真机读数回填在 §5）

- **算术**：每核省 `ceil(ntab/2)` 次标量 `SetValue`。按 `ENTRY_DECOMP §2` 的 4.9 ns/次 ⇒
  n=1025（513 次）≈ **2.5 µs/核**、n≥2048（1024 次）≈ **5.0 µs/核**；换成 2 条向量指令（nv/64 = 17 / 32 repeat）。
  **这一条是 [UNVERIFIED]：64 位 `SetValue` 与 32 位 `SetValue` 的单价从未分离测过**，2.5~5.0 µs 是按 4.9 ns/次
  的上界估计，下界可能是它的 1/2（`v427/v429` 的 64 位写可能本来就便宜）。
- **目标格**：`RadiusGridScan` 是 fp32 单批（c1/c7 的 fp32 侧）与 fp16（c7/c8）的活路径（`build/tabhoist/FINDING.md`
  用插桩表证明：8 格上 `RadiusVecGateScan*` 一次都没进 ⇒ `GridScan` 全跑完）；c3/c4/c5/c6 是 ms 级格，固定开销摊薄。
- **判据（上台线）**：真机 A/B（同锁背靠背、交替顺序、≥20 reps、3 轮取 min）在 **c1 形状（J1）上 ≤ −2 µs**，
  且 OUTBIN 逐字节不变、零 RE。达不到 ⇒ 不上台，本包转为"造表这趟活到底值几 µs"的标定证据。
- **反证条件**：只要出现以下任一，本方向即判死，不许再往"造表向量化"投币：
  ① 真机首格 RE（= 位置有毒的第四/五份证据，与 `oIX` 等价）；
  ② OUTBIN 与基线不逐字节相同（= 语义漂移，界证明有洞）；
  ③ A/B 时间差 < 1 µs（= 这趟标量活根本不值钱，`c5-research` 的 +10.3/+16.7 µs 归因要重做）。

## §5 门禁与真机读数

### 5.1 本机常设门禁 `python -B build/_suite_vec.py v593-tabvec` ⇒ **PASS 29/29**

`A 列`（不定义 `RADIUS_HAVE_VEC`，逐查询标量链）与 `B 列`（定义，向量臂 + 本次造表改动）**29 个用例逐字节相同**。

**负控（证明这个绿不是瞎的）**：把 `Muls` 的步长改 `DD*4 → DD*4+4`（表整体错 4 B），同一套件
⇒ **FAIL 20/29**（首个差异 offset 16 / 1429）。恢复后本包 kernel md5 回到 `994F218D4E71AA18BDD9F49D7AEFB917`。
（`_suite_vec` 只能证语义，**证不了 API 名**——`v383/v384` 就是双门全绿后台上 WA 的，所以本包的真机 OUTBIN 对拍是硬门。）

### 5.2 真机（devlab，910B3 / CANN 9.2.1，判题同款 `bisheng`）

（本节读数由 `build/tabslim/stage.py` 采集，回填见文末附表）

## §6 与在飞包的关系

- **`ops/radius/v549-ubdeep`（未发）用的是同一台机器**：把表从 `oIXB` 搬到 `oIX` **并**换成
  `CreateVecIndex`+`Muls`（`v545` 血统）。它与本包**只有一处差别**：槽位（`oIX` vs `oIXB`）。
  ⇒ **两个只该发一个**。理由：`oIX` 是空槽（`v355` 起就没内容，且是第 157/159/160/163 炮四连 RE 的落点），
  `oIXB` 是这张表的正式槽（历史全是标量写）⇒ 若造表向量化这条路要试，**先在 `oIXB` 上试**，
  代价是"UB 布局零位移"、归因干净；`v549` 那个槽位搬家天然多一个变量。
- **`ops/radius/v546-segvec-idx`（排队）打的是另一处**：`RadiusScanQuery` 的 per-query `SEGV_OIX` 表
  （`v574` L386 `vix` + L397-408 的 `vix64.SetValue`，命中 **c2**）。与本包不冲突（不同函数、不同表）。
