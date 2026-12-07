# -*- coding: utf-8 -*-
"""v818-nobar —— cells 臂每行精确复核：逐维串行（每 op 一道屏障）→ 三维分相位（每组一道屏障）。

唯一变量：`RadiusCellExact<DD>` 里那 8 行 `for (int d...)` 循环（血统包 L2038-2045）。
算子集合、操作数、左结合次序**逐字不变**，只改「中间结果落在哪个 16 KiB 缓冲」与「屏障插在哪」：

    血统：d=0: Adds→PB→Mul→PB ; d=1: Adds→PB→Mul→PB→Add→PB ; d=2: 同 d=1
          ⇒ PIPE_V 数 DD=2 **5** / DD=3 **8**（不含 CompareScalar 之后那道）
    本包：相位 I（三维减法，互不依赖）→PB→ 相位 II（三维平方，互不依赖）→PB→
          相位 III（左结合合并）→PB→ CompareScalar
          ⇒ PIPE_V 数 DD=2 **3** / DD=3 **4**（−40% / −50%，等于算术 DAG 的最少边数）

为什么这是「减依赖边」而不是「删点位」：血统包每个 d 都复用 `term`/`dist` 两个缓冲，
于是 `Mul(d-1) → Adds(d)` 之间有一条 **WAR**（写 `term` 覆写还没被下游用完的旧值），
那条 WAR 又反过来把「本来就互不依赖」的各维绑成串行。给每一维一个自己的缓冲后 WAR 消失，
剩下的每条边都是真 RAW；RAW 边一共 3 条（DD=2）/ 4 条（DD=3），屏障数就等于边数。

用法：
    python -X utf8 -B build/cloud24_mk818.py              # 正常生成 ops/radius/v818-nobar/
    python -X utf8 -B build/cloud24_mk818.py --sabotage    # 破坏性对照（把 d1 的源改成 p0），
                                                           # 用来证明 build/_suite_cells.py 真的
                                                           # 执行到了被改的那段；生成完要重新正常生成一次
"""
import hashlib
import math
import pathlib
import shutil
import sys

BASE = "v735-qcells-ncby-n"
NEW = "v818-nobar"
BASE_MD5 = "DEDA94B5A45279914314F687E144A922"
BASE_BYTES = 160736

# ---- 血统包 L2038-2045 逐字（锚点，必须 count==1）----
OLD = (
    "        for (int d=0; d<DD; ++d) {\n"
    "            auto v = d ? u.term : u.dist;\n"
    "            Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);\n"
    "            PipeBarrier<PIPE_V>();\n"
    "            Mul(v,v,v,al);\n"
    "            PipeBarrier<PIPE_V>();\n"
    "            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }\n"
    "        }\n"
)

NEW_BLOCK = (
    "        // ===== [v818 · 本包唯一变量] 逐维串行复用 2 个缓冲 → 三维分相位并行 =====\n"
    "        //   算术逐位不变：同一个 Adds/Mul/Add 集合、同一操作数、同一左结合次序\n"
    "        //   dist = ((p0-y0)^2 + (p1-y1)^2) + (p2-y2)^2；变的是中间结果落在哪个 16 KiB 缓冲。\n"
    "        //   相位 I：各维减法。三发 op 的源 packed(0..2) 互不重叠、目的 dist/term/work 互不重叠\n"
    "        //   ⇒ 组内没有任何 RAW/WAR，**不需要**屏障（同形先例：本文件 RadiusCellGroup\n"
    "        //   L2090-2091 的两发独立 Adds、RadiusCellRows L2002-2003 的两发 CompareScalar）。\n"
    "        Adds(u.dist, u.packed(0), -u.ys.GetValue(0*512+q), al);\n"
    "        Adds(u.term, u.packed(1), -u.ys.GetValue(1*512+q), al);\n"
    "        if (DD > 2) { Adds(u.work, u.packed(2), -u.ys.GetValue(2*512+q), al); }\n"
    "        //   I→II 唯一的 RAW 边：Mul 读本维的减法结果。\n"
    "        PipeBarrier<PIPE_V>();\n"
    "        //   相位 II：各维原地平方，各读各写自己的缓冲 ⇒ 组内互相独立。\n"
    "        Mul(u.dist,u.dist,u.dist,al);\n"
    "        Mul(u.term,u.term,u.term,al);\n"
    "        if (DD > 2) { Mul(u.work,u.work,u.work,al); }\n"
    "        //   II→III 的 RAW 边（Add 读平方结果）。\n"
    "        PipeBarrier<PIPE_V>();\n"
    "        //   相位 III：按血统包次序左结合合并（先 d0+d1，再 +d2）—— 次序一字未改。\n"
    "        Add(u.dist,u.dist,u.term,al);\n"
    "        if (DD > 2) { PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,u.work,al); }\n"
    "        //   最后一个 Add → CompareScalar 的 RAW 边（CompareScalar 是 PIPE_V）。\n"
    "        PipeBarrier<PIPE_V>();\n"
)

