# -*- coding: utf-8 -*-
"""[v329] 把 v325 的写点改成 sink 形式（纯机械改写，逐条断言命中次数）。

改法（每条都是「点对点」替换，不做正则大扫）：
  1. RadiusScanQuery  : 头加 SINK 模板参 + 末尾加 SINK&，去掉 a0..b1/o0/o1（写域改由 sink 持有）
  2. RadiusScanBlock  : 头加 SINK 模板参 + 末尾加 SINK&
  3. RadiusRunRangeBlocked : 同上 + 每块开/收一个段（SetSeg/FlushSeg）
  4. RadiusRunRange   : 拆成「带 sink 的主实现」+「不带 sink 的兼容重载」
  5. 所有 RadiusPut(...) 调用点 -> sk.Put(...)
  6. 两处尾部 (-1,-1) 补齐 -> Prefilled() 门控
"""
import io
import re
import sys

P = r'D:\cann_gcc_2026_mfg\ops\radius\v329-dmawrite\op_kernel\radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
orig_len = len(src)
n_ok = 0


def rep(old, new, cnt=1, tag=''):
    global src, n_ok
    got = src.count(old)
    assert got == cnt, 'FAIL[%s] 期望 %d 命中，实际 %d\n---\n%s' % (tag, cnt, got, old[:400])
    src = src.replace(old, new)
    n_ok += cnt


# ---------------- 0a. RadiusCoreArgs 新增 wcap ----------------
rep(
"""    int64_t qblk = 0;     // [v325] 查询分块：>0 ⇒ !seg 路径走「一次读点、QB 条查询复用」的倒置扫描
                          //   （QB 取 1/2/4/8，host 按 shape 类下发，见 op_host 的 qblk 表）
                          //   0 = 保持 v324 的逐查询扫描（构造性 no-op；本地 hostsim 默认即此）
};""",
"""    int64_t qblk = 0;     // [v325] 查询分块：>0 ⇒ !seg 路径走「一次读点、QB 条查询复用」的倒置扫描
                          //   （QB 取 1/2/4/8，host 按 shape 类下发，见 op_host 的 qblk 表）
                          //   0 = 保持 v324 的逐查询扫描（构造性 no-op；本地 hostsim 默认即此）
    int64_t wcap = 0;     // [v329] 写侧块化：单张 UB 暂存区能装多少槽（0 = **关闭** ⇒ 逐槽标量 GM 写）。
                          //   ⇒ 本地 hostsim / 任何不认识这个字段的驱动都是 0 ⇒ 走今天的标量路，
                          //     与 v325 逐字节相同（新代码在本地**不可达**，见 NOTES §7 的局限声明）。
                          //   真机由 SetTiling 填 RadiusBlockSink::Cap()（= 2048 槽 ⇒ UB 64 KB）。
};""",
1, 'args-wcap')

