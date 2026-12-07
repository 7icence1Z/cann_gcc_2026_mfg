# -*- coding: utf-8 -*-
"""v2546-c6forge: build package from v2523-c4dbl + single-variable patch.

Mechanism: the point-resident UB region (mk/ixi/c0/c1) is sized for the worst
case alN == 8192 (98 432 B) but c6 only needs alN == 2048 (24 960 B).  Freeing
that makes room for d2b/ttb to hold 8192 float instead of 4096 float, which
lets the 1024-tier carry 8 queries per pass (was 4) and the 2048-tier carry 4
queries per pass (was 2) with the *same* total lane count.  Nothing else moves.
"""
import os
import shutil
import sys

SRC = r"ops\radius\v2523-c4dbl"
DST = r"ops\radius\v2546-c6forge"
KER = os.path.join(DST, "op_kernel", "radius.cpp")

assert DST.endswith("v2546-c6forge")
if os.path.isdir(DST):
    shutil.rmtree(DST)          # 只清本脚本自己刚建的那一份
shutil.copytree(SRC, DST)

with open(os.path.join(SRC, "op_kernel", "radius.cpp"), "r",
          encoding="utf-8", newline="") as f:
    src = f.read()
assert "\r\n" not in src and "\r" not in src, "baseline is not pure LF"
lines_before = src.count("\n")

OUT = []
def rep(old, new, n=1, tag=""):
    global src
    c = src.count(old)
    if c != n:
        sys.exit("ERR[%s]: found %d occurrence(s), expected %d\n%r"
                 % (tag, c, n, old[:160]))
    src = src.replace(old, new)
    OUT.append((tag, old, new))

# ---------------------------------------------------------------- R1: layout
OLD_LAYOUT = (
    "    const int32_t uMK   = 0;        // 1024   命中掩码（alN 位）\n"
    "    const int32_t uIXI  = 1024;     // 32896  恒等表（alN+32 冗余，倍长末轮向上取整留隙）\n"
    "    const int32_t uC0   = 33920;    // 32768  x0\n"
    "    const int32_t uC1   = 66688;    // 32768  x1\n"
    "    const int32_t uRAW  = 99456;    // 32768  载入期 = raw 分块（4096 点）；**载入后 = d2b[4096]+ttb[4096]（v2000 复用）**\n"
    "    const int32_t uIXC  = 132224;   // 16384  载入期 = 分块字节偏移表；载入后空闲（v2000 起不再复用）\n"
    "    const int32_t uT0   = 148608;   // 16384  **载入后 = tmp8[4096]（8×512 int32，v2000 复用）**；原 tmp0(2048) 只是它的前 1/2\n"
    "    const int32_t uT1   = 156800;   // 8192   tmp1（j 行压实）= **tmp8 的后 1/2**（同一块 UB，见 v2000 注释）\n"
    "    const int32_t uD2   = 164992;   // 2048   d2（512 lane）\n"
    "    const int32_t uTT   = 167040;   // 2048   tt（512 lane）\n"
    "    const int32_t uROWA = 169088;   // 2048   rowI\n"
    "    const int32_t uROWB = 171136;   // 2048   [v2031 · P1a] 旧 rowJ 槽已弃用（rowJ 迁到 uROWJ）\n"
    "    const int32_t uROWJ = 179712;   // 4096   [v2031 · P1a] rowJ = GRP*kpad + 512 槽 padding（≤ 1024 int32）\n"
    "    const int32_t uMKB  = 173184;   // 128    静态重排掩码（GRP*kpad 位）\n"
    "    const int32_t uPK32 = 173312;   // 2048   压缩后 int32 暂存\n"
    "    const int32_t uPK64 = 175360;   // 4096   压缩后 int64 暂存\n"
    "    const int32_t uYI   = 179456;   // 256    y 分块\n"
    "    const int32_t uEnd  = 183808;   // [v2031 · P1a] 179712 + (GRP*kpad+512)*4 = 183808 < 188 KB\n"
    "    static_assert(uEnd <= 188 * 1024, \"v1970 UB budget violated\");\n"
)

