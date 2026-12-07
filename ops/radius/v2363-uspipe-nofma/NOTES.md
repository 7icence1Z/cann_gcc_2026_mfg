# v2363-uspipe-nofma —— `GatherMask` 解交错（继承 v2360）+ FMA 反演（本包唯一新增）

## 血统

- **血统包：`ops/radius/v2360-uspipe`**（血统 = `v2335-us4-fma`）⇒ 本包 = **`v2360` 整目录复制**，只反演 FMA 一个 hunk。
- 父包 `op_kernel/radius.cpp`：**342 922 B**，md5 **`d836862099e3d3944bf48ef1c1c81e00`**，6 140 行（已核）。
- 本包 `op_kernel/radius.cpp`：**341 860 B**，md5 **`81c342f362429886d7560a6c4cf0f695`**，**6 135 行**（净 −5 行）。
- 三个伴生文件与 `v2360` **逐字节相同**（见 §伴生文件）。
- 4 文件合计 **369 653 B** < 390 000。
- **sid: 未发**

## 唯一变量 —— 两个 hunk，互不重叠

本包的最终形态相对 `v2335-us4-fma` 有两处改动，但**本包自己新增的只有 H2**；H1 是整目录继承来的：

| hunk | 内容 | v2335 行 | v2363 行 | 来源 |
|---|---|---|---|---|
| **H1** | D=3 解交错 `Gather`×3 → `GatherMask`×3（周期 3 掩码，死区 `oIXF` 平面） | L2392–2556（8 处站点） | L2393–2595 | **继承 `v2360`**，本包未动 |
| **H2** | 平方距离链 `MulAddDst`（单次舍入）→ `Mul`+`PipeBarrier`+`Add`（两次舍入） | L2625–2645 | L2664–2679 | **本包反演** |

**不重叠证明（实测行号，不是估计）**：
`H1` 的核心站点 = **v2363 L2582–2595**（`nd3` 块）；`H2` = **v2363 L2664–2684**（改前）/ L2664–2679（改后）
⇒ **H2 起点在 H1 终点之后 70 行**，两 hunk 无一行相交（`build/nofma_verify2363.py` 的 `ASSERT-5`）。
`H1` 的其余 7 个站点最近的一个结束于 L2535，距 H2 起点 129 行。

---

## H1（继承）逐字：`Gather`×3 → `GatherMask`×3

**改前**（`v2335` L2554–2556）：

```cpp
        Gather(c0, raw, ix, 0u, nvu);
        Gather(c1, raw, ix, 4u, nvu);
        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
```

**改后**（`v2363` L2582–2595，与 `v2360` 逐行相同）：

```cpp
        //   [v2360] D=3 解交错换成 3 遍 GatherMask：掩码位流即「位置 === p (mod 3)」，
        //   源 lane 数 3*nvu，压缩后正好 nvu 个 = 该平面。Gather 1.19 cycle/lane
        //   (FACTS 49.1) vs GatherMask 32 element/cycle (FACTS 39)。
        const uint32_t nd3 = nvu * (uint32_t)DD;
        LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();
        uint64_t sv3 = 0;
        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI,
                   m3.template ReinterpretCast<uint32_t>(), true, nd3, {1, 1, 0, 0}, sv3);
        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,
                   m3[192].template ReinterpretCast<uint32_t>(), true, nd3, {1, 1, 0, 0}, sv3);
        if (DD == 3) {
            GatherMask(c2.template ReinterpretCast<int32_t>(), rawI,
                       m3[384].template ReinterpretCast<uint32_t>(), true, nd3, {1, 1, 0, 0}, sv3);
        }
```

配套站点（同属 `v2360` 的机制，全部原样继承，本包未动）：`oM3 = oIXF + 384u` + 2 道 `static_assert`（v2363 L2393–2398）、`m3` 张量（L2422–2423）、`ixs` 死亡（L2486/L2488/L2521）、周期 3 掩码种子 3×24 字（L2489–2498）、掩码倍长 24→48→96→192（L2525–2535）。完整论证见 `ops/radius/v2360-uspipe/NOTES.md`。

