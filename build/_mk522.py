# -*- coding: utf-8 -*-
"""v522-ppf：fp32 稠密臂的块缓冲 ping-pong（把每块的 GM→UB DMA 与上一块的向量/标量活重叠）。

唯一变量 = 块缓冲多一份 + 每个缓冲各自一对旗标（id 0 / id 1）。语义与 v511 逐字节相同。
基线是 v511-f2cast（不是 v521），保证一发一个变量。
"""
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v522-ppf")
KER = os.path.join(DST, "op_kernel", "radius.cpp")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

s = io.open(KER, encoding="utf-8").read()
n0 = len(s)


def sub1(old, new, tag):
    global s
    assert s.count(old) == 1, "anchor: " + tag + " count=" + str(s.count(old))
    s = s.replace(old, new, 1)


# ---------------- 1. 臂内 UB 布局：第二份块缓冲（本臂自己的 cur 链，与主路的 oRAW 无关） ----------------
sub1("    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);",
     "    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);\n"
     "    // [v522 · 本包唯一变量] ping-pong 的第二份块缓冲。本臂自己的 `cur` 账（DD=3 时总计 ~53 KB），\n"
     "    //   与 `RadiusGridScan` 那条主路的 oRAW/oIXB 179 KB 账**互不相干**，不会把静态闸顶过 188 KB。\n"
     "    const uint32_t oRawB = cur; cur += (uint32_t)(VEC_CH * DD * 4);",
     "layout oRawB")

sub1("    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));",
     "    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));\n"
     "    // [v522] ping-pong 的第二份（只在本臂内、只给 fp32 用）\n"
     "    LocalTensor<float>    rawB(TPosition::VECCALC, oRawB, (uint32_t)(VEC_CH * DD));",
     "decl rawB")

# ---------------- 2. 预取第 0 块 + 两个"在飞"记账（进入块循环之前） ----------------
sub1("        for (int64_t it = 0; it < nIter && remain > 0; ++it) {\n            // [v327-fix] 块序",
     "        // ===== [v522 · 本包唯一变量] 块缓冲 ping-pong =====\n"
     "        // 旧写法：每块 `DataCopy(raw) → 等落地 → Gather → 查询`，块的 GM 延迟**完全没被隐藏**；\n"
     "        //   而外层每 VEC_QB 条查询就要把全部块重扫一遍 ⇒ 每核要吃 `chunks × blocks` 次串行 DMA 延迟。\n"
     "        // 新写法：进循环前先发第 0 块；循环里一进块就只**等**本块（上一轮已发），随即把**下一块**\n"
     "        //   发进另一个缓冲 —— 它的飞行时间与本块的 Duplicate/Gather/查询循环重叠。\n"
     "        // 旗标：缓冲 A 用 id 0、缓冲 B 用 id 1（互不串线）；`pendM`/`pendV` 记账保证\n"
     "        //   「每个 SetFlag 恰好被 WaitFlag 一次」，`break` 早退时在循环外用它们把残留消费掉。\n"
     "        int64_t pendM = -1;   // 已 Set 未 Wait 的 MTE2_V id\n"
     "        int64_t pendV = -1;   // 已 Set 未 Wait 的 V_MTE2 id\n"
     "        if (nIter > 0) {\n"
     "            const int64_t  v0   = ((n) < VEC_CH) ? n : VEC_CH;\n"
     "            const uint32_t nf00 = (((uint32_t)(v0 * DD)) + 7u) & ~7u;\n"
     "            DataCopy(raw, gx[0], nf00);\n"
     "            SetFlag<HardEvent::MTE2_V>(0);\n"
     "            pendM = 0;\n"
     "        }\n"
     "        for (int64_t it = 0; it < nIter && remain > 0; ++it) {\n            // [v327-fix] 块序",
     "prefetch block0")

