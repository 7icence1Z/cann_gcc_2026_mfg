# -*- coding: utf-8 -*-
"""v523-pp：稠密网格臂（RadiusGridScan）的 fp32 块缓冲 ping-pong —— 把每块的 GM→UB DMA 藏起来。

血统 v511-f2cast。唯一变量 = 多一份块缓冲 + 每个缓冲各自一对 MTE2_V / V_MTE2 旗。
只做 fp32（fp16 的第二份 rawH+raw 要 36 KB，会把 ubEnd 顶过 188 KB 静态闸 ⇒ 那半边逐字节不动）。
"""
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v523-pp")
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


# ---------------- 1. 布局：第二份块缓冲（fp32 才有长度） ----------------
sub1("    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);",
     "    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);\n"
     "    // ===== [v523 · 本包唯一变量] 块缓冲 ping-pong 的第二份 =====\n"
     "    // 只给 fp32 臂（FP16 实体化里长度为 0 ⇒ 那半边 ubEnd 逐字节不动、行为不变）。\n"
     "    // 账：fp32 DD=3 时 ubEnd 164608 → 189184 B，仍 < 静态闸 188*1024 = 192512（余量 3.3 KB）。\n"
     "    //   不能连 fp16 一起做：fp16 需要 rawH(NB*DD*2)+raw 各一份 = 36 KB ⇒ 201472 B 越闸，\n"
     "    //   整条稠密臂会 `return false` 退化成死路。\n"
     "    const uint32_t oRAWB = cur; cur = ((cur + (uint32_t)((FP16 || NRC_GM_PLANE) ? 0 : (NB * DD * 4)) + 63u) & ~63u);",
     "layout oRAWB")

sub1("#if !NRC_GM_PLANE\n"
     "    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));",
     "#if !NRC_GM_PLANE\n"
     "    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));\n"
     "    // [v523] ping-pong 的第二份（FP16 实体化里长度 1、与 oQY0 同址，但那段代码不会被编译进来）\n"
     "    LocalTensor<float>    rawB(TPosition::VECCALC, oRAWB, (uint32_t)((FP16 || NRC_GM_PLANE) ? 1 : (NB * DD)));",
     "decl rawB")

# ---------------- 2. 进块循环前：预取第 0 块 + 在飞记账 ----------------
sub1("        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {",
     "        // ===== [v523 · 本包唯一变量] fp32 块缓冲 ping-pong =====\n"
     "        // 旧写法：每块 `DataCopy(raw) → 立刻 WaitFlag` ⇒ 每次搬块的 GM 延迟完全裸露；\n"
     "        //   而外层每 QM 条查询就要把全部块重扫一遍 ⇒ 每核吃 `查询块数 × 块数` 次串行延迟。\n"
     "        // 新写法：进循环前先发第 0 块；每进一块只**等**本块（上一轮已发），随即把**下一块**\n"
     "        //   发进另一个缓冲 —— 它在本块「nq 条查询 × 稠密向量扫」的时间里落地。\n"
     "        // 旗号：缓冲 A = MTE2_V(0)/V_MTE2(2)，缓冲 B = MTE2_V(1)/V_MTE2(3)；\n"
     "        //   `pendM`/`pendV` 记账保证每个 SetFlag 恰好被 WaitFlag 一次（`remain` 早退也平衡）。\n"
     "        int64_t pendM = -1;\n"
     "        int64_t pendV = -1;\n"
     "        if (!FP16) {\n"
     "            const int64_t  v0   = ((n) < NB) ? n : NB;\n"
     "            const uint32_t nf00 = (uint32_t)(((v0 * DD) + 7) & ~((int64_t)7));\n"
     "            DataCopy(raw, gx[0], nf00);\n"
     "            SetFlag<HardEvent::MTE2_V>(0);\n"
     "            pendM = 0;\n"
     "        }\n"
     "        int64_t itc = 0;\n"
     "        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB, ++itc) {",
     "prefetch block0")