**预登记（`v2360` 原文口径）**：c1 7.170 → ≈6.51、c7 7.177 → ≈6.52 ⇒ **+2.09 均分**（可信下限 +1.61）。

---

## H2（本包反演）逐字：`MulAddDst` → `Mul` + `Add`

**改前**（`v2360` 原文 L2664–2684，逐字 = `v2335` L2625–2645；FMA 形态）：

```cpp
        //   ===== [v2335-us4-fma · 唯一变量] 平方距离链：`Mul + Add`（两次舍入）→ `MulAddDst`（单次舍入）=====
        //   改前：D=3 = `3 Adds(Sub) + 3 Mul + 2 Add` = 8 条向量 op；D=2 = `2 Adds + 2 Mul + 1 Add` = 5 条。
        //   改后：D=3 = `3 Adds + 1 Mul + 2 MulAddDst` = 6 条（−25%）；D=2 = `2 Adds + 1 Mul + 1 MulAddDst` = 4 条。
        //   语义：`MulAddDst(dst, s0, s1, n)` 逐字同 `dst = dst + s0*s1`（真机先例
        //   `refs/others/code/op_kernel/pinv_stable.h` L409 的 count 重载）。
        //   ⚠️ 唯一代价：末位舍入由"先乘（舍）再加（舍）"变成"乘加单次舍入" ⇒ 只可能通过边界翻转改结果，
        //      判据见本包 NOTES.md §5（预登记：`precision_ratio` 任一格 < 1 即判死）。
        //   两条 `Adds` 先一起发（分别写 `d2`/`tt`，互不依赖），原先是"`Adds(d2)` → 屏障 → `Mul(d2)` →
        //   `Adds(tt)` → 屏障"，现在合并成一段 ⇒ 顺带省掉 1 道 `PipeBarrier<PIPE_V>`（屏障数 6→4 / 3→2）。
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        MulAddDst(d2, tt, tt, (uint32_t)tl);          // d2 = dx*dx + dy*dy（融合，单次舍入）
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            MulAddDst(d2, tt, tt, (uint32_t)tl);      // d2 += dz*dz（融合，单次舍入）
        }
```

**改后**（`v2363` L2664–2679，**逐字 = `v2323-v2202-best` L2612–2627，未手写一个字**）：

```cpp
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            Mul(tt, tt, tt, (uint32_t)tl);
            PipeBarrier<PIPE_V>();
            Add(d2, d2, tt, (uint32_t)tl);
        }
```

即 D=2 一条 `Mul`+`Add`、D=3 两条，各带自己的 `PipeBarrier<PIPE_V>()`（两次舍入形态）。

**门禁 shim 保留**：`v2335` 的 `#if defined(FPGATE_LAND)` `MulAddDst` count 重载（v2363 **L1247–1258**）原样留在包里；真机不定义该宏 ⇒ 不参与编译。全文件 `MulAddDst` 只剩这两行（L1247 注释 / L1252 声明），hunk 内 0 处（`ASSERT-4b/6`）。

**逐格依据（八格 A/B，实测，不是模型账）**：

| 格 | `v2202`（无 FMA） | `v2335`（有 FMA） | Δ |
|---|---|---|---|
| c1 `D=3 ∧ !fp16` | **6.890** | 7.170 | **+0.280（FMA 更慢）** |
| c7 `D=3 ∧ fp16` | **7.057** | 7.177 | **+0.120** |
| c8 `D=2 ∧ fp16` | **6.817** | 6.917 | **+0.100** |
| c2 `D=2 ∧ !fp16`（`v2335` L2330 就被拒，**走不到 FMA**） | 7.097 | 6.683 | −0.414（**与 FMA 无关**，纯窗口/其它差异） |