# ---------------- 3. 块体：等本块 → 发下一块 → 用本块缓冲 ----------------
sub1("            const uint32_t nf8 = (nf + 7u) & ~7u;\n"
     "            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);\n"
     "            SetFlag<HardEvent::MTE2_V>(0);\n"
     "            WaitFlag<HardEvent::MTE2_V>(0);",
     "            const uint32_t nf8 = (nf + 7u) & ~7u;\n"
     "            // 本块数据已在上一轮（或循环前的预取）发出，这里只等它落地\n"
     "            if ((it & 1) == 0) { WaitFlag<HardEvent::MTE2_V>(0); } else { WaitFlag<HardEvent::MTE2_V>(1); }\n"
     "            pendM = -1;\n"
     "            // 立刻把**下一块**发进另一个缓冲：与本块的 Duplicate/Gather/查询循环重叠\n"
     "            //   （`it + 1 < nIter` ⇒ 下一块 valid > 0 恒成立，nIter == ceil(n / VEC_CH)）\n"
     "            if (it + 1 < nIter) {\n"
     "                const int64_t  nb2 = (it + 1) * VEC_CH;\n"
     "                const int64_t  nvl = ((n - nb2) < VEC_CH) ? (n - nb2) : VEC_CH;\n"
     "                const uint32_t nfn8 = (((uint32_t)(nvl * DD)) + 7u) & ~7u;\n"
     "                // WAR：目标缓冲的上一批 V 读者（Gather）必须先完成 —— 它的 SetFlag 在 it-1 的结尾\n"
     "                if (it >= 1) {\n"
     "                    if (((it + 1) & 1) == 0) { WaitFlag<HardEvent::V_MTE2>(0); }\n"
     "                    else                     { WaitFlag<HardEvent::V_MTE2>(1); }\n"
     "                    pendV = -1;\n"
     "                }\n"
     "                if ((it & 1) == 0) {\n"
     "                    DataCopy(rawB, gx[(uint32_t)(nb2 * DD)], nfn8);\n"
     "                    SetFlag<HardEvent::MTE2_V>(1);\n"
     "                    pendM = 1;\n"
     "                } else {\n"
     "                    DataCopy(raw, gx[(uint32_t)(nb2 * DD)], nfn8);\n"
     "                    SetFlag<HardEvent::MTE2_V>(0);\n"
     "                    pendM = 0;\n"
     "                }\n"
     "            }\n"
     "            LocalTensor<float> src = ((it & 1) == 0) ? raw : rawB;",
     "block body")

# ---------------- 4. Gather 读本块缓冲；V_MTE2 改成按缓冲记 ----------------
sub1("            Gather(c0, raw, idx, 0u, (uint32_t)valid);      // 第 0 分量（基址 0 B）\n"
     "            Gather(c1, raw, idx, 4u, (uint32_t)valid);      // 第 1 分量（基址 4 B）\n"
     "            if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }\n"
     "            PipeBarrier<PIPE_V>();\n"
     "            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）\n"
     "            WaitFlag<HardEvent::V_MTE2>(0);",
     "            Gather(c0, src, idx, 0u, (uint32_t)valid);      // 第 0 分量（基址 0 B）\n"
     "            Gather(c1, src, idx, 4u, (uint32_t)valid);      // 第 1 分量（基址 4 B）\n"
     "            if (DD == 3) { Gather(c2, src, idx, 8u, (uint32_t)valid); }\n"
     "            PipeBarrier<PIPE_V>();\n"
     "            // WAR：本块缓冲的下一批 DataCopy 不得早于这次 Gather（Gather 是它的最后读者）。\n"
     "            //   ping-pong 下 wait 挪到「下一轮发同一缓冲之前」（见上面的 `it >= 1` 分支）。\n"
     "            if ((it & 1) == 0) { SetFlag<HardEvent::V_MTE2>(0); pendV = 0; }\n"
     "            else                { SetFlag<HardEvent::V_MTE2>(1); pendV = 1; }",
     "gathers")

# ---------------- 5. 循环外消费残留旗标 ----------------
sub1("        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径 `radius_done` 之后的循环逐槽等价",
     "        // [v522] `break` / 正常结束：把可能还在飞的预取与最后一次 Gather 的旗标消费干净\n"
     "        if (pendM == 0)      { WaitFlag<HardEvent::MTE2_V>(0); }\n"
     "        else if (pendM == 1) { WaitFlag<HardEvent::MTE2_V>(1); }\n"
     "        if (pendV == 0)      { WaitFlag<HardEvent::V_MTE2>(0); }\n"
     "        else if (pendV == 1) { WaitFlag<HardEvent::V_MTE2>(1); }\n"
     "        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径 `radius_done` 之后的循环逐槽等价",
     "tail consume")

io.open(KER, "w", encoding="utf-8", newline="").write(s)
print("kernel written: %d -> %d bytes" % (n0, len(s)))

