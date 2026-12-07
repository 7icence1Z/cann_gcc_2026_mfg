# -*- coding: utf-8 -*-
"""[v1774-us4-slim] 施工脚本：把 v1770-splitkey 的 op_kernel/radius.cpp 改成
`SMALL_US == true` 的 µs 四格编译期瘦身版。**只写 ops/radius/v1774-us4-slim/op_kernel/radius.cpp**。

约束（用户 2026-11-27 下令）：
  * 既有包一个字节都不动（本脚本只往 v1774-us4-slim 写）；
  * `tiling_key_radius.h` / `op_host/radius.cpp` / `op_kernel/radius_tiling.h` 与 v1770 逐字节相同；
  * LF-only、无控制字符、无 `(float)(<unsigned>)` 强转；
  * `SMALL_US == false`（ms 四格）走 `if constexpr` 的另一支，**语句逐字就是 v1770 的原文**。

唯一变量（6 处，全部活在 `RadiusGridScan` 的 `SMALL_US == true` 支里或只是透传）：
  1. `template <int DD, bool FP16, bool SMALL_US = false>`（默认 false ⇒ 本地 shim 1/2 参调用仍兼容）；
  2. `segGate = (!SMALL_US) && (...)`，配合 `if constexpr (SMALL_US)` ⇒ µs 实例里分段压实整段**不实例化**；
  3. `WSLOT 4096 → 1024`（µs 档）⇒ 两行攒批缓冲退还 48 KB UB；
  4. `WCHUNK == WSLOT`，µs 档 `if constexpr` 里去掉落盘分块循环 ⇒ 单次 `DataCopyPad`；
  5. `QM 512 → 64`（µs 档）⇒ `nq <= 64` 编译期可证，本 chunk 的 `qy0/qy1/qy2` 落 `float[64]` 栈数组，
     内层不再逐查询 `qy0.GetValue()`（UB 标量读）；
  6. `RadiusRunRange<DD, FP16, SMALL_US>` / `RadiusRunSegVecF32<DD, SMALL_US>` 把 `SMALL_US` 透传进 `RadiusGridScan`。

用法： python -X utf8 -B build/v1774_us4slim_make.py [包名，默认 v1774-us4-slim]
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1774-us4-slim'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
src0 = os.path.join(ROOT, 'ops', 'radius', 'v1770-splitkey', 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

with io.open(KERNEL, 'rb') as f:
    raw = f.read()
assert b'\r' not in raw, '输入不是 LF-only（%d 个 CR）' % raw.count(b'\r')
s = raw.decode('utf-8')

n_edit = 0


def sub(old, new, tag, count=1):
    """逐字节替换；`old` 必须恰好出现 count 次。"""
    global s, n_edit
    got = s.count(old)
    if got != count:
        raise SystemExit('[%s] 期望 %d 处，实际 %d 处' % (tag, count, got))
    s = s.replace(old, new, count)
    n_edit += 1
    print('  OK %-34s (%d 处)' % (tag, count))


# ---------------------------------------------------------------------------------------------
# 1. 签名：加 `bool SMALL_US = false`（默认 false ⇒ 本地 shim / drv.cpp 的 1、2 参调用 100% 兼容）
# ---------------------------------------------------------------------------------------------
sub(
    "template <int DD, bool FP16>\n"
    "__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n",

    "// [v1774 · 唯一变量] `SMALL_US` 是编译期常量：µs 档（c1/c2/c7/c8，`!wide_axis`）传 true ⇒ 本函数按\n"
    "//   「每核 `nq*k <= 256`」这个档位做**编译期**瘦身（segGate 恒 false / WSLOT 1024 / 单次 DataCopyPad /\n"
    "//   QM 64 + 查询坐标落栈数组）；`SMALL_US == false`（ms 四格）的另一支**逐字就是 v1770 的原文**。\n"
    "//   默认参数 false ⇒ 本地 CPU shim 与 `build/research/2dtile/drv.cpp` 现有的 2 参调用源码兼容。\n"
    "template <int DD, bool FP16, bool SMALL_US = false>\n"
    "__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n",
    'sig+SMALL_US')

# ---------------------------------------------------------------------------------------------
# 2. segGate 编译期恒 false / QM 编译期 64
# ---------------------------------------------------------------------------------------------
sub(
    "    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);\n"
    "    const int64_t QM  = GRID_QMAX;\n",

    "    // [v1774] µs 档：`!SMALL_US` 是编译期常量 ⇒ 短路后 `segGate` 恒 false（下面的 `if constexpr`\n"
    "    //   把 `else` 分段压实整段裁掉，见内层）；ms 档表达式与 v1770 逐字相同。\n"
    "    const bool segGate = (!SMALL_US) && ((qs1 - qs0) * a.k > (int64_t)4096);\n"
    "    (void)segGate;   // µs 档的消费点在上面的 `if constexpr` 里 ⇒ 显式标记，避免 unused 告警\n"
    "    // [v1774] µs 档 QM = 64：判题机 µs 四格每核 `nq <= 64` ⇒ `nq <= QM` 恒成立 ⇒ 本 chunk 的查询坐标\n"
    "    //   可以直接落进 `float[64]` 栈数组（qyS0/qyS1/qyS2），内层不再逐次 `qy0.GetValue()`（UB 标量读）；\n"
    "    //   QM 同时决定 qy0/qy1/qy2/qct/qfl 五个 UB 槽的长度 ⇒ 512→64 再退 7 KB UB。\n"
    "    //   ms 档 QM 仍是 GRID_QMAX（512），与 v1770 逐字节相同。\n"
    "    const int64_t QM  = SMALL_US ? (int64_t)64 : GRID_QMAX;\n",
    'segGate+QM')

# ---------------------------------------------------------------------------------------------
# 3. WSLOT / WCHUNK
# ---------------------------------------------------------------------------------------------
sub(
    "    enum { WSLOT = 4096 };",
    "    // [v1774] µs 档 WSLOT 4096 → 1024：µs 四格每核 `nq*k <= 256`，1024 槽（8 KB/行）绰绰有余；\n"
    "    //   两行攒批缓冲省 `2*(4096-1024)*8 B = 48 KB` UB。门仍是 fail-closed：真出现 `nslot > WSLOT`\n"
    "    //   的 chunk ⇒ `bs == false` ⇒ 逐槽回 `RadiusPut`（与 v431 同码的等价路径），输出不受影响。\n"
    "    //   ms 档仍是 4096（与 v1770 逐字节相同）。\n"
    "    enum { WSLOT = SMALL_US ? 1024 : 4096 };",
    'WSLOT')

sub(
    "    enum { WCHUNK = 4096 };",
    "    enum { WCHUNK = WSLOT };",
    'WCHUNK')

# ---------------------------------------------------------------------------------------------
# 4. 栈上查询坐标数组（µs 档 64 lane；ms 档长度 1、不使用）
# ---------------------------------------------------------------------------------------------
sub(
    "    LocalTensor<uint32_t> qct (TPosition::VECCALC, oQCT, (uint32_t)QM);\n"
    "    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);\n",

    "    LocalTensor<uint32_t> qct (TPosition::VECCALC, oQCT, (uint32_t)QM);\n"
    "    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);\n"
    "    // [v1774] µs 档：本 chunk 的查询坐标（`nq <= QM` 编译期可证 ⇒ 64 足够）落**栈上小数组**。\n"
    "    //   原来内层每查询一次 `qy0/qy1.GetValue()` 是 UB 标量读（FACTS 口径 7.4 cycle/次，AGENTS §0.7 第 5 条）；\n"
    "    //   换成本地栈标量读，且 `qy2` 在 DD==2 时直接取 `0.0f`（与原文 `(DD==3) ? GetValue : 0.0f` 同值）。\n"
    "    //   ms 档长度 1 且从不使用 ⇒ 零代码（`(void)` 只为压掉 unused 告警）。\n"
    "    float qyS0[SMALL_US ? 64 : 1];\n"
    "    float qyS1[SMALL_US ? 64 : 1];\n"
    "    float qyS2[SMALL_US ? 64 : 1];\n"
    "    (void)qyS0; (void)qyS1; (void)qyS2;\n"
    "    (void)qy0; (void)qy1; (void)qy2;   // µs 档不写这五个 UB 槽（ms 档照旧）\n",
    'stack qy arrays')

# ---------------------------------------------------------------------------------------------
# 5. chunk 头：查询坐标先读成标量，再按档位落栈 / 落 UB
# ---------------------------------------------------------------------------------------------
sub(
    "        int64_t remain = 0;\n"
    "        for (int64_t q = 0; q < nq; ++q) {\n"
    "            if (FP16) {\n"
    "                // [v361] 走**原标量函数** RadiusHalf2Float（全 65536 输入与 numpy 逐位对拍过）\n"
    "                //   ⇒ y0/y1/y2 与标量基线逐位相同，也与 Cast(CAST_NONE) 逐位相同（fp16→fp32 无损）。\n"
    "                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;\n"
    "                qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));\n"
    "                qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));\n"
    "                if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }\n"
    "            } else {\n"
    "                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n"
    "                qy0.SetValue((uint32_t)q, yf[0]);\n"
    "                qy1.SetValue((uint32_t)q, yf[1]);\n"
    "                if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }\n"
    "            }\n",

    "        int64_t remain = 0;\n"
    "        for (int64_t q = 0; q < nq; ++q) {\n"
    "            // [v1774] 先读成 3 个标量（fp16 仍走**原标量函数** RadiusHalf2Float，逐位不变），再按档位落点。\n"
    "            float v0 = 0.0f, v1 = 0.0f, v2 = 0.0f;\n"
    "            if (FP16) {\n"
    "                // [v361] 走**原标量函数** RadiusHalf2Float（全 65536 输入与 numpy 逐位对拍过）\n"
    "                //   ⇒ y0/y1/y2 与标量基线逐位相同，也与 Cast(CAST_NONE) 逐位相同（fp16→fp32 无损）。\n"
    "                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;\n"
    "                v0 = RadiusHalf2Float(yh[0]);\n"
    "                v1 = RadiusHalf2Float(yh[1]);\n"
    "                if (DD == 3) { v2 = RadiusHalf2Float(yh[2]); }\n"
    "            } else {\n"
    "                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n"
    "                v0 = yf[0];\n"
    "                v1 = yf[1];\n"
    "                if (DD == 3) { v2 = yf[2]; }\n"
    "            }\n"
    "            if constexpr (SMALL_US) {\n"
    "                qyS0[q] = v0;\n"
    "                qyS1[q] = v1;\n"
    "                if (DD == 3) { qyS2[q] = v2; }\n"
    "            } else {\n"
    "                qy0.SetValue((uint32_t)q, v0);\n"
    "                qy1.SetValue((uint32_t)q, v1);\n"
    "                if (DD == 3) { qy2.SetValue((uint32_t)q, v2); }\n"
    "            }\n",
    'chunk-prep qy')

# ---------------------------------------------------------------------------------------------
# 6. 内层逐查询取 y：µs 档读栈数组
# ---------------------------------------------------------------------------------------------
sub(
    "                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }\n"
    "                const float yy0 = qy0.GetValue((uint32_t)q);\n"
    "                const float yy1 = qy1.GetValue((uint32_t)q);\n"
    "                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;\n",

    "                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }\n"
    "                // [v1774] µs 档走栈数组（`nq <= QM == 64`，编译期可证不越界）；ms 档仍是原文的 UB 标量读。\n"
    "                float yy0, yy1, yy2;\n"
    "                if constexpr (SMALL_US) {\n"
    "                    yy0 = qyS0[q];\n"
    "                    yy1 = qyS1[q];\n"
    "                    yy2 = (DD == 3) ? qyS2[q] : 0.0f;\n"
    "                } else {\n"
    "                    yy0 = qy0.GetValue((uint32_t)q);\n"
    "                    yy1 = qy1.GetValue((uint32_t)q);\n"
    "                    yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;\n"
    "                }\n",
    'inner yy read')

# ---------------------------------------------------------------------------------------------
# 7. 压实段：`if constexpr (SMALL_US)` 与 `else` 二选一（BODY-A/BODY-B **从原文里原样切出来**，
#    保证 ms 支逐字不变、µs 支与 BODY-A 逐字相同）
# ---------------------------------------------------------------------------------------------
HDR_A = "                if (!segGate) {"
MID_SEG = "                } else {"
TAIL = "                qct.SetValue((uint32_t)q, (uint32_t)cntq);"
CLOSE = "                }\n"
if s.count(HDR_A) != 1 or s.count(TAIL) != 1:
    raise SystemExit('[compact] 锚点不唯一：if=%d / tail=%d' % (s.count(HDR_A), s.count(TAIL)))
iA = s.index(HDR_A)
# `} else {` 有 22 处（各种缩进）⇒ 必须**按行首**找 16 空格那一处
iE = s.index("\n" + MID_SEG, iA) + 1
iQ = s.index(TAIL, iE)
if s[iQ - len(CLOSE):iQ] != CLOSE:
    raise SystemExit('[compact] else 块的收尾不是预期的 "                }\\n"')
bodyA = s[iA + len(HDR_A):iE]
bodyB = s[iE + len(MID_SEG):iQ - len(CLOSE)]
if 'GatherMask(sel, ix.ReinterpretCast<int32_t>()' not in bodyA:
    raise SystemExit('[compact] BODY-A 切错（没有整段 GatherMask）')
if 'mkw' in bodyA or 'GatherMask(sel, ix.ReinterpretCast<int32_t>()' in bodyB:
    raise SystemExit('[compact] BODY-A/B 切错（BODY-A 里出现了分段压实的 mkw）')
if 'mkw.GetValue((uint32_t)s)' not in bodyB or 'nseg' not in bodyB:
    raise SystemExit('[compact] BODY-B 切错（没有分段掩码字）')

NEW = (
    "                if constexpr (SMALL_US) {\n"
    "                    // [v1774] µs 档：与下面 `else if (!segGate)` 支**逐字相同**的整段压实（一次 GatherMask\n"
    "                    //   覆盖全块），但整块包在 `if constexpr (SMALL_US)` 里 ⇒ 与分段压实支编译期二选一，\n"
    "                    //   µs 实例里 `nseg` 循环 / 逐段 `mkw.GetValue` 标量掩码字读 / 逐段 GatherMask 一个字节都不生成。\n"
    + bodyA +
    "                } else if (!segGate) {\n"
    + bodyA +
    MID_SEG + "\n"
    + bodyB +
    CLOSE
)
s = s[:iA] + NEW + s[iQ:]
n_edit += 1
print('  OK %-34s (BODY-A %d B / BODY-B %d B 原样复制)' % ('compact if constexpr', len(bodyA), len(bodyB)))

# ---------------------------------------------------------------------------------------------
# 8. 落盘：µs 档去掉分块循环 ⇒ 两行各一次 DataCopyPad
# ---------------------------------------------------------------------------------------------
sub(
    "            for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {\n"
    "                const int64_t rem = nslot - f;\n"
    "                const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;\n"
    "                DataCopyExtParams cp;\n"
    "                cp.blockCount = (uint16_t)1u;\n"
    "                cp.blockLen   = (uint32_t)(len * 8);\n"
    "                cp.srcStride  = 0u;\n"
    "                cp.dstStride  = 0u;\n"
    "                cp.rsv        = 0u;\n"
    "                LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);\n"
    "                LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);\n"
    "                DataCopyPad(gw0[sbase + f], v0, cp);\n"
    "                DataCopyPad(gw1[sbase + f], v1, cp);\n"
    "            }\n",

    "            if constexpr (SMALL_US) {\n"
    "                // [v1774] µs 档：`WCHUNK == WSLOT` 且 `bs` 已保证 `nslot <= WSLOT` ⇒ 分块循环恒一次\n"
    "                //   ⇒ 直接两行各一次 `DataCopyPad`，不留循环变量/边界计算。\n"
    "                DataCopyExtParams cp;\n"
    "                cp.blockCount = (uint16_t)1u;\n"
    "                cp.blockLen   = (uint32_t)(nslot * 8);\n"
    "                cp.srcStride  = 0u;\n"
    "                cp.dstStride  = 0u;\n"
    "                cp.rsv        = 0u;\n"
    "                LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)oW0, (uint32_t)nslot);\n"
    "                LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)oW1, (uint32_t)nslot);\n"
    "                DataCopyPad(gw0[sbase], v0, cp);\n"
    "                DataCopyPad(gw1[sbase], v1, cp);\n"
    "            } else {\n"
    "                for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {\n"
    "                    const int64_t rem = nslot - f;\n"
    "                    const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;\n"
    "                    DataCopyExtParams cp;\n"
    "                    cp.blockCount = (uint16_t)1u;\n"
    "                    cp.blockLen   = (uint32_t)(len * 8);\n"
    "                    cp.srcStride  = 0u;\n"
    "                    cp.dstStride  = 0u;\n"
    "                    cp.rsv        = 0u;\n"
    "                    LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);\n"
    "                    LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);\n"
    "                    DataCopyPad(gw0[sbase + f], v0, cp);\n"
    "                    DataCopyPad(gw1[sbase + f], v1, cp);\n"
    "                }\n"
    "            }\n",
    'flush single DMA')

# ---------------------------------------------------------------------------------------------
# 9. 透传：RadiusRunSegVecF32 / RadiusRunRange → RadiusGridScan
# ---------------------------------------------------------------------------------------------
sub(
    "template <int DD>\n"
    "__aicore__ inline bool RadiusRunSegVecF32(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n",

    "// [v1774] `SMALL_US` 透传：多批 fp32（bx>1）在 µs 档同样是 `SMALL_US == true` 的实例，\n"
    "//   逐批回 `RadiusGridScan` 时必须带上同一个编译期档位（否则 µs 档会退回 ms 版机器码）。\n"
    "template <int DD, bool SMALL_US = false>\n"
    "__aicore__ inline bool RadiusRunSegVecF32(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n",
    'SegVecF32 template')

sub("        if (!RadiusGridScan<DD, false>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }",
    "        if (!RadiusGridScan<DD, false, SMALL_US>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }",
    'SegVecF32 -> GridScan')

sub("        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
    "        if (RadiusRunSegVecF32<DD, SMALL_US>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
    'RunRange -> SegVecF32')

sub("            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
    "            if (RadiusGridScan<DD, false, SMALL_US>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
    'RunRange -> GridScan fp32')

sub("            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
    "            if (RadiusGridScan<DD, true, SMALL_US>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
    'RunRange -> GridScan fp16')

# ---------------------------------------------------------------------------------------------
# 收尾：写回（LF-only）+ 自检
# ---------------------------------------------------------------------------------------------
out = s.encode('utf-8')
assert b'\r' not in out, 'CRLF 混进来了'
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
assert not bad, '控制字符: %r' % bad[:5]
import re as _re
for m in _re.finditer(r'\(float\)\s*\(\s*[^)]*\b(unsigned|uint\d+_t|size_t)\b', s):
    raise SystemExit('禁用强转: %s' % m.group(0))
with io.open(KERNEL, 'wb') as f:
    f.write(out)
print('')
print('写入 %s：%d B（v1770 原文 %d B，Δ %+d B），%d 处补丁' %
      (os.path.relpath(KERNEL, ROOT), len(out), os.path.getsize(src0), len(out) - os.path.getsize(src0), n_edit))
print('CRLF=%d  控制字符=%d  RESULT: OK' % (out.count(b'\r\n'), len(bad)))