# ---------------- 3. 平面载入：fp32 走 ping-pong 分支 ----------------
sub1("                DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);\n"
     "                SetFlag<HardEvent::MTE2_V>(0);\n"
     "                WaitFlag<HardEvent::MTE2_V>(0);\n"
     "            }",
     "                // [v523] 本块数据在上一轮（或循环前）就发出去了，这里只等它落地\n"
     "                if ((itc & 1) == 0) { WaitFlag<HardEvent::MTE2_V>(0); }\n"
     "                else                { WaitFlag<HardEvent::MTE2_V>(1); }\n"
     "                pendM = -1;\n"
     "                // WAR：下一个要写的缓冲，它的上一批 V 读者（Gather）必须先完成 ——\n"
     "                //   那对旗在上一轮结尾 SetFlag ⇒ 这里恰好配上一个 Wait。\n"
     "                //   **无条件**（不看是否真有下一块）：否则最后一块会把 pendV 覆盖掉、留下一个永远\n"
     "                //   Set 了没人 Wait 的矮旗，下一次进这条臂时旗号就带脏。\n"
     "                if (itc >= 1) {\n"
     "                    if (((itc + 1) & 1) == 0) { WaitFlag<HardEvent::V_MTE2>(2); }\n"
     "                    else                       { WaitFlag<HardEvent::V_MTE2>(3); }\n"
     "                    pendV = -1;\n"
     "                }\n"
     "                // 立刻把**下一块**发进另一个缓冲（`nbase + NB < n` ⇒ 下一块 valid > 0 恒成立）\n"
     "                if (nbase + NB < n) {\n"
     "                    const int64_t  nv2  = ((n - (nbase + NB)) < NB) ? (n - (nbase + NB)) : NB;\n"
     "                    const uint32_t nf2  = (uint32_t)(((nv2 * DD) + 7) & ~((int64_t)7));\n"
     "                    if ((itc & 1) == 0) {\n"
     "                        DataCopy(rawB, gx[(uint32_t)((nbase + NB) * DD)], nf2);\n"
     "                        SetFlag<HardEvent::MTE2_V>(1);\n"
     "                        pendM = 1;\n"
     "                    } else {\n"
     "                        DataCopy(raw, gx[(uint32_t)((nbase + NB) * DD)], nf2);\n"
     "                        SetFlag<HardEvent::MTE2_V>(0);\n"
     "                        pendM = 0;\n"
     "                    }\n"
     "                }\n"
     "            }",
     "fp32 plane load")

# ---------------- 4. Gather 读本块的缓冲 ----------------
sub1("            Gather(c0, raw, ix, 0u, nvu);\n"
     "            Gather(c1, raw, ix, 4u, nvu);\n"
     "            if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }",
     "            // [v523] 本块的源缓冲按 itc 奇偶交替（fp16 恒为 raw）\n"
     "            LocalTensor<float> src = (!FP16 && ((itc & 1) != 0)) ? rawB : raw;\n"
     "            Gather(c0, src, ix, 0u, nvu);\n"
     "            Gather(c1, src, ix, 4u, nvu);\n"
     "            if (DD == 3) { Gather(c2, src, ix, 8u, nvu); }",
     "gathers")

# ---------------- 5. 块尾 WAR：fp32 改成按缓冲记（延后到下一轮发同一缓冲之前才等） ----------------
sub1("            PipeBarrier<PIPE_V>();\n"
     "            SetFlag<HardEvent::V_MTE2>(1);\n"
     "            WaitFlag<HardEvent::V_MTE2>(1);\n"
     "        }",
     "            PipeBarrier<PIPE_V>();\n"
     "            if (FP16) {\n"
     "                SetFlag<HardEvent::V_MTE2>(1);   // 与基线逐字相同（fp16 半边不动）\n"
     "                WaitFlag<HardEvent::V_MTE2>(1);\n"
     "            } else {\n"
     "                // [v523] WAR 旗只 **Set**、不在这里等；等的位置挪到「下一次要覆盖同一缓冲之前」\n"
     "                if ((itc & 1) == 0) { SetFlag<HardEvent::V_MTE2>(2); pendV = 2; }\n"
     "                else                { SetFlag<HardEvent::V_MTE2>(3); pendV = 3; }\n"
     "            }\n"
     "        }\n"
     "        // [v523] 把可能还在飞的预取与最后一次 Gather 的旗消费干净（`remain` 早退也平衡）\n"
     "        if (pendM == 0)      { WaitFlag<HardEvent::MTE2_V>(0); }\n"
     "        else if (pendM == 1) { WaitFlag<HardEvent::MTE2_V>(1); }\n"
     "        if (pendV == 2)      { WaitFlag<HardEvent::V_MTE2>(2); }\n"
     "        else if (pendV == 3) { WaitFlag<HardEvent::V_MTE2>(3); }",
     "block-end WAR")

io.open(KER, "w", encoding="utf-8", newline="").write(s)
print("kernel written: %d -> %d bytes" % (n0, len(s)))

