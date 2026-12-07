# -*- coding: utf-8 -*-
"""[segfix] 从 devlab 孪生 `build/devlab/wr/_pkg543` 的**干净 UTF-8** 内核恢复
`ops/radius/v543-segvec/op_kernel/radius.cpp`，并重新打上两处修改：

  A. `#ifdef RADIUS_HAVE_VEC` 门（让 _suite_seg 能编出 A=标量三区 / B=向量三区）
  B. [segfix] 平面载入换成 `blockCount=1` 连续整块 + `Gather` 字节偏移拆通道，
     命中压实直接用字节偏移表（v511 真机证明的形态）。

背景：v543 的内核文件在 13:0x 被一次 PS 5.1 `Get-Content -Raw | Set-Content` 的
GBK 往返写坏（非 UTF-8 且行尾被吞），内容不可逆 ⇒ 用孪生做基线重建。
只写 `ops/radius/v543-segvec/op_kernel/radius.cpp` 一个文件（属允许改动区）。
"""
import io
import re
import sys

SRC = r"build/devlab/wr/_pkg543/op_kernel/radius.cpp"
DST = r"ops/radius/v543-segvec/op_kernel/radius.cpp"

s = io.open(SRC, encoding="utf-8", newline="").read().replace("\r\n", "\n")
orig_len = len(s)
log = []


def sub(old, new, tag, count=1):
    global s
    n = s.count(old)
    assert n == count, "%s: expect %d hit(s), got %d" % (tag, count, n)
    s = s.replace(old, new)
    log.append("%-28s %d hit(s)" % (tag, n))


# ---------------------------------------------------------------- A. #ifdef 门
OLD_A = (
    "        const bool vecOK = vecSeg && (!FP16) && (k > 0) && (r2 >= 0.0f) &&\n"
    "                           (SEGV_NB == 1024);\n"
)
NEW_A = (
    "// [2026-11-22 · segfix] 向量支挂在 RADIUS_HAVE_VEC 下，与全包其余向量臂同一开关，\n"
    "//   这样 build/_suite_seg.py 才能按\"定义 / 不定义\"编出 A（标量三区）与 B（向量三区）\n"
    "//   两列做逐字节对拍。真机构建恒定义该宏 ⇒ 运行时行为零变化。\n"
    "#ifdef RADIUS_HAVE_VEC\n" + OLD_A
)
sub(OLD_A, NEW_A, "A1 ifdef-open")

OLD_A2 = "            cnt = cntv;\n        } else if (v313) {\n"
NEW_A2 = "            cnt = cntv;\n        } else\n#endif\n        if (v313) {\n"
sub(OLD_A2, NEW_A2, "A2 ifdef-close")

# ------------------------------------------------------- B1. UB 布局（常量块）
hdr1 = "// ================= [v543-segvec] seg "
i0 = s.index(hdr1)
i1 = s.index("constexpr int32_t SEGV_NB = 1024;", i0)
NEW_HDR = (
    "// ================= [v543-segvec] seg 路向量扫描的 UB 布局与块宽 =================\n"
    "// 只被 `RadiusSegRange` / `RadiusScanQuery` 的向量支使用；`!seg` 路与 fp16 完全不碰这些偏移。\n"
    "//\n"
    "// [segfix 2026-11-22] **平面载入换了形态**，原因见 `RadiusSegRange` 头注释：\n"
    "//   旧形态 `DataCopyPad(blockCount=nvu, blockLen=4, srcStride=(DD-1)*4, dstStride=0)` 在真机上\n"
    "//   会把**每个 4 B 块补满一个 32 B DataBlock**（【原文】DataCopyPad_GMToUB.html 功能说明：\n"
    "//   blockLen 非 32 B 整数倍的块一律补到 32 B）⇒ \"每点 4 B 紧密排列\"这个前提是假的\n"
    "//   （点 k 实际落在 UB 元素 8k 处），恒等下标表与 `al=nvu` 全部对不上。\n"
    "//   现改成 **blockCount=1 的连续整块载入 + `Gather` 按字节偏移拆通道**：UB 侧紧密排列，\n"
    "//   真机与本地 shim 语义一致（官方同题 kernel 的 `copyParamsX{1, nb*4, 0, 0}` 就是这个形态）。\n"
    "// 容量：7 个 NBV 面 + NBV/8 掩码（补到 28992）+ 1 个交错原面 NBV*3 + 1 张字节偏移表 NBV\n"
    "//       = 28992 + 12288 + 4096 = 45376 B（< 64 KB）。\n"
)
s = s[:i0] + NEW_HDR + s[i1:]
log.append("%-28s replaced %d B" % ("B1 layout-header", i1 - i0))

