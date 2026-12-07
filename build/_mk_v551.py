# -*- coding: utf-8 -*-
"""v551-segwide：seg 路的**载入路径**从"每块一次 DataCopyPad"改成"一条查询一次整块 DataCopyPad"。

血统 = ops/radius/v545-segvec2（KERNEL_MD5 = D3572838E065E3C99C24FD2BDCF05798，真机 8/8 Pass、三闸全绿、未发）。
**从 v545 复制，不从 v550 复制**（v550 已有 fp16 向量支这个变量，不能让本包叠两个变量）。

唯一变量 = 载入次数：
  基线：`RadiusScanQuery` 的向量三区最多调 4 次 `RadiusSegRange`，每次都要把自己覆盖的那些
        1024 点块各自 `DataCopyPad` 一遍 + 一轮 `SetFlag/WaitFlag<MTE2_V>`。
  本包：`n <= SEGV_WIDE_N` 时，在进入三区之前**只搬一次** `[0,n)` 到 `SEGV_OWIDE`，
        四段共用；块 nb 的起点用子张量视图 `vwide[nb*DD]` 平移（`LocalTensor<T> x = y[off]` 形态）。
  造表 / 三区语义 / `RadiusPut` / 标量路 / 其余向量臂：**一字不动**。
  fail-open：`n > SEGV_WIDE_N` 就原样退回逐块路，逐字节同基线。

可重放：`python -X utf8 -B build\\_mk_v551.py`（幂等：先删后整目录复制）。
打印 `KERNEL_MD5=` 与唯一变量的行号。
"""
import hashlib
import io
import os
import re
import shutil
import sys

SRC = os.path.join("ops", "radius", "v545-segvec2")
DST = os.path.join("ops", "radius", "v551-segwide")
HERE = os.path.dirname(os.path.abspath(__file__))

PROBE = (len(sys.argv) > 1 and sys.argv[1] == "count")


def once(s, a, b, tag):
    n = s.count(a)
    if n != 1:
        if PROBE:
            print("  [count=%d] %s" % (n, tag))
            return s
        # 失败时把锚点首行在文件里的"最近匹配"打出来，方便改锚点
        head = a.split("\n")[0]
        near = [ln for ln in s.split("\n") if head.strip() and head.strip()[:24] in ln]
        sys.stderr.write("锚点不唯一/不匹配: %s count=%d\n锚点首行: %r\n近似行(%d):\n" % (
            tag, n, head, len(near)))
        for ln in near[:6]:
            sys.stderr.write("   %r\n" % ln)
        raise SystemExit(2)
    if PROBE:
        print("  [count=1] %s" % tag)
        return s
    return s.replace(a, b)


if not PROBE:
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

K = os.path.join(DST, "op_kernel", "radius.cpp")
KS = os.path.join(SRC, "op_kernel", "radius.cpp")
SRC_MD5 = hashlib.md5(io.open(KS, "rb").read()).hexdigest().upper()
assert SRC_MD5 == "D3572838E065E3C99C24FD2BDCF05798", SRC_MD5
t = io.open(KS if PROBE else K, encoding="utf-8", newline="").read()

# ---------------- 1. UB 布局：新增整块原面 SEGV_OWIDE ----------------
t = once(t,
         "//         基线 v355 起就是这条纪律；空槽不花时间，只花地址空间。）\n",
         "//         基线 v355 起就是这条纪律；空槽不花时间，只花地址空间。）\n"
         "//   [v551-segwide] 再加一块**整块原面** `SEGV_OWIDE`（48 KB）：它是本路第一次把「按需分块」\n"
         "//     变成「整条数组一次搬完」的代价 ⇒ 峰值从 45 344 B 涨到 94 560 B（< 192 KB 硬件上限，\n"
         "//     但**不再满足**上面那条「< 64 KB」的自设预算；这是本包唯一的容量代价，已记入 NOTES §2.3）。\n",
         "UB 布局注释（v545 L184）")