io.open(os.path.join(DST, "README.md"), "w", encoding="utf-8", newline="").write(
    "# v522-ppf —— fp32 稠密臂的块缓冲 ping-pong\n\n"
    "血统 v511-f2cast。唯一变量 = 块缓冲多一份 + 两个缓冲各自一对 MTE2_V / V_MTE2 旗标（id 0 / id 1）。\n"
    "目标：把每块的 GM→UB DMA 延迟藏到上一块的向量/标量活下面。详见 NOTES.md。\n")

io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(
    """# v522-ppf —— 每块的 GM 延迟从来没被藏起来

血统：`v511-f2cast`（纪录包，均分 **24.867**）。

## 1. 唯一变量

`RadiusGridScan` 的 fp32 稠密臂，块循环原来是：

```cpp
DataCopy(raw, gx[base*DD], nf8);
SetFlag<MTE2_V>(0); WaitFlag<MTE2_V>(0);   // ← 等这一块落地（延迟裸露）
Duplicate/Gather/查询循环/标量复核
```

改成 ping-pong（唯一变量 = **多一份缓冲 `rawB` + 每个缓冲各自一对旗标**）：

```cpp
// 进循环前
DataCopy(raw, gx[0], nf00); SetFlag<MTE2_V>(0);
for (it ...) {
    WaitFlag<MTE2_V>(it&1);                  // 只等本块（上一轮已发）
    if (it+1 < nIter) {                      // 立刻发下一块到另一个缓冲
        if (it >= 1) { WaitFlag<V_MTE2>((it+1)&1); }   // WAR：该缓冲的 Gather 已结束
        DataCopy(it&1 ? raw : rawB, ...); SetFlag<MTE2_V>((it+1)&1);
    }
    src = (it&1) ? rawB : raw;
    Duplicate/Gather(src)/查询循环/标量复核
    SetFlag<V_MTE2>(it&1);
}
// 循环外把 pendM/pendV 记账的残留消费掉（`break` 早退也平衡）
```

`pendM`/`pendV` 两个标量记账保证「每个 SetFlag 恰好被 WaitFlag 一次」，这是死锁的唯一来源，
所以它被单独写出来、并在循环外兜底。

## 2. 为什么值得试（本夜的真机证据）

1. **v519**：每块加一次全排空 ⇒ c7 +6.01、c8 +5.47 µs ⇒ **这些臂是串行化受限的**，不是算力受限。
2. **v520（03:46）**：一次每核建表（`ntab/2` 次 64 位 SetValue）在 **c6 上值 +34.92 µs**（+8%）、
   c4 +11.59、c5 +8.15 ⇒ 每核固定标量/UB 写活在 ms 格上很贵 ⇒ "等/写"这类串行项是真钱。
3. 结构上，块循环**套在**"每 VEC_QB 条查询"的外层 ⇒ 每核要吃 `查询块数 × 块数` 次**串行** DMA 延迟。
   ping-pong 不动语义、不动循环次序，只把这段延迟藏起来。

## 3. UB 账（关键约束）

`raw` 是 `NB * DD * 4`（DD=3 时 24 KiB）。再要一份：ubEnd 164608 → **189184 B**，
仍 < 静态闸 `188 * 1024 = 192512` ✓；但**只做 fp32 臂**——若 fp16 臂也加一份（18 KiB），
ubEnd 会到 195328 > 闸 ⇒ 稠密臂整段 `return false` ⇒ **本包变成精确 no-op，白烧一发**。

## 4. 判据（发炮前登记）

- **c4 ≤ 1250 µs（−7%）或 c6 ≤ 430 µs（−6%）** ⇒ 延迟暴露是真的，继续在 fp16 臂上按同一手法做
  （届时需先把 `rawH` 也 ping-pong 或把 fp32 的第二份缩到 `VEC_CH` 宽以腾出 UB）。
- **三格 ms 全在 ±0.4% 内** ⇒ 说明块 DMA 延迟已被别的东西（查询循环的长度）完全遮住，
  本条关闭，接下来只打「每查询块重扫全块 ⇒ 字节量」那条结构改动。
- 任何 WA / TLE ⇒ 旗标记账有洞，立刻回滚，并把这条写进纪律（这是本夜唯一有 TLE 风险的包）。

## 5. 读数

sid `未发`。
""")
print("package written:", DST)