# ---------------- 0b. sink + 段布局 + 门判定（全部纯 C++，留在 [CORE] 段内） ----------------
rep(
"""// [v273] 一段输出归属：查询区间 [q0,q1) + 两行各自的槽区间
struct RadiusSeg {""",
"""// ================= [v329] 写侧「落写器」（sink）：默认 = 逐槽标量 GM 写 ========
//   为什么引入 sink：真机的批量写要先在 UB 里拼段、再由 DataCopy 一次落 GM，而那两个
//   API 依赖 AscendC（hostsim 只编译 [CORE] 段 ⇒ 编不过）。把它做成**模板参数**、默认值就是
//   今天这条逐槽标量路 ⇒ [CORE] 段仍然只有纯 C++、hostsim 走默认值 ⇒ 519 条契约照旧。
//   接口只有 5 个：Blocked / Prefilled / SetSeg / Put / FlushSeg。
//   RadiusDirectSink 的 SetSeg/FlushSeg 是**空操作**、Prefilled 恒 false ⇒ 与 v325 逐字节同。
struct RadiusDirectSink {
    __gm__ int64_t *o0;
    __gm__ int64_t *o1;
    int64_t a0, b0, a1, b1;
    __aicore__ inline bool Blocked() const { return false; }    // 本 sink 不做整段 DMA
    __aicore__ inline bool Prefilled() const { return false; }  // 空槽仍需逐槽补 (-1,-1)
    __aicore__ inline void SetSeg(int64_t, int64_t) const {}     // 无暂存区 ⇒ 无段
    __aicore__ inline void FlushSeg() const {}
    __aicore__ inline void Put(int64_t s, int64_t v0, int64_t v1) const {
        RadiusPut(o0, o1, s, v0, v1, a0, b0, a1, b1);   // ← 与 v325 的写点**同一个函数**
    }
};

// [v329] 暂存区布局：双缓冲 × 两行 ⇒ 4 张区，每张 lc 槽。返回值是 **int64 元素**偏移。
__aicore__ inline int64_t RadiusOffSlots(int64_t lc, int64_t buf, int64_t row) {
    return (2 * buf + row) * lc;
}

// [v329] 本段最坏情况一次 flush 要搬多少槽（决定暂存区容量够不够）：
//   分块路径（!seg 且 qblk>0）= 一个块 QB 条查询 ⇒ 段 = QB*k 槽；
//   逐查询路径 = 本核整段查询 ⇒ 段 = (q1-q0)*k 槽。
__aicore__ inline int64_t RadiusWorstSegSlots(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1) {
    if (!a.seg && a.qblk > 0) {
        const int64_t qb = (a.qblk >= 8) ? 8 : ((a.qblk >= 4) ? 4 : ((a.qblk >= 2) ? 2 : 1));
        return qb * a.k;
    }
    return (qs1 - qs0) * a.k;
}

// [v329] 判定「本核这一段能不能整段 DMA 落盘」。**每一条都是保守的必要条件**：
//   只要一条不成立就落回 RadiusDirectSink（逐槽标量）= v325 原路径，宁慢勿错。
//   ★ 核心不变量（NOTES §3 的 I1）：`[s,t) ⊆ [a0,b0) ∩ [a1,b1)`
//     ⇒ 段内每个槽 ① 归本核独占（别的核的写区间与本区间不交）、
//                  ② 都通过 RadiusPut 的归属过滤（标量路也会写它）、
//                  ③ 在扫描里恰好被写一次（cnt 单调 0→k + 尾部补齐）
//     ⇒ 「DMA 写 [s,t)」与「标量逐槽写 [s,t)」写出**同一组值**（逐字节可证，见 sim.cpp 的 I1 断言）。
__aicore__ inline bool RadiusCanBlock(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (a.seg) { return false; }                        // 多批（含越界批/接缝）一律标量
    if (a.wcap <= 0) { return false; }                  // 未开（本地 hostsim 恒 0）
    if (a.k <= 0 || (a.k & 3) != 0) { return false; }   // int64: 4 元素 = 32 B
    const int64_t s = qs0 * a.k;
    const int64_t t = qs1 * a.k;
    if (t <= s) { return false; }
    if ((s & 3) != 0) { return false; }                 // 段首 32 B 对齐（不跨颗粒）
    if (((t - s) & 3) != 0) { return false; }           // 段长 32 B 对齐（DataCopy 不截断）
    if (s < a0 || t > b0) { return false; }             // row0 整段落在本核独占区间内
    if (s < a1 || t > b1) { return false; }             // row1 同理
    if (RadiusWorstSegSlots(a, qs0, qs1) > a.wcap) { return false; }   // UB 装不下
    return true;
}

// [v273] 一段输出归属：查询区间 [q0,q1) + 两行各自的槽区间
struct RadiusSeg {""",
1, 'sink-block')

# ---------------- 1. RadiusScanQuery 签名 ----------------
rep(
"""template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1,
                                       int64_t a0 = 0, int64_t b0 = 0x7FFFFFFFFFFFFFFFLL,
                                       int64_t a1 = 0, int64_t b1 = 0x7FFFFFFFFFFFFFFFLL,
                                       bool probe = false,
                                       int64_t xbe = 0, int64_t n = 0,
                                       bool bhead = false) {""",
"""// [v329] SINK = 落写器（模板参数，默认 = 逐槽标量 GM 写）。
//   写域 [a0,b0)/[a1,b1) 由 sink 自己持有 ⇒ 这里不再传 o0/o1/a0..b1（默认参数同时取消，
//   因为引用参数不能跟在默认参数后面；唯一的调用点在 RadiusRunRange 里，逐参对齐）。
template <int DD, bool FP16, class SINK = RadiusDirectSink>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r, float r2, int64_t k, bool ignSame,
                                       bool probe, int64_t xbe, int64_t n,
                                       bool bhead, SINK &sk) {""",
1, 'scanquery-sig')