# 破坏性对照：把 d1 的减法源从 packed(1) 换成 packed(0)（只用于证明门禁覆盖，绝不留仓）
SAB_OLD = "        Adds(u.term, u.packed(1), -u.ys.GetValue(1*512+q), al);\n"
SAB_NEW = ("        // [SABOTAGE] 故意读错维：门的覆盖性对照\n"
           "        Adds(u.term, u.packed(0), -u.ys.GetValue(1*512+q), al);\n")

TBEST = {"c4": 94.263, "c5": 67.681}
TBASE = {"c4": 757.915, "c5": 367.914}   # v735 官方那一发（AGENTS §0.0 登记的读数）


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


def ceiling_lines():
    """把「本包值多少均分」算成表（含绝对上界），供报告与 NOTES 引用，避免手算。"""
    out = []
    for key in ("c4", "c5"):
        t0, tb = TBASE[key], TBEST[key]
        s0 = score(t0, tb)
        row = [f"| {key} | {t0:.3f} | {s0:.3f} |"]
        for frac, tag in ((0.09, "−9%（=18% × 4/8，绝对上界）"),
                          (0.05, "−5%"),
                          (0.02, "−2%（现实预期）")):
            s1 = score(t0 * (1.0 - frac), tb)
            row.append(f" {t0 * (1.0 - frac):.3f} | +{s1 - s0:.3f} |")
        out.append(("".join(row), tag))
    s_c4 = score(TBASE["c4"] * 0.91, TBEST["c4"]) - score(TBASE["c4"], TBEST["c4"])
    s_c5 = score(TBASE["c5"] * 0.91, TBEST["c5"]) - score(TBASE["c5"], TBEST["c5"])
    abs_max = (s_c4 + s_c5) / 8.0
    s4_2 = score(TBASE["c4"] * 0.98, TBEST["c4"]) - score(TBASE["c4"], TBEST["c4"])
    s5_2 = score(TBASE["c5"] * 0.98, TBEST["c5"]) - score(TBASE["c5"], TBEST["c5"])
    real = (s4_2 + s5_2) / 8.0
    return out, abs_max, real


NOTES_TAIL = """
## 7. 未发炮

**本包未发炮。** 包内不含任何 sid（没借别人的），没有跑过 `tools\\cannjudge.py submit`，
没有对 `ops/radius/` 里任何已存在的包、`tools/`、`docs/`、`refs/`、`data/`、`AGENTS.md`、
`FACTS.md`、`build/` 里既有脚本做过任何写操作。所有"判题机读数"均为引用的历史登记值，
本包自己**没有产生任何真机读数**。
"""