OLD_B1 = "constexpr uint32_t SEGV_MKB = (uint32_t)(SEGV_NB / 8 + 128);"
k = s.index(OLD_B1)
ke = s.index("\n", k)
NEW_B1 = (
    s[k:ke]
    + "\n"
    "// [segfix] 原\"恒等下标表\"槽位 SEGV_OJF 现**空置**（不再需要第二张表：`GatherMask`\n"
    "//   直接吃字节偏移表 `ix`，取出时除 `DD*4` 还原块内下标 —— v511 L1269 的同形做法）。\n"
    "constexpr uint32_t SEGV_ORAW = (uint32_t)((SEGV_OMK + SEGV_MKB + 63u) & ~63u);   // 交错原面起点 (= 28992)\n"
    "constexpr uint32_t SEGV_OIX = (uint32_t)(SEGV_ORAW + SEGV_NB * 3 * 4);           // 字节偏移表起点 (= 41280)\n"
)
s = s[:k] + NEW_B1 + s[ke:]
log.append("%-28s +3 lines" % "B1b new offsets")

# ------------------------------------------- B2. RadiusSegRange：函数头注释与签名
hdr2 = s.index(hdr1, i0 + len(NEW_HDR))
fdecl = "template <int DD>\n__aicore__ inline void RadiusSegRange("
i2 = s.index(fdecl, hdr2)
NEW_HDR2 = (
    "// ================= [v543-segvec] seg 三区扫描的向量块循环 =================\n"
    "// 调用方已用 `vecOK` 门控（fp32 + v313 + k>0 + n>0 + 预算够），本函数不再判平台。\n"
    "//   emit == false：**只数**命中数（截到 cap），不写 GM —— 区域 1「数本批命中 c」用它，\n"
    "//                  cap 传 k+1 就够：`ch = min(c,k)` 只需要\"到没到 k\"这一个比特。\n"
    "//   emit == true ：按**严格升序**把命中写进 [slot+cnt, slot+cap)，攒满 cap 即停。\n"
    "//\n"
    "// [segfix 2026-11-22] 取数 / 压实形态整体换成 v511 `RadiusGridScan` 的**真机证明版**：\n"
    "//   ① 载入：`DataCopyPad` 用 **blockCount=1、blockLen=valid*DD*4** 的连续整块\n"
    "//      （官方同题 kernel L97-99 的 `copyParamsX{1, nb*4, 0, 0}` 同形）。**不能**用\n"
    "//      `blockCount=nvu, blockLen=4` 的\"每点一块\"形态：真机把每个非 32 B 块补满一个\n"
    "//      DataBlock ⇒ 点 k 落在 UB 元素 8k，与\"紧密排列\"冲突（v543 真机 332 µs / fills 282→256 的病根）。\n"
    "//   ② 拆通道：`Gather(c, raw, ix, base, nvu)`，`ix[t] = t*DD*4`（**字节**域，base 也是字节 0/4/8）\n"
    "//      —— v511 L1121-1123 逐字同形，真机 8/8 Pass。\n"
    "//   ③ 命中压实：`GatherMask(sl, ix.ReinterpretCast<int32_t>(), mk, true, nvu, ...)` 直接吃\n"
    "//      **字节偏移表**（v511 L1269\"一张表顶两张\"），取出时 `/ (DD*4)` 还原块内下标 ——\n"
    "//      表项恒为 `DD*4` 的整数倍 ⇒ 整除精确，除数是模板常量 ⇒ 折成乘-移位。\n"
    "//   尾部残块的掩码位不投毒：`maskCount = nvu` 把 [nvu, al) 的位**整段排除**\n"
    "//   （与官方同题 kernel 同形态），所以 `selv` 恒 <= nvu，`sl` 里不会出现块外下标。\n"
    "//\n"
)
s = s[:hdr2] + NEW_HDR2 + s[i2:]
log.append("%-28s replaced %d B" % ("B2 segrange-header", i2 - hdr2))

sub(
    "                                      LocalTensor<float> tt, LocalTensor<int32_t> jf,\n",
    "                                      LocalTensor<float> tt, LocalTensor<float> raw,\n"
    "                                      LocalTensor<uint32_t> ix,\n",
    "B2b signature",
)

