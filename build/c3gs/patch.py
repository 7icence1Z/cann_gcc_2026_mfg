# -*- coding: utf-8 -*-
"""v2485-c3gs 生成脚本（唯一机制：FP16·D=2 的命中槽由逐命中标量改向量落盘）。
读 v2474-t4tab 的 kernel，写 v2485-c3gs 的 kernel，逐条断言命中次数。
"""
import io, os, sys, hashlib

SRC = r'ops\radius\v2474-t4tab\op_kernel\radius.cpp'
DST = r'ops\radius\v2485-c3gs\op_kernel\radius.cpp'

with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
    text = f.read()

assert '\r\n' not in text, 'source already CRLF'
n0 = len(text)

def sub1(old, new, tag):
    global text
    n = text.count(old)
    assert n == 1, '%s: count=%d' % (tag, n)
    text = text.replace(old, new)

# ---- A: 定义表项步长 kST ----
sub1(
"    const int64_t n   = a.n;\n    const int64_t kk  = a.k;\n    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);\n",
"    const int64_t n   = a.n;\n    const int64_t kk  = a.k;\n    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);\n"
"    // ===== [v2485-c3gs] FP16·DD=2 的索引表存「块内点号」(stride 1)，命中槽才能整段向量落盘 =====\n"
"    constexpr int32_t kST = ((FP16 && DD == 2) ? 1 : (int32_t)(DD * 4));\n",
'A-kST')

# ---- B: 造表步长 ----
sub1(
"        const int32_t st = (int32_t)(DD * 4);\n        LocalTensor<int32_t> ixi_tab = ix.template ReinterpretCast<int32_t>();\n",
"        const int32_t st = kST;\n        LocalTensor<int32_t> ixi_tab = ix.template ReinterpretCast<int32_t>();\n",
'B-st')

# ---- D: 替换 !segGate / !ignSame 的逐命中 else 块（先做，内含旧除法文本）----
m_start = ("                    } else {\n"
           "                        int64_t r = 0;\n"
           "                        for (; r + 1 < nh && cntq + 1 < kk; r += 2) {")
m_end = "\n                } else {\n                    // ===== [v648"
i0 = text.index(m_start)
i1 = text.index(m_end, i0)
old_block = text[i0:i1]
assert old_block.count('RadiusPut2') == 3, old_block.count('RadiusPut2')
body = old_block[len("                    } else {"):]
assert body.endswith("\n                    }")
body = body[:-len("\n                    }")]

new_block = r"""                    } else if constexpr (FP16 && DD == 2) {
                        // ===== [v2485-c3gs] 唯一机制：命中槽向量落盘（sel = 块内点号，kST==1）=====
                        const int64_t room = kk - cntq;
                        const int64_t nhv  = (nh < room) ? nh : room;
                        if (bs && nhv > 0 && nhv <= (int64_t)(LV_MK / 4u)) {
                            const uint32_t off = (uint32_t)(qrow + cntq - sbase);
                            Adds(sel, sel, (int32_t)nbase, (int32_t)nhv);     // 块内点号 -> 全局点号
                            PipeBarrier<PIPE_V>();
                            LocalTensor<int32_t> q32 = mk8.template ReinterpretCast<int32_t>();
                            Duplicate(q32, (int32_t)qi, (uint32_t)nhv);
                            PipeBarrier<PIPE_V>();
                            Cast(sk.u0[off], q32, RoundMode::CAST_NONE, (int32_t)nhv);
                            Cast(sk.u1[off], sel, RoundMode::CAST_NONE, (int32_t)nhv);
                            PipeBarrier<PIPE_V>();
                            cntq += nhv;
                        } else {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                    } else {""" + body + "\n                    }"
text = text[:i0] + new_block + text[i1:]

# ---- C: 剩余标量除法改 kST（含 segGate / ignSame 分支）----
n = text.count(' / (int32_t)(DD * 4)')
assert n == 8, 'C-div count=%d' % n
text = text.replace(' / (int32_t)(DD * 4)', ' / (int32_t)kST')

# ---- F: 把 v2063 的 `Cast(int64<-int32)` 本地 shim 前移到 GridScan 之前（真机用 AscendC 自带）----
sub1(
"inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)\n{\n    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }\n}\n",
"", 'F-del')
sub1(
"template <int DD, bool FP16>\n__aicore__ __attribute__((noinline)) bool RadiusGridScan(",
"#if defined(FPGATE_LAND)\n"
"namespace AscendC {\n"
"inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)\n"
"{\n"
"    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }\n"
"}\n"
"}\n"
"#endif\n"
"template <int DD, bool FP16>\n__aicore__ __attribute__((noinline)) bool RadiusGridScan(",
'F-ins')

# ---- E: 向量写命中槽后，MTE3 落盘前补全屏障 ----
sub1(
"        if (sk.burst) {\n            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）\n",
"        if (sk.burst) {\n            PipeBarrier<PIPE_ALL>();            // [v2485-c3gs] 向量写命中槽（V）也须在 MTE3 前完成\n            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）\n",
'E-pipe')

assert '\r\n' not in text
bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
assert not bad and '\ufffd' not in text

with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

b = open(DST, 'rb').read()
print('lines=%d bytes=%d->%d CRLF=%d md5=%s' % (text.count('\n') + 1, n0, len(text),
      b.count(b'\r\n'), hashlib.md5(b).hexdigest()))