t = once(t,
         "constexpr float SEGV_FAR = 1.0e30f;",
         "// [v551-segwide] 整块原面：`n <= SEGV_WIDE_N` 时一条查询只搬**一次** `[0,n)`，四段 `RadiusSegRange`\n"
         "//   共用它 ⇒ 省掉后三段各自的 DMA 描述符 + `SetFlag/WaitFlag` 往返（c2 那条 27.168 µs 的疑似固定开销）。\n"
         "//   两条上限同时成立才启用（fail-open：任一不成立就原样退回逐块路，逐字节同 v545）：\n"
         "//     ① UB：起点 45376 + (4096*3 + 8)*4 B = 94560 B < 192 KB（`ascend910b` 每 AIV 核 192 KB）\n"
         "//     ② 单次 `DataCopyPad` 的 blockLen：n*DD*4 ≤ 4096*3*4 = 49152 B < 65536 B\n"
         "//   取 SEGV_WIDE_N = 4096 ⇒ 块号 nb ∈ {0,1024,2048,3072} ⇒ 子张量视图 `vwide[nb*DD]` 的字节偏移\n"
         "//   (nb*DD*4 = 8192/12288 的整数倍) 恒落在 32 B 边界上。\n"
         "constexpr int32_t SEGV_WIDE_N = 4096;\n"
         "constexpr uint32_t SEGV_OWIDE = (uint32_t)((SEGV_OIX + SEGV_NB * 4 + 63u) & ~63u);   // 整块原面起点 (= 45376)\n"
         "constexpr float SEGV_FAR = 1.0e30f;",
         "SEGV_FAR 定义（v545 L201）")

# ---------------- 2. RadiusSegRange：多两个形参 ----------------
t = once(t,
         "                                      LocalTensor<int32_t> sl, LocalTensor<uint8_t> mk) {\n",
         "                                      LocalTensor<int32_t> sl, LocalTensor<uint8_t> mk,\n"
         "                                      LocalTensor<float> wide, bool wideLoaded) {\n"
         "    // [v551-segwide] `wideLoaded == true` ⇒ 调用方已经把 `[0,n)` 整块搬进 `wide`，块 nb 的起点是\n"
         "    //   `wide[nb*DD]`；本函数**一次 DMA 都不做**。`false` ⇒ 保持 v545 的逐块载入，逐字节不变。\n",
         "RadiusSegRange 形参表（v545 L277）")

# ---------------- 3. RadiusSegRange：载入改成两条路 ----------------
A_DMA = (
    "        // ---- ① 连续整块载入（blockCount=1 ⇒ 不存在\"每点补 32 B\"的落点问题）----\n"
    "        DataCopyExtParams cpp;\n"
    "        cpp.blockCount = 1u;\n"
    "        cpp.blockLen = (uint32_t)(valid * DD) * 4u;   // 字节；非 32 B 倍数只补尾部，我们不读\n"
    "        cpp.srcStride = 0u; cpp.dstStride = 0u; cpp.rsv = 0u;\n"
    "        DataCopyPad(raw, gx[(uint32_t)(nb * DD)], cpp, ppp);\n"
    "        SetFlag<HardEvent::MTE2_V>(0);\n"
    "        WaitFlag<HardEvent::MTE2_V>(0);\n"
)
B_DMA = (
    "        // ---- ① 取数：整块路线下 `src` 就是 `wide[nb*DD]`（调用方已一次搬完，这里一次 DMA 都不做）----\n"
    "        //   `LocalTensor<T> x = y[off]` 是子张量视图（非元素），形态同 v110/v113/v133 真机 8/8 用过的写法。\n"
    "        LocalTensor<float> src = (wideLoaded ? wide[(uint32_t)(nb * DD)] : raw);\n"
    "        if (!wideLoaded) {\n"
    "            // ---- 连续整块载入（blockCount=1 ⇒ 不存在\"每点补 32 B\"的落点问题）----\n"
    "            DataCopyExtParams cpp;\n"
    "            cpp.blockCount = 1u;\n"
    "            cpp.blockLen = (uint32_t)(valid * DD) * 4u;   // 字节；非 32 B 倍数只补尾部，我们不读\n"
    "            cpp.srcStride = 0u; cpp.dstStride = 0u; cpp.rsv = 0u;\n"
    "            DataCopyPad(raw, gx[(uint32_t)(nb * DD)], cpp, ppp);\n"
    "            SetFlag<HardEvent::MTE2_V>(0);\n"
    "            WaitFlag<HardEvent::MTE2_V>(0);\n"
    "        }\n"
)
t = once(t, A_DMA, B_DMA, "RadiusSegRange 载入块（v545 L292-299）")