NEW_LAYOUT = (
    "    //   ===== [v2546 · 唯一变量] 点集常驻区按 `alN` 收窄 ⇒ 腾出宽度给 `d2b`/`ttb` =====\n"
    "    //   `mk/ixi/c0/c1` 的常数是按最坏 `alN = 8192`（98 432 B）写死的；c6 档 `alN <= 2048`\n"
    "    //   只要 24 960 B ⇒ 把省下的 73 472 B 换成 `d2b`/`ttb` 的第二个 4096 窗口，\n"
    "    //   使 1024 档每 pass 载 8 条查询、2048 档每 pass 载 4 条（lane 数与 op 数逐字不变，\n"
    "    //   只是每 pass 的依赖阶段/屏障次数减半）。`alN > 2048` 时 dcap = 4096，整套偏移\n"
    "    //   与 v2523 逐字节相同（见 NOTES §3 的代数核对）。\n"
    "    const bool    wideB = (alN <= 2048u);\n"
    "    const int32_t dcap  = wideB ? 8192 : 4096;   // d2b / ttb 各多少条 float\n"
    "    const int32_t Wt2   = wideB ? 8 : 4;         // 1024 档每 pass 查询数\n"
    "    const int32_t Wt4   = wideB ? 4 : 2;         // 2048 档每 pass 查询数\n"
    "\n"
    "    const int32_t uMK   = 0;        // 1024   命中掩码（alN 位，物理容量恒 1024 B）\n"
    "    const int32_t uIXI  = 1024;     // (alN+32)*4  恒等表（倍长末轮向上取整留隙）\n"
    "    const int32_t uC0   = uIXI + (int32_t)(alN + 32u) * 4;   // alN*4  x0\n"
    "    const int32_t uC1   = uC0 + (int32_t)alN * 4;            // alN*4  x1\n"
    "    const int32_t uRAW  = uC1 + (int32_t)alN * 4;   // 载入期 = raw 分块（4096 点）；载入后 = d2b+ttb\n"
    "    const int32_t uTTB  = uRAW + dcap * 4;          // 第二个窗口（仅 wideB 时存在）\n"
    "    const int32_t uIXC  = uTTB + dcap * 4;          // 16384  载入期 = 分块字节偏移表\n"
    "    const int32_t uT0   = uIXC + 16384;             // 16384  tmp8[4096]；原 tmp0(2048) 只是它的前 1/2\n"
    "    const int32_t uT1   = uT0 + 8192;               // 8192   tmp1（j 行压实）= tmp8 的后 1/2\n"
    "    const int32_t uD2   = uT0 + 16384;              // 2048   d2（512 lane）\n"
    "    const int32_t uTT   = uD2 + 2048;               // 2048   tt（512 lane）\n"
    "    const int32_t uROWA = uTT + 2048;               // 2048   rowI\n"
    "    const int32_t uROWB = uROWA + 2048;             // 2048   旧 rowJ 槽已弃用（rowJ 迁到 uROWJ）\n"
    "    const int32_t uMKB  = uROWB + 2048;             // 128    静态重排掩码（GRP*kpad 位）\n"
    "    const int32_t uPK32 = uMKB + 128;               // 2048   压缩后 int32 暂存\n"
    "    const int32_t uPK64 = uPK32 + 2048;             // 4096   压缩后 int64 暂存\n"
    "    const int32_t uYI   = uPK64 + 4096;             // 256    y 分块\n"
    "    const int32_t uROWJ = uYI + 256;                // 4096   rowJ = GRP*kpad + 512 槽 padding\n"
    "    const int32_t uEnd  = uROWJ + (16 * 32 + 512) * 4;\n"
    "    //   最坏情形 alN = 8192（dcap = 4096）时本式 = 185 856 = v2523 的常数 ⇒ 永不越界。\n"
    "    if (uEnd > 183808) { return false; }\n"
)
rep(OLD_LAYOUT, NEW_LAYOUT, 1, "R1-layout")

rep(
    "    const int32_t uTMPL = uEnd;                    // 183808（32 B 对齐）\n"
    "    const int32_t uEndT = uTMPL + GRP * 32 * 4;    // 185856（kpad 最坏 32）\n"
    "    static_assert(uEndT <= 188 * 1024, \"v2052 tmpl UB budget violated\");\n",
    "    const int32_t uTMPL = uEnd;                    // 32 B 对齐\n"
    "    const int32_t uEndT = uTMPL + 16 * 32 * 4;     // kpad 最坏 32\n"
    "    if (uEndT > 188 * 1024) { return false; }      // 仅布局代数写错时兜底（语义安全的回退臂）\n",
    1, "R2-endt")

# ------------------------------------------------------- R3: d2b/ttb/mkb8 views
rep("    LocalTensor<float>   d2b (TPosition::VECCALC, uRAW,         4096);",
    "    LocalTensor<float>   d2b (TPosition::VECCALC, uRAW,         (uint32_t)dcap);",
    1, "R3-d2b")
rep("    LocalTensor<float>   ttb (TPosition::VECCALC, uRAW + 16384, 4096);",
    "    LocalTensor<float>   ttb (TPosition::VECCALC, uTTB,         (uint32_t)dcap);",
    1, "R4-ttb")