# --------------------------------------- B3. RadiusSegRange：载入 + 拆通道 + 压实
OLD_LOAD = (
    "        DataCopyExtParams cpp;\n"
    "        cpp.blockCount = (uint16_t)nvu; cpp.blockLen = 4u;\n"
    "        cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;\n"
    "        DataCopyPad(c0, gx[(uint32_t)(nb * DD) + 0u], cpp, ppp);\n"
    "        DataCopyPad(c1, gx[(uint32_t)(nb * DD) + 1u], cpp, ppp);\n"
    "        if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(nb * DD) + 2u], cpp, ppp); }\n"
    "        SetFlag<HardEvent::MTE2_V>(0);\n"
    "        WaitFlag<HardEvent::MTE2_V>(0);\n"
)
NEW_LOAD = (
    "        // ---- ① 连续整块载入（blockCount=1 ⇒ 不存在\"每点补 32 B\"的落点问题）----\n"
    "        DataCopyExtParams cpp;\n"
    "        cpp.blockCount = 1u;\n"
    "        cpp.blockLen = (uint32_t)(valid * DD) * 4u;   // 字节；非 32 B 倍数只补尾部，我们不读\n"
    "        cpp.srcStride = 0u; cpp.dstStride = 0u; cpp.rsv = 0u;\n"
    "        DataCopyPad(raw, gx[(uint32_t)(nb * DD)], cpp, ppp);\n"
    "        SetFlag<HardEvent::MTE2_V>(0);\n"
    "        WaitFlag<HardEvent::MTE2_V>(0);\n"
    "        // ---- ② 按字节偏移表拆出 DD 个通道面（紧密排列：1 点 = 1 个 float）----\n"
    "        Gather(c0, raw, ix, 0u, nvu);\n"
    "        Gather(c1, raw, ix, 4u, nvu);\n"
    "        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }\n"
    "        PipeBarrier<PIPE_V>();     // Gather 写通道面 -> Adds/Mul 读通道面\n"
)
sub(OLD_LOAD, NEW_LOAD, "B3a load+gather")

sub(
    "        GatherMask(sl, jf, mk.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);\n",
    "        GatherMask(sl, ix.ReinterpretCast<int32_t>(), mk.ReinterpretCast<uint32_t>(), true, nvu,\n"
    "                   {1, 1, 0, 0}, selv);\n",
    "B3b gathermask",
)

sub(
    "            const int64_t g = nb + (int64_t)sl.GetValue((uint32_t)r);\n",
    "            // sl 里是命中点的**字节偏移** ⇒ 除 `DD*4` 得块内下标（表项恒为 DD*4 的倍数）\n"
    "            const int64_t g = nb + (int64_t)sl.GetValue((uint32_t)r) / (int64_t)(DD * 4);\n",
    "B3c index-decode",
)

# ------------------------------------- B4. RadiusScanQuery：建表（字节偏移表）
sub(
    "            LocalTensor<int32_t> vjf(TPosition::VECCALC, SEGV_OJF, (uint32_t)SEGV_NB);\n",
    "            LocalTensor<float> vraw(TPosition::VECCALC, SEGV_ORAW, (uint32_t)(SEGV_NB * 3));\n"
    "            LocalTensor<uint32_t> vix(TPosition::VECCALC, SEGV_OIX, (uint32_t)SEGV_NB);\n"
    "            LocalTensor<int64_t> vix64(TPosition::VECCALC, SEGV_OIX, (uint32_t)(SEGV_NB / 2));\n",
    "B4a tensors",
)

OLD_TAB = (
    "            const int64_t jt = (((n < (int64_t)SEGV_NB) ? n : (int64_t)SEGV_NB) + 63) & ~(int64_t)63;\n"
    "            for (int64_t t = 0; t < jt; ++t) { vjf.SetValue((uint32_t)t, (int32_t)t); }\n"
    "            PipeBarrier<PIPE_ALL>();\n"
)
NEW_TAB = (
    "            // ---- 字节偏移表 ix[t] = t*DD*4（块内下标；`Gather` 与 `GatherMask` 共用一张）----\n"
    "            //   形态逐字抄 v511 L1119-1128（真机 8/8 Pass）：int64 视图**两项一次**写，\n"
    "            //   UB 小端 ⇒ 低 32 位 = 项 2k、高 32 = 项 2k+1 ⇒ 标量写次数 = ntab/2。\n"
    "            //   表与块号 nb 无关（Gather 的偏移是相对 raw 的）⇒ 一条查询建一次，四段共用。\n"
    "            const int64_t ntab = ((n < (int64_t)SEGV_NB) ? n : (int64_t)SEGV_NB);\n"
    "            {\n"
    "                const uint32_t st = (uint32_t)(DD * 4);\n"
    "                int64_t e = 0;\n"
    "                for (; e + 1 < ntab; e += 2) {\n"
    "                    const uint64_t l0 = (uint64_t)((uint32_t)e * st);\n"
    "                    const uint64_t l1 = (uint64_t)((uint32_t)(e + 1) * st);\n"
    "                    vix64.SetValue((uint32_t)(e >> 1), (int64_t)((l1 << 32) | l0));\n"
    "                }\n"
    "                if (e < ntab) { vix.SetValue((uint32_t)e, (uint32_t)e * st); }\n"
    "                PipeBarrier<PIPE_ALL>();\n"
    "            }\n"
)
sub(OLD_TAB, NEW_TAB, "B4b ix-build")