# ---------------- 4. RadiusSegRange：三个 Gather 的源改成 src ----------------
A_GA = (
    "        Duplicate(c1, SEGV_FAR, (uint32_t)SEGV_NB);\n"
    "        if (DD == 3) { Duplicate(c2, SEGV_FAR, (uint32_t)SEGV_NB); }\n"
    "        PipeBarrier<PIPE_V>();\n"
    "        Gather(c0, raw, ix, 0u, nvu);\n"
    "        Gather(c1, raw, ix, 4u, nvu);\n"
    "        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }\n"
)
B_GA = A_GA.replace("Gather(c0, raw,", "Gather(c0, src,").replace(
    "Gather(c1, raw,", "Gather(c1, src,").replace("Gather(c2, raw,", "Gather(c2, src,")
t = once(t, A_GA, B_GA, "拆通道 3 个 Gather（v545 L305-309）")

# ---------------- 5. 调用方：进三区之前搬一次整块 + 四段共用 ----------------
A_R1 = "            // ---- 区域 1：数本批命中 c（只数不写，截到 k+1）----\n"
B_R1 = (
    "            // ---- [v551-segwide] 整块载入：一条查询只搬一次 `[0,n)`，下面的四段共用 ----\n"
    "            //   门（fail-open）：n > SEGV_WIDE_N 时 wide=false ⇒ 四段各自按 v545 的逐块 DMA 走。\n"
    "            //   位置在造表之后、区域 1 之前：与 v545 的\"每段自己搬\"相比，搬运次数 4 → 1，\n"
    "            //   而造表 / 三区的控制流、判据、写回顺序一个字都没动。\n"
    "            const bool wide = (n > 0) && (n <= (int64_t)SEGV_WIDE_N);\n"
    "            LocalTensor<float> vwide(TPosition::VECCALC, SEGV_OWIDE, (uint32_t)(SEGV_WIDE_N * 3 + 8));\n"
    "            if (wide) {\n"
    "                GlobalTensor<float> gxw;\n"
    "                gxw.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(xbase), (uint32_t)(n * DD));\n"
    "                DataCopyPadExtParams<float> pppw;\n"
    "                pppw.isPad = false; pppw.leftPadding = 0u; pppw.rightPadding = 0u; pppw.paddingValue = 0.0f;\n"
    "                DataCopyExtParams cpw;\n"
    "                cpw.blockCount = 1u;\n"
    "                cpw.blockLen = (uint32_t)(n * DD) * 4u;   // ≤ 4096*3*4 = 49152 B < 65536\n"
    "                cpw.srcStride = 0u; cpw.dstStride = 0u; cpw.rsv = 0u;\n"
    "                DataCopyPad(vwide, gxw[0], cpw, pppw);\n"
    "                SetFlag<HardEvent::MTE2_V>(0);\n"
    "                WaitFlag<HardEvent::MTE2_V>(0);\n"
    "            }\n"
    "            // ---- 区域 1：数本批命中 c（只数不写，截到 k+1）----\n"
)
t = once(t, A_R1, B_R1, "区域 1 头（v545 L409）")