rep("    LocalTensor<uint8_t>  mkb8(TPosition::VECCALC, uMK, 512u);",
    "    LocalTensor<uint8_t>  mkb8(TPosition::VECCALC, uMK, 1024u);   // 8192 位 = 1024 B（uMK 物理容量）",
    1, "R5-mkb8")
rep("    LocalTensor<uint32_t> mkbu = mkb8.template ReinterpretCast<uint32_t>();\n",
    "    LocalTensor<uint32_t> mkbu = mkb8.template ReinterpretCast<uint32_t>();\n"
    "    //   ===== [v2546] 压实输出改落 `d2b`（`CompareScalar` 之后即死）⇒ 不必加宽 `tmp8` =====\n"
    "    LocalTensor<int32_t>  d2i  = d2b.template ReinterpretCast<int32_t>();\n",
    1, "R6-d2i")

# --------------------------------------------------------------- R7: T2 tier
rep("            for (int32_t b0 = 0; b0 < nbad; b0 += 4) {",
    "            for (int32_t b0 = 0; b0 < nbad; b0 += Wt2) {", 1, "R7a")
rep("                const int32_t  mm = (((nbad - b0) < 4) ? (nbad - b0) : 4);",
    "                const int32_t  mm = (((nbad - b0) < Wt2) ? (nbad - b0) : Wt2);", 1, "R7b")
rep("                float yA[4], yB[4];", "                float yA[8], yB[8];", 1, "R7c")
rep("                uint64_t sv[4];", "                uint64_t sv[8];", 1, "R7d")
rep("                    GatherMask(tmp8[t * 1024u], ixi, mkbu[(uint32_t)(t * 32)], true, 1024u,",
    "                    GatherMask(d2i[t * 1024u], ixi, mkbu[(uint32_t)(t * 32)], true, 1024u,",
    1, "R7e")
rep("                        Adds(rowJ[(uint32_t)(bad[b0 + t] * kpad)], tmp8[t * 1024u], (int32_t)0,",
    "                        Adds(rowJ[(uint32_t)(bad[b0 + t] * kpad)], d2i[t * 1024u], (int32_t)0,",
    2, "R7f-adds")

# --------------------------------------------------------------- R8: T4 tier
rep("            for (int32_t b0 = 0; b0 < nstill; b0 += 2) {",
    "            for (int32_t b0 = 0; b0 < nstill; b0 += Wt4) {", 1, "R8a")
rep("                const int32_t  mm = (((nstill - b0) < 2) ? (nstill - b0) : 2);",
    "                const int32_t  mm = (((nstill - b0) < Wt4) ? (nstill - b0) : Wt4);", 1, "R8b")
rep("                float yA[2], yB[2];", "                float yA[4], yB[4];", 1, "R8c")
rep("                uint64_t sv[2];", "                uint64_t sv[4];", 1, "R8d")
rep("                    GatherMask(tmp8[t * 2048u], ixi, mkbu[(uint32_t)(t * 64)], true, 2048u,",
    "                    GatherMask(d2i[t * 2048u], ixi, mkbu[(uint32_t)(t * 64)], true, 2048u,",
    1, "R8e")
rep("                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], tmp8[t * 2048u], (int32_t)0,",
    "                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], d2i[t * 2048u], (int32_t)0,",
    2, "R8f-adds")

# ------------------------------------------------------------------- finalize
assert "\r" not in src, "CR leaked in"
ctrl = [c for c in src if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, "control chars: %r" % ctrl
assert "\ufffd" not in src, "U+FFFD leaked in"

with open(KER, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)

with open(os.path.join("build", "c6forge_diff2546.txt"), "w",
          encoding="utf-8", newline="\n") as f:
    f.write("v2546-c6forge changes vs v2523-c4dbl (op_kernel/radius.cpp)\n")
    f.write("baseline lines=%d  patched lines=%d  delta=%+d\n\n"
            % (lines_before, src.count("\n"), src.count("\n") - lines_before))
    for tag, old, new in OUT:
        f.write("=" * 78 + "\n[%s]\n" % tag)
        f.write("--- BEFORE\n")
        for ln in old.rstrip("\n").split("\n"):
            f.write("  | " + ln + "\n")
        f.write("--- AFTER\n")
        for ln in new.rstrip("\n").split("\n"):
            f.write("  + " + ln + "\n")
        f.write("\n")

print("patched %d hunks" % len(OUT))
print("lines %d -> %d" % (lines_before, src.count("\n")))
print("bytes 349317 -> %d" % len(src.encode("utf-8")))