⇒ **FMA 生效的三格全部变慢**，唯一不生效的 µs 格反而"快"了 0.414 ⇒ FMA 是负资产。反演回 `v2202` 水位单独值
**+0.59 均分**（c1/c7/c8 三格回水位，其余不动）。
⚠️ 纪律提醒：**c2 的 −0.414 不许记成 FMA 的收益**（它压根没执行 FMA）——它只是"窗口计"的读数（AGENTS §0.6 第 6 条），本包对它**零预期**。

---

## 为什么不能拆成两发

1. **两半的作用格完全重叠**（c1/c7 都是 `RadiusSmallDirect<D=3>` 的 µs 薄路径）。拆开发，第二发必须在第一发的窗口里读，而**窗口漂移的量级（c2 单格可漂 ±0.4 µs / 18%）恰好大于 FMA 反演的预期（0.12–0.28 µs）** ⇒ 拆开就再也分不开"哪 0.28 是 FMA、哪部分是窗口"。
2. **合并后有一发干净的 A/B**：对 `v2335` 读，Δ 就是两半之和；A 档兑现 ⇒ 两半同向确认；不兑现 ⇒ 拆（见 B/C 档）。
3. 反演这半是**清理负资产**（把已知变慢的形态换回历史最高分包 `v2202` 的形态），不是新机制 ⇒ 它不会让门禁变红，也不会掩盖 H1 的效果。
4. 代价（写清楚）：**若落在 B/C 档，就无法用这一发归因到 H1 还是 H2** ⇒ 下一发必须拆开重发 H1-only（`v2360` 已在库里，可直接对照）。

## 合并预期

| 半 | Δ均分 | 置信度 | 依据 |
|---|---|---|---|
| H1 `GatherMask` | **+2.09**（下限 +1.61） | **中** —— 模型账（`Gather` 1.19 cy/lane、`GatherMask` 32 el/cy、1800 cy/µs），本地无性能仪器 | `v2360` NOTES 的账 |
| H2 FMA 反演 | **+0.59** | **高** —— 八格判题 A/B 直接读数（`v2202` vs `v2335`） | 上表 |

⇒ **预期合计 ≈ +2.7 均分**（两端各算一遍分再相减口径；不是把 +2.09 与 +0.59 硬加，二者作用在同样三格上、
但一个是"省 prep 时间"、一个是"省距离链操作"，方向独立，故可加）。

## 预登记判据（**必须先写死，发炮前不得改**）

| 档 | 判题机 `c1` | 结论 |
|---|---|---|
| **A 档（兑现）** | **c1 ≤ 6.60 µs** | `GatherMask` 换原语成功；连 H2 一起收，两者同向确认 |
| **B 档（部分）** | **c1 ∈ (6.60, 7.00]** | 只兑现一部分 ⇒ **必须拆开归因**：重发 `v2360`（H1-only）对 `v2335` 读 c1 —— 若 `v2360` 也 ≈7.0 则 H2 的 +0.59 丢了（FMA 其实无罪）；若 `v2360` ≤6.6 则 H1 兑现、是 H2 反演在**别处**付了钱（查 `PipeBarrier` 数、查 c4 是否被税） |
| **C 档（反证）** | **c1 > 7.00 µs** | `Gather` 的 1.19 cycle/lane 定价作废 ⇒ `prep` 主项改判为**同地址 DMA 串行**（20 核读同一份 `x`，官方「同地址访问冲突」）；解交错族关闭，`v2360` 一并回滚 |

同时登记：