# ---------------- 6a. RadiusScanQuery 尾部补齐 ----------------
rep(
"""    for (int64_t c = cnt; c < k; ++c) {
        RadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);
    }
}""",
"""    // [v329] 块化路已经在 UB 里把整段预填成 (-1,-1) ⇒ 空槽不必再逐槽写。
    //   Prefilled() 是编译期常量（DirectSink 恒 false）⇒ 标量路这条 if 被整段折掉，
    //   指令一条不多 ⇒ 521 条本地契约的逐字节行为不变。
    if (!sk.Prefilled()) {
        for (int64_t c = cnt; c < k; ++c) {
            sk.Put(slot + c, -1, -1);
        }
    }
}""",
1, 'scanquery-fill')

# ---------------- 2. RadiusScanBlock 签名 ----------------
rep(
"""template <int DD, bool FP16, int QB>
__aicore__ inline void RadiusScanBlock(const RadiusCoreArgs &a, int64_t i0, int64_t nq,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {""",
"""template <int DD, bool FP16, int QB, class SINK = RadiusDirectSink>
__aicore__ inline void RadiusScanBlock(const RadiusCoreArgs &a, int64_t i0, int64_t nq,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                       SINK &sk) {""",
1, 'scanblock-sig')

# ---------------- 6b. RadiusScanBlock 尾部补齐 ----------------
rep(
"""    // C6: 未命中槽位必须是 (-1, -1)（与 v324 同一收尾）
    for (int64_t q = 0; q < QB; ++q) {
        if (q >= nq) { break; }
        for (int64_t c = cnt[q]; c < k; ++c) {
            RadiusPut(a.o0, a.o1, slot[q] + c, -1, -1, a0, b0, a1, b1);
        }
    }
}""",
"""    // C6: 未命中槽位必须是 (-1, -1)（与 v324 同一收尾）
    //   [v329] 块化路这段整块跳过（本块的 nq*k 个槽已在 UB 里预填成 (-1,-1)）。
    if (!sk.Prefilled()) {
        for (int64_t q = 0; q < QB; ++q) {
            if (q >= nq) { break; }
            for (int64_t c = cnt[q]; c < k; ++c) {
                sk.Put(slot[q] + c, -1, -1);
            }
        }
    }
}""",
1, 'scanblock-fill')

# ---------------- 3. RadiusRunRangeBlocked ----------------
rep(
"""template <int DD, bool FP16>
__aicore__ inline void RadiusRunRangeBlocked(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {""",
"""template <int DD, bool FP16, class SINK = RadiusDirectSink>
__aicore__ inline void RadiusRunRangeBlocked(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                             SINK &sk) {""",
1, 'runblocked-sig')

rep(
"""        const int64_t nq = ((qs1 - i0) < qb) ? (qs1 - i0) : qb;
        if (qb == 8) {
            RadiusScanBlock<DD, FP16, 8>(a, i0, nq, a0, b0, a1, b1);
        } else if (qb == 4) {
            RadiusScanBlock<DD, FP16, 4>(a, i0, nq, a0, b0, a1, b1);
        } else if (qb == 2) {
            RadiusScanBlock<DD, FP16, 2>(a, i0, nq, a0, b0, a1, b1);
        } else {
            RadiusScanBlock<DD, FP16, 1>(a, i0, nq, a0, b0, a1, b1);
        }
    }
}""",
"""        const int64_t nq = ((qs1 - i0) < qb) ? (qs1 - i0) : qb;
        // [v329] 一段 = 本块的 nq*k 个槽（[i0*k, (i0+nq)*k)）。DirectSink 时下面两行是空操作。
        sk.SetSeg(i0 * a.k, nq * a.k);
        if (qb == 8) {
            RadiusScanBlock<DD, FP16, 8, SINK>(a, i0, nq, a0, b0, a1, b1, sk);
        } else if (qb == 4) {
            RadiusScanBlock<DD, FP16, 4, SINK>(a, i0, nq, a0, b0, a1, b1, sk);
        } else if (qb == 2) {
            RadiusScanBlock<DD, FP16, 2, SINK>(a, i0, nq, a0, b0, a1, b1, sk);
        } else {
            RadiusScanBlock<DD, FP16, 1, SINK>(a, i0, nq, a0, b0, a1, b1, sk);
        }
        sk.FlushSeg();
    }
}""",
1, 'runblocked-body')