def notes_md(md5, nbytes, delta, abs_max, real, rows):
    head = f"""# v818-nobar —— cells 臂每行精确复核：逐维串行 → 三维分相位（只重排，不删算子）

## 0. 血统与指纹

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/{BASE}`（**只读**，一个字节都没改） |
| 血统内核 md5 / 字节 | `{BASE_MD5}` / {BASE_BYTES} B |
| 本包内核 md5 / 字节 | `{md5}` / {nbytes} B（**{delta:+d} B**） |
| 生成器 | `build/cloud24_mk818.py`（`write_bytes`，生成后断言 `b"\\r\\n" not in out`） |
| 判题 sid | **未发炮** |

## 1. 唯一变量（具体到行）

`op_kernel/radius.cpp` 的 `RadiusCellExact<DD>`：血统包 **L2038-2045**（8 行 `for (int d...)` 循环）
整段被替换成分相位版本（本包 L2038 起，16 行有效代码 + 注释）。

**唯一 diff hunk 就是这一处。** 一个字节都没动的：`CompareScalar`（L2046）、它后面那道
`PipeBarrier<PIPE_V>()`（L2047）、`GatherMask`（L2049-2050）与其后的 `PipeBarrier<PIPE_ALL>()`（L2051）、
逐命中标量写回（L2052-2059）、`u.counts.SetValue` / `pending`（L2060-2061）、每轮末尾的
`PipeBarrier<PIPE_ALL>()`（L2062）、`RadiusCellGroup`、`RadiusCellRows`、`RadiusCellLoad`、
以及所有非 cells 臂（`RadiusGridScan` / `RadiusBucketScan` / 标量链）。

## 2. 屏障论证表（逐条：谁读谁写、哪个 pipe、为什么删得 / 为什么必须留）

DD=3 时血统包一轮查询里，这段循环**执行** 8 道 `PIPE_V`（DD=2 时 5 道），另加 L2047 一道。

| # | 血统行 | 依赖的真实性质 | pipe | v818 处置 | 依据 |
|---|---|---|---|---|---|
| 1 | L2041 `Adds(d)` 之后 | **RAW**：`Mul(v,v,v)` 读 `Adds` 刚写的 `v` | V→V | **留 1 道**（相位 I→II） | 数据依赖，删了必读到旧值。血统包 3 个 d 各有 1 道同类边，本包合并成 1 道组间边 |
| 2 | L2043 `Mul` 之后 | **RAW**：同一 `v` 被下一个 `Add`/`Mul` 读 | V→V | **留 1 道**（相位 II→III） | 同上 |
| 3 | L2044 `Add(dist,dist,v)` 之后 | **RAW**：`CompareScalar(u.mask,u.dist,…)` 读 `dist`；**同时**兼作 **WAR**（下一个 d 的 `Adds` 覆写 `term`） | V→V | **拆成 2 道**：相位 III 内 1 道（d0+d1 → +d2）+ 1 道（末 `Add` → `CompareScalar`） | RAW 部分必须留；WAR 部分**随缓冲拆分自动消失**（每维有自己的缓冲，不再互相覆写） |
| 4 | L2047 `CompareScalar` 之后 | **RAW**：`GatherMask(…, u.mask, …)` 读 `CompareScalar` 写的 `mask` | V→V | **原样保留** | 不动（本包不属于它的变量） |
| 5 | L2051（`PIPE_ALL`） | **V→S**：`GatherMask` 写 `u.hits`，紧接着**标量**读 `u.hits.GetValue(j)` | V→S | **原样保留，绝对不许删** | 跨 pipe（V 写、S 读），删了标量侧读到的是没写完的 `hits` |
| 6 | L2062（每轮末尾 `PIPE_ALL`） | **S→V（WAR）**：本轮标量读 `hits`（=136 KiB）→ 下一轮的 V 写同一块（`GatherMask` 写 `hits`，**本包还多一个 `Adds(u.work)` 写同一地址**） | S→V | **原样保留，绝对不许删** | 本包新增的 `Adds(u.work, …)` 靠的就是这一道；删了 136 KiB 会被 V 提前覆写 |

⇒ **DD=3：8 → 4**（−50%）；**DD=2：5 → 3**（−40%）。
⇒ 4 道 = 算术 DAG 的边数（`Adds → Mul → Add → Add → CompareScalar` 的 4 条真 RAW 边），
**已经是最少值**：不改算子集合就不可能再少一道。
⇒ 判题 8 格里只有 **c4（fp32/D=3）与 c5（fp16/D=3）** 进 cells 臂（`armWorth` 闸，`FACTS` §12.4），
两格都走 **DD=3** ⇒ 兑现的是 −50% 那一档。

### 2.1 中间缓冲在 `RadiusCellExact` 期间到底谁在用（16~104 KiB 逐块核）

| 区段（KiB） | 缓冲 | 精确复核期间 | 能不能当逐维临时缓冲 |
|---|---|---|---|
| 0~2 | `stride` | 死（只有 Load 的 `Gather` / `Rows` 的 `GatherMask` 用） | 容量 2048 lane=8 KiB，**不够**（`al` 可到 4096） |
| 8~10 | `serial` | 死（最后一次读者是 L2111 的 `GatherMask`，结果已落 `packed(3)`） | 同上，不够 |
| 16~24 / 24~32 / 32~40 | `plane(0/1/2)` | **死**（内容已在候选阶段被 `GatherMask` 压实进 `packed`） | **陷阱**：每块只有 `slab=2048` lane=**8 KiB**，而 `al=(used+63)&~63` 可到 **4096 lane=16 KiB** ⇒ 用它会越界。**这就是本包不用 `plane` 而用 `dist/term/work` 的原因** |
| 40~56 / 56~72 / 72~88 | `packed(0/1/2)` | **活**：`Adds` 的右源（被读） | 不许写 |
| 88~104 | `packed(3)` | **活**：`GatherMask` 的 ids 源（被读） | 不许写 |
| 104~120 | `dist` | 活（累加器，与血统包相同） | ✅ 本包 d0 |
| 120~136 | `term` | 活（血统包 d1 的平方；`[128,136)` 与 `halves` 重叠，而 `halves` 只在 Load 用） | ✅ 本包 d1 |
| **136~152** | `work` **与 `hits` 同址** | **GatherMask 之前是死的**：血统包在 d 循环里根本不碰 `work`；`work` 最后一次被读是 L2111（`GatherMask(packed(3)[used], u.work, …)`，输出已落 `packed(3)`）；`hits` 的第一次写是本函数 L2049。⇒ **在 `GatherMask` 之前写 `work` 是安全的** | ✅ 本包 d2。**GatherMask 之后本包一个字节都不碰 `work`** |
| 152~152.5 | `mask` | 活 | 不许写 |
| 152.5~154 | `cut(0..5)` | 死（只有 `RadiusCellRows` 用） | 每块只有 256 B，不够 |
| 154~178 | `rows` / `ys` / `counts` | 活（标量 `GetValue`/`SetValue`） | 不许写 |

⇒ 全函数里容量够（16 KiB）且精确复核期间空闲的缓冲**只有 3 个**（`dist/term/work`）
⇒ 本包支持到 DD=3（DD∈{{2,3}}，见所有 `RadiusCellExact<DD>` 调用点）；DD>3 需要第 4 块缓冲，本包不覆盖。

## 3. 为什么不是已闭方向

- 已闭的「屏障族」是：`PipeBarrier<PIPE_ALL>`→定向旗（`v625-flags`，0.08）、**依赖深度**（`v635-deppar`，**未发**）、
  `flush` 合并（0.010）、`VEC_CH` 扫、`Gather` 平面换位；`v665/v666` 闭的是「删一道被下游完全覆盖的
  **重复** `PIPE_V`」（**单点位删除**，判题 c4 −0.22% 噪声内 / c6 +1.1%）。
  本包**不是删点位**：它改的是依赖图（缓冲不共用 ⇒ WAR 边消失），并让同类 RAW 边按组共享一道屏障。
- `v635-deppar` 在 **grid 臂**做过同族动作（d2 三项各用独立缓冲），**从未发过炮**；本包在 **cells 臂**，
  且是本仓第一次对 `RadiusCellExact` 的屏障结构动手。

## 4. 预期增益与预登记判据

**天花板（判题密度成本分解：建候选 26% / 精确复核 18% / 标量写回 56%）**：本包只能动那 **18%**，
且只动其中的屏障。**绝对上界 = 18% × 4/8 = 9%**（假装精确段一半的时间是 V 排队空转），现实分档：

| 格 | v735 官方读数 | 现分 | −9%（绝对上界） | Δ分 | −5% | Δ分 | −2%（现实） | Δ分 |
|---|---|---|---|---|---|---|---|---|
{rows}

⇒ **即使拿到不可能达到的 −9%，两格合计也只值 {abs_max:.3f} 均分**（8 格等权）；现实 −2% 只值 **{real:.3f} 均分**。
发炮门是「预期均分增益 > +0.5」⇒ **无论怎么乐观，单发都过不了这道门**。

**门槛的稳健形式（不依赖 26/18/56 这份分解）**：本方向能兑现的只有「精确段里的 4 道屏障」，
最多拿走精确段的 4/8 = 一半。反解 `score = 100/(1+ln(t/tbest)/ln1.5)`（`tbest` = 94.263 / 67.681，
v735 = 757.915 / 367.914）：**要让两格合计 +4.0 分（= 8 格等权的 +0.5 均分），c4 与 c5 必须各降 25.4%**
⇒ 也就是**精确复核段必须占 c4/c5 成本的 ≥ 50.8%**。登记口径 18% ⇒ 差 2.8 倍。
⚠️ 这份分解同夜已被打折：`v819-nostore-probe`（sid `6b05aeea85ad43bbe038c2c2`，故意不落盘）
读 c4 **643.767** vs `v810` **659.090** ⇒ 整段写回只值 **15 µs ≈ 2.3%**，与「写回 56%」矛盾
⇒ 我引用的 **18% 因此降级为 `[UNVERIFIED]`**。但上面这条稳健形式不吃 18%：要么精确段 ≥ 50.8%
（与 26/18/56 的任何自洽读法都矛盾），要么本族过不了门。

**判题机实测先例（这是最强的负先验）**：`v666-nbg1k-vbar` 删掉 `RadiusGridScan` 里
**最热**的那一道 `PipeBarrier<PIPE_V>`（每个 `(查询, 块)` 都过、10⁴ 量级/核）：
c4 **1298.372** vs 配对 `v664` **1301.265**（**−0.22%**，噪声内）、c6 **417.795** vs **413.056**（**+1.1%**，更慢）
⇒ 该平台上 V 管道排空成本 ≈ 0（RAW 依赖链上的屏障本来也不额外花钱：消费者反正要等数据）。

**预登记判据（读数回来照此判，不许事后改）**

| 读数 | 判 |
|---|---|
| c4 ≤ 720.0 **且** c5 ≤ 349.5（各 −5%） | **机制成立** ⇒ 继续把 `RadiusCellGroup` 候选阶段的同类串行（L2088-2101）也拆相位（**另一包**，不与本包合并） |
| c4 ∈ [750, 766] **且** c5 ∈ [364, 372]（±1.5%） | **读不出** ⇒ 本行按已闭线归档，「cells 臂删屏障」整族关闭 |
| c4 ≥ 766 或 c5 ≥ 372 | **负收益** ⇒ 回滚到 `{BASE}`，并记「V 屏障在该平台有正作用」这一反例 |
| 任一格 WA / RE | **立刻回滚**，并把「血统包 L2090-2091 那种相邻独立向量 op」这条先例记为**不成立**（本仓首条） |

**但按 §4 的均分换算，无论落在哪一档都不值得花一发额度（上界 {abs_max:.2f} 均分）。**

### 4.1 建议的执行顺序（不发本包）

1. **先读同窗口的 `v833-probe-notexact`**（已建、未发；`RadiusCellExact` 首行 `return 1`）：
   它给出的 `精确复核 = 644 − c4(v833)` 就是本族的 `p`。**`p × 0.5` 换不出 +0.5 均分 ⇒
   本族永久关闭，v818 不必发**（上式已算：需 `p ≥ 50.8%`）。
2. **若要钉死「一道 `PipeBarrier<PIPE_V>` 值多少」这个本仓还没有的常量**，用**膨胀探针**而不是本包：
   把本包同一位置插成 **+16 道** `PipeBarrier<PIPE_V>()` ⇒ bit-exact、**必 8/8 Pass / precision 全 1**
   （`v819` 那种「故意不落盘」的探针会被判 WA ⇒ c5-c8 全 `Skipped`，只能读 c4；膨胀探针不吃这个亏）。
   读出 Δ ⇒ **每道屏障 = Δ/16、本包（−4 道）= Δ/4**，一发同时判掉整族。

## 5. 本地门禁 —— 它证明了什么、**没有**证明什么

| 门 | 命令 | 结果 |
|---|---|---|
| 通用 | `python -X utf8 -B build\\_suite_vec.py v818-nobar` | **RESULT: PASS (0 / 29)** |
| cells 臂 | `python -X utf8 -B build\\_suite_cells.py v818-nobar` | **RESULT: PASS (0 / 8)** |
| 破坏性对照 | 生成器 `--sabotage`（把 d1 的源改读 `packed(0)`）后跑 `_suite_cells.py` | **RESULT: FAIL (7 / 8)** ⇒ cells 门禁真的执行到被改的这段，正向 PASS 不是假读数 |

⚠️ **两列对拍只证语义、不证并发。** 本地 shim（`build/research/2dtile/shim2dt.h`）里
`PipeBarrier` 是**空实现、没有流水模型** ⇒ 屏障删掉本地照样 PASS。
**不许把 PASS 说成「证明没有竞态」**：本包的并发安全性只有真机 `8/8 Pass + precision 全 1` 能证。

## 6. 真机风险清单（本地证不了的三条）

1. **相邻独立向量 op 之间不插屏障**（三发 `Adds` 连排 / 三发 `Mul` 连排）。血统包自己在热路径上已有
   同形先例（`RadiusCellGroup` L2090-2091 两发独立 `Adds`、L2093-2094 两发独立 `Maxs/Mins`，
   判题机 8/8 Pass）——但本包是**三连发**，比先例深一发。
2. **`work` 与 `hits` 同址（136 KiB）**：本包在 `GatherMask` **之前**写 `work`，靠 L2062 那道
   `PIPE_ALL` 保证上一轮标量读 `hits` 已经读完。若这道语义不成立，最坏表现是 **WA**（`ids` 被
   `o1` 的平方值污染），不是崩溃。
3. **最坏表现**：`WA`（`precision` ≠ 1、逐格成片错值）**或** 若漏掉一条 RAW 边则 `AGENTS` §4.2 的
   「0.025 s 级」时间崩溃。本包每条 RAW 边都留了屏障（DD=3 共 4 条边 / 4 道屏障），可逐条数。

**没有新增的风险面**：不加任何 API、不加任何对齐要求、不扩 UB（`al ≤ 4096` lane = 16 KiB
= `dist/term/work` 的 `capacity`，与血统包同）、UB 末端仍是 **182272**。
"""
    return head + NOTES_TAIL