- **c7 同向**：目标 **≤ 6.62 µs**（7.177 → 6.52 的 60% 水位）。c7 与 c1 同 shape 只差 dtype ⇒ 两者必须同向同量；只有一个动 ⇒ 先查 `FP16` 的 `Cast`。
- **c2 不应变化**：**6.683 µs，±0.4 噪声内**。c2 = `D=2 ∧ !fp16`，H1 只动 `DD == 3` 分支（L2548 的 `DD == 2` 分支走自己的 `pmsk` 路径），H2 走的 FMA 在 `v2335` 里对它就没生效 ⇒ **本包对 c2 零机制**。**c2 若明显动，按窗口处理**，不许当收益。
- **ms 四格应逐位不动**：c3/c4/c5/c6 是 `SMALL_US = 0` 模板，不进 `RadiusSmallDirect` ⇒ 本包对它们**逐字节等价**。

## 伴生文件 md5（与 `v2360` 逐字节相同，已核）

```
op_host/radius.cpp              3a9117f4cbec71b55c9dc38203abcd38
op_kernel/radius_tiling.h       1036a15004028cf2b3069319c56a7618
op_kernel/tiling_key_radius.h   afada4ae46bf3485043760dd0bd40bde
```

（同时与 `v2323` / `v2335` 三包相同 ⇒ 唯一差异只在 kernel。）

## 自检（`build/nofma_verify2363.py`，本机 2026-12-04）

```
v2360 父包: 6141 lines / 342922 B / md5 d836862099e3d3944bf48ef1c1c81e00
v2363 本包: 6136 lines / 341860 B / md5 81c342f362429886d7560a6c4cf0f695
[PASS] ASSERT-1  hunk 内 == v2323（逐行，16 行）  v2363 L2664-2679 vs v2323 L2612-2627
[PASS] ASSERT-2a hunk 外（头）== v2360（逐行）  L1-2663
[PASS] ASSERT-2b hunk 外（尾）== v2360（逐行）  v2363 L2680- vs v2360 L2685-
[PASS] ASSERT-2c 净删 -5 行（6141 -> 6136）
[PASS] ASSERT-3  v2360 只替换该 hunk 即得 v2363（整文件逐行）
[PASS] ASSERT-4  GatherMask hunk（L2585-2594）逐行未动
[PASS] ASSERT-4b GatherMask hunk 内 3 处周期 3 调用（c0/c1/c2）  3 处
[PASS] ASSERT-4c GatherMask hunk 用 nd3 + m3 三平面（D=3 解交错已换成 GatherMask）
[PASS] ASSERT-5  两 hunk 不重叠（GatherMask L2585-2594 / FMA L2664-2684）  相距 70 行
[PASS] ASSERT-6  MulAddDst 仅剩门禁 shim（L1247-1258）  行号 [1247, 1252]
[PASS] ASSERT-7  门禁 shim 保留（FPGATE_LAND 出现 >= 2 处）  3 处
[PASS] CRLF == 0 / BOM 无 / U+FFFD == 0 / 控制字符 == 0
[PASS] 三个伴生文件 md5 == 期望值（且与 v2360 逐字节相同）
4 文件总字节 = 369653  (限 390000)
RESULT: ALL PASS
```

## 四道门禁（本机，2026-12-04）—— 真实输出末行，逐字

**① `python -X utf8 -B build/v2202_suite/run_suite.py v2363-uspipe-nofma`（ms key）**

```
用例 34/34 PASS
总编译 9.24 s + 总运行 2.27 s
RESULT: PASS
```

**② `python -X utf8 -B build/v2325_us_tu.py v2363-uspipe-nofma`（µs key，`SMALL_US=1`）**

```
用例 34/34 PASS
总编译 4.45 s + 总运行 2.58 s
RESULT: FAIL（一次 Sort32 都没跑 ⇒ 排序语义零证据）

[v2325_us_tu] rs.main 返回 1（末行若为「一次 Sort32 都没跑」属预期：排序链不在 µs key 里）
```

⚠️ **`RESULT: FAIL` 是这道门的预期返回值，不是本包的问题**：µs key 下排序链一次不跑 ⇒ 该脚本 `return 1`。
**同一条命令在父包 `v2360-uspipe` 上逐字打印同一行**（已实测对照）：