sub("vtt, vjf, vsl, vmk", "vtt, vraw, vix, vsl, vmk", "B4c call sites", count=4)

assert "vjf" not in s, "leftover vjf"
assert "LocalTensor<int32_t> jf" not in s, "leftover jf param"

# ---- [segfix 2026-11-22] 消毒：孪生是 WR511 仪器版，判题包的 tiling 里没有 `diag` ----
#   `_pkg543` 的 host+tiling 都带 `diag`（13 个成员），而判题包的 `radius_tiling.h`
#   （= 判题通过的 v511 那份，md5 1036A150…）只有 12 个成员、**没有 diag** ⇒
#   `args_.diag = td.diag;` 与 `if ((td_.diag & 4u) != 0u)` 两处是 bisheng 的
#   "no member named 'diag'" = 第 219 炮 Compile Error 的真因。
#   恢复脚本若不消毒，下一次应急恢复会**原样再犯**。这里在落盘前先跑同一套剥离
#   （逻辑与 `build\_segstrip511.py` 逐条一致，但不依赖它存在）。
STRIP = [
    ("    uint32_t diag;    // [WR511] 写端诊断位图：0 = 正常；bit0 跳命中写，bit1 跳空槽填充\n", ""),
    ("                if ((a.diag & 32768u) != 0u) { continue; }   // [WR511] bit15：只量 ALU+比较\n", ""),
    ("                if ((a.diag & 1u) == 0u && !(a.ignSame && g == qbase + q)) {   // [WR511] bit0\n",
     "                if (!(a.ignSame && g == qbase + q)) {\n"),
    ("            for (int64_t c = ((a.diag & 2u) != 0u) ? kk : cs; c < kk; ++c) {   // [WR511] bit1\n",
     "            for (int64_t c = cs; c < kk; ++c) {\n"),
    ("                if ((a.diag & 1u) == 0u && !(a.ignSame && jv == i)) {   // [WR511] bit0\n",
     "                if (!(a.ignSame && jv == i)) {\n"),
    ("            for (int64_t c = ((a.diag & 2u) != 0u) ? kk : cntq; c < kk; ++c) {   // [WR511] bit1\n",
     "            for (int64_t c = cntq; c < kk; ++c) {\n"),
    ("    if ((a.diag & 65536u) != 0u) { a.o0[0] = -888888LL; return; }   // [WR511] bit16 MARKER\n", ""),
    ("        args_.diag = td.diag;   // [WR511]\n", "        args_.diag = 0u;   // [segfix] 判题包 tiling 无 diag\n"),
]
for old, new in STRIP:
    if s.count(old) == 1:
        s = s.replace(old, new, 1)
    elif s.count(old) > 1:
        raise SystemExit("STRIP: 非唯一命中 (%d): %s" % (s.count(old), old.split("\n")[0][:70]))
# tiling 读取点（两处，可能带不同缩进 ⇒ 用正则清掉）
s = re.sub(r"[ \t]*if \(\(td_?\.diag & \d+u\) != 0u\) \{\s*return;\s*\}\n", "", s)
# 剩下的 `args_.diag = td.diag` 若还在（上面 STRIP 没匹配到缩进差异）一并清掉
s = re.sub(r"args_\.diag = td\.diag;", "args_.diag = 0u;", s)
assert "td.diag" not in s, "消毒失败：仍有 td.diag"
assert "td_.diag" not in s, "消毒失败：仍有 td_.diag"
print("SANITIZE: td.diag=0 td_.diag=0 diag=%d Wr511=%d"
      % (len(re.findall(r"\bdiag\b", s)), len(re.findall(r"Wr511", s))))

io.open(DST, "w", encoding="utf-8", newline="\n").write(s)
print("\n".join(log))
print("SRC %d B -> DST %d B (%d lines)" % (orig_len, len(s), s.count("\n") + 1))
print("RESULT: RESTORED+SEGFIX OK")
sys.exit(0)