for tag, head in [
        ("区域 1 调用", "            RadiusSegRange<DD>(xbase, xb, xbe, n, i, y0, y1, y2, r2, ignSame, false, k + 1,\n"
                       "                               0, o0, o1, a0, b0, a1, b1, c,\n"
                       "                               vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n"),
        ("区域 2 调用", "                RadiusSegRange<DD>(xbase, 0, n, n, i, y0, y1, y2, r2, ignSame, true, ch,\n"
                       "                                   slot, o0, o1, a0, b0, a1, b1, cntv,\n"
                       "                                   vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n"),
        ("区域 3 尾-后半", "                RadiusSegRange<DD>(xbase, xbe, n, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
                          "                                   slot, o0, o1, a0, b0, a1, b1, cntv,\n"
                          "                                   vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n"),
        ("区域 3 尾-前半", "                    RadiusSegRange<DD>(xbase, 0, xb, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
                          "                                       slot, o0, o1, a0, b0, a1, b1, cntv,\n"
                          "                                       vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n")]:
    t = once(t, head, head.replace("vsl, vmk);", "vsl, vmk, vwide, wide);"), tag)

if PROBE:
    print("PROBE 结束（未写盘）")
    raise SystemExit(0)

io.open(K, "w", encoding="utf-8", newline="").write(t)

# ---------------- 6. 自校验 + NOTES 行号回填 ----------------
md5 = hashlib.md5(io.open(K, "rb").read()).hexdigest().upper()
raw = io.open(K, "rb").read()
nl = t.count("\n") + (0 if t.endswith("\n") else 1)


def lineno(pat):
    for i, ln in enumerate(t.split("\n"), 1):
        if pat in ln:
            return i
    raise SystemExit("找不到行: %s" % pat)


LN = dict(
    OWIDE=lineno("constexpr uint32_t SEGV_OWIDE"),
    WIDEN=lineno("constexpr int32_t SEGV_WIDE_N"),
    SEGRANGE=lineno("LocalTensor<float> wide, bool wideLoaded) {"),
    BRANCH=lineno("LocalTensor<float> src = (wideLoaded ?"),
    GATHER=lineno("Gather(c0, src, ix, 0u, nvu);"),
    LOAD=lineno("const bool wide = (n > 0)"),
    WBUF=lineno("LocalTensor<float> vwide(TPosition::VECCALC"),
    WCP=lineno("cpw.blockLen = (uint32_t)(n * DD) * 4u;"),
)

# 结构性断言：唯一变量必须"只多一处搬运"，其余计数与基线一致
base = io.open(KS, encoding="utf-8", newline="").read()
assert t.count("SEGV_WIDE_N") >= 3
assert t.count("Gather(c0, src,") == 1, "Gather 改写漏了"
assert t.count("Gather(c0, raw,") == base.count("Gather(c0, raw,") - 1, "Gather 改写多了"
assert t.count("vwide, wide);") == 4, t.count("vwide, wide);")
# 唯一变量：搬运次数 4→1 ⇒ `DataCopyPad` 调用点多 1 处（整块那条），其余原语计数一个不动
assert t.count("DataCopyPad(") == base.count("DataCopyPad(") + 1, (
    t.count("DataCopyPad("), base.count("DataCopyPad("))
for key in ("Duplicate(", "GatherMask(", "CompareScalar(", "RadiusPut(", "Mul(", "Adds(", "Add("):
    assert t.count(key) == base.count(key), (key, t.count(key), base.count(key))

NOTE = io.open(os.path.join(HERE, "_notes_v551.md"), encoding="utf-8").read()
NOTE = NOTE.replace("__MD5__", md5)
NOTE = NOTE.replace("__BYTES__", str(len(raw)))
NOTE = NOTE.replace("__NLINES__", str(nl))
for k in LN:
    NOTE = NOTE.replace("__L%s__" % k, str(LN[k]))
assert not re.search(r"(?<![0-9a-fA-F])[0-9a-fA-F]{24}(?![0-9a-fA-F])", NOTE), \
    "NOTES 里出现独立的 24 位十六进制 sid（会污染台账）"
assert "__" not in NOTE.replace("__gm__", ""), [x for x in NOTE.split() if x.startswith("__")][:4]
io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(NOTE)

print("KERNEL_MD5=%s" % md5)
print("KERNEL  %d B / %d lines" % (len(raw), nl))
print("NOTES   %d B" % len(NOTE.encode("utf-8")))
print("DST = %s" % DST)
print("LINENO  " + " ".join("%s=%d" % (k, v) for k, v in LN.items()))