def main():
    sabotage = "--sabotage" in sys.argv[1:]
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert hashlib.md5(raw).hexdigest().upper() == BASE_MD5, "血统包 md5 不符（基线被动过？）"
    assert len(raw) == BASE_BYTES
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1, ("anchor", text.count(OLD))
    text = text.replace(OLD, NEW_BLOCK, 1)
    if sabotage:
        assert text.count(SAB_OLD) == 1, ("sab", text.count(SAB_OLD))
        text = text.replace(SAB_OLD, SAB_NEW, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out, "生成物里有 CRLF —— 提交门禁会整包拦下"
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()

    rows, abs_max, real = ceiling_lines()
    notes = notes_md(md5, len(out), len(out) - len(raw), abs_max, real,
                     "\n".join(r for r, _ in rows))
    (dst / "NOTES.md").write_text(notes, encoding="utf-8", newline="\n")

    print(f"{NEW}: kernel {len(out)} B ({len(out) - len(raw):+d}) md5 {md5}"
          + ("   [SABOTAGE]" if sabotage else ""))
    print(f"  PIPE_V in exact block: DD=2 5->3 (-40%)   DD=3 8->4 (-50%)")
    print(f"  ceiling: abs {abs_max:.3f} / real {real:.3f} mean-score  (gate +0.500)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