# ---------------- 4. RadiusRunRange ----------------
rep(
"""// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    // [v325] 单批（!seg）且 host 下发了分块宽度 ⇒ 走倒置扫描（输出与逐查询扫描逐字节相同）
    if (!a.seg && a.qblk > 0) {
        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }""",
"""// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
// [v329] 带 sink 的主实现。段 = 本段查询覆盖的 (qs1-qs0)*k 个槽，一次 flush 落地。
template <int DD, bool FP16, class SINK>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1, SINK &sk) {
    // [v325] 单批（!seg）且 host 下发了分块宽度 ⇒ 走倒置扫描（输出与逐查询扫描逐字节相同）
    if (!a.seg && a.qblk > 0) {
        RadiusRunRangeBlocked<DD, FP16, SINK>(a, qs0, qs1, a0, b0, a1, b1, sk);
        return;
    }
    // [v329] 逐查询路径：整段 [qs0*k, qs1*k) 一次开段（DirectSink 时为空操作）
    sk.SetSeg(qs0 * a.k, (qs1 - qs0) * a.k);""",
1, 'runrange-sig')

rep(
"""        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);
    }
}""",
"""        RadiusScanQuery<DD, FP16, SINK>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame,
                                        a.probe, xbe, a.n, a.bhead, sk);
    }
    sk.FlushSeg();
}

// [v329] 兼容旧调用（本地 hostsim / RADIUS_IOMODE 分支）：不带 sink ⇒ 逐槽标量 GM 写（= v325 逐字节）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    RadiusDirectSink sd;
    sd.o0 = a.o0;
    sd.o1 = a.o1;
    sd.a0 = a0;
    sd.b0 = b0;
    sd.a1 = a1;
    sd.b1 = b1;
    RadiusRunRange<DD, FP16, RadiusDirectSink>(a, qs0, qs1, a0, b0, a1, b1, sd);
}""",
1, 'runrange-call')

# ---------------- 5. 所有 RadiusPut 调用点 ----------------
# 先把 DirectSink 内部那一次调用"藏起来"，否则它会被一起改写成 sk.Put（sk 在那里不存在）
MASK = '        RadiusPut(__SINK_O0__, __SINK_O1__, s, v0, v1, a0, b0, a1, b1);'
rep('        RadiusPut(o0, o1, s, v0, v1, a0, b0, a1, b1);', MASK, 1, 'mask-sink')
pat = re.compile(r'RadiusPut\((?:a\.)?o0, (?:a\.)?o1, (.+?), (.+?), (.+?), a0, b0, a1, b1\)')
hits = pat.findall(src)
# 期望 9 处：v313 探针 2 + 非 probe 4 点展开 4 + 非 probe 标量尾 1 + 分块内层 2
assert len(hits) == 9, 'RadiusPut 调用点数 = %d，期望 9' % len(hits)
src, cnt = pat.subn(r'sk.Put(\1, \2, \3)', src)
assert cnt == 9, cnt
n_ok += cnt
rep(MASK, '        RadiusPut(o0, o1, s, v0, v1, a0, b0, a1, b1);', 1, 'unmask-sink')

# ---------------- 断言：RadiusPut 只剩定义与 DirectSink 里那一次调用 ----------------
left = src.count('RadiusPut(')
assert left == 2, 'RadiusPut( 残留 %d 处（应为 2：定义 + DirectSink 调用）' % left

io.open(P, 'w', encoding='utf-8', newline='\n').write(src)
print('OK 替换 %d 处，%d -> %d 字节' % (n_ok, orig_len, len(src)))