```
RESULT: FAIL（一次 Sort32 都没跑 ⇒ 排序语义零证据）

[v2325_us_tu] rs.main 返回 1（末行若为「一次 Sort32 都没跑」属预期：排序链不在 µs key 里）
```

⇒ 判据按**用例数 34/34** 读，本包 34/34 PASS。

**③ `python -X utf8 -B build/gate_kentry.py v2363-uspipe-nofma --base v2335-us4-fma`（三 outsum 逐位）**

```
   us.outsum    56dbc1f029be4383  vs 血统 56dbc1f029be4383   逐位相同
   ms.outsum    56dbc1f029be4383  vs 血统 56dbc1f029be4383   逐位相同
   bn20.outsum  f8fdad0dfede4383  vs 血统 f8fdad0dfede4383   逐位相同
RESULT: PASS
```

**④ `python -X utf8 -B build/nqbug_probe.py v2363-uspipe-nofma --full`（10 用例 × 8 bn 全 PASS）**

```
RESULT: 全绿 ⇒ 本地复现不出（这张表对该 bug 零覆盖）
```

（退出码 `1` 是该脚本「零不符 ⇒ 全绿」的设计返回值：`build/nqbug_probe.py` L154–158 `if bad_any: return 0`，
全绿才 `return 1`。**不是失败**。）

---

## § 盲点

1. **改 `RadiusSmallDirect` 内部的包，本地只有 `bn20` 那一行是有效证据。** `v2360` 的「补记 A」实测：故意把掩码 x/z 平面互换后，`run_suite` **34/34 照旧全绿**、`gate_kentry` 的 `us`/`ms` 两个 outsum **照旧逐位相同**，**只有 `bn20.outsum` 变**（`21db2d19144d801f` ≠ `f8fdad0dfede4383`）。
   ⇒ 本包 H1 同理：**① 的 34/34 与 ③ 的前两行对本改变等于零覆盖**；③ 的第三行（`bn20`，判题拓扑 `bn=20`）是唯一有效证据。本包该行与 `v2335` **逐位相同**。
   ⇒ H2（FMA 反演）改的是 `D=3` 距离链，也在同一段里 ⇒ 同样以 `bn20` 为有效证据。
2. **本包不解决 ms 四格。** c3/c4/c5/c6 是 `SMALL_US = 0`，`RadiusSmallDirect` 不被实例化 ⇒ **本包对它们逐字节等价、应当逐位不变**。若判题机显示这四格动了 ⇒ **是窗口，不是机制**（尤其 c3 只有 64 µs 级、c4 422 µs，±1% 就够触发误判）。
3. **本地没有性能仪器。** +2.09（H1）是模型账，+0.59（H2）是历史判题 A/B，**两者都不是本机实测**；本机 `run_suite` 的 ms 列（耗时）**不许当性能证据**。
4. **32 B 写粒度对齐本地不建模**（hostsim 没有对齐规则，AGENTS §4 第 1 条）：H1 的掩码倍长按 8 字（32 B）整数倍设计、三平面基址 32 B 对齐，但真机才验。
5. **`GatherMask` 用户自定义掩码在 `nd3 > 4096` 的行为**本地只覆盖到 `nd3 = 6144`（`bn20` 夹具 `n=2048, D=3`），更大 `n` 未验；「补记 B」已证明 `nd3 = 6144` 逐位相同 ⇒ 元素数是"处理多少"不是容量上限。
6. **`tiling_key_*.h` 本地零校验**（变参宏吞掉一切，AGENTS §4(d)）：本包没动它，风险继承自血统。
7. **H2 的舍入语义**：反演回"先乘（舍）再加（舍）"两次舍入，与 `v2202`/`v2323` 完全一致 ⇒ 理论上比 FMA 更不可能出精度问题；但**判题机 `precision_ratio` 仍是唯一裁决**。