io.open(os.path.join(DST, "README.md"), "w", encoding="utf-8", newline="").write(
    "# v523-pp —— 稠密网格臂的块缓冲 ping-pong（fp32）\n\n"
    "血统 v511-f2cast。唯一变量 = `RadiusGridScan` 的 fp32 块缓冲多一份 + 每个缓冲各自一对 MTE2_V / V_MTE2 旗。\n")

io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(
    """# v523-pp —— 每块的 DMA 延迟从来没被藏起来

血统：`v511-f2cast`（纪录包，均分 **24.867**）。**只动 fp32 臂**。

## 1. 唯一变量

`RadiusGridScan`（真正在跑的那条稠密臂，见 `ops/radius/v522-vslock/NOTES.md` §0 的死臂自查）
的块循环原来是：

```cpp
for (nbase += NB) {
    DataCopy(raw, gx[nbase*DD], nf8);
    SetFlag<MTE2_V>(0); WaitFlag<MTE2_V>(0);   // ← 立刻等，延迟裸露
    Duplicate/Gather ; for q { ... } ; SetFlag<V_MTE2>(1); WaitFlag<V_MTE2>(1);
}
```

改成 ping-pong（唯一变量 = **多一份 `rawB` + 每个缓冲各自一对旗**）：

```cpp
// 循环前：发第 0 块
DataCopy(raw, gx[0], nf00); SetFlag<MTE2_V>(0);
for (nbase += NB, ++itc) {
    WaitFlag<MTE2_V>(itc&1);                       // 只等本块（上一轮已发）
    if (nbase + NB < n) {                          // 立刻发下一块到另一个缓冲
        if (itc >= 1) WaitFlag<V_MTE2>(2 + ((itc+1)&1));   // WAR：该缓冲的 Gather 已结束
        DataCopy(itc&1 ? raw : rawB, ...); SetFlag<MTE2_V>((itc+1)&1);
    }
    src = (itc&1) ? rawB : raw;
    Duplicate/Gather(src) ; for q { ... }
    SetFlag<V_MTE2>(2 + (itc&1));                  // 只 Set，等的位置已挪到下一轮
}
// 循环外把 pendM/pendV 记账的残留消费掉
```

## 2. 为什么值得试

1. **v520（03:46，真读数）**：一次每核建表（1024 次 64 位 SetValue）在 c6 上值 **+34.92 µs**、c4 +11.59、
   c5 +8.15 ⇒ 这条臂上"每核固定/串行项"是真钱，量级远超噪声。
2. 结构上，块循环**套在**"每 QM 条查询"的外层 ⇒ 每核的串行 DMA 延迟次数 = `查询块数 × 块数`；
   而每块的向量+标量活（nq 条查询 × 稠密扫）是 µs 量级 ⇒ 预取能把这段延迟几乎完全遮住。
3. fp16 半边**一个字都没动**（UB 预算不够：fp16 要 36 KB 额外，ubEnd 会到 201472 B 越过 188 KB 静态闸，
   整条稠密臂会 `return false` 退化成死路 ⇒ 本包只做 fp32；fp16 待 fp32 读数成立后再想办法）。

## 3. UB 账

fp32 DD=3：`oRAW`(24576) 之后再要一份 24576 ⇒ ubEnd **164608 → 189184 B** < 188*1024 = 192512 ✓（余量 3.3 KB）。
FP16 实体化里 `oRAWB` 增量 0、`rawB` 长度 1 ⇒ 那半边布局逐字节不变。
（`wOK`（攒批闸，`wEnd <= 188 KB`）在基线里本来就是 false ⇒ 本包不改变攒批开关。）

## 4. 判据（发炮前登记）

- **c4 ≤ 1240 µs（−8%）或 c6 ≤ 425 µs（−7%）** ⇒ 块 DMA 延迟裸露是真的；下一发把 fp16 半边也做
  （做法：把 fp16 的 `rawH` 缩成 `NB*DD` 的一半宽度双缓冲，或让 fp16 复用 `rawB` 当 Cast 落点以省 12 KB）。
- **三格 ms 全在 ±0.5% 内** ⇒ 延迟已被"每块 nq 条查询"遮住 ⇒ 本条关闭。
- 任何 WA / 内核 hang（TLE）⇒ 旗记账有洞，立刻回滚。

## 5. 读数

sid `未发`。内核 md5 `__MD5__`。
""")
print("package written:", DST)
