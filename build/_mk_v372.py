# -*- coding: utf-8 -*-
"""第 162 炮 v372-burstsink：写端批量 DMA（SINK 策略模板）。

唯一变量 = 写端落盘机制（槽先攒进 UB，每核一次 2 条 DataCopyPad 覆盖本核全部槽）。
扫描/裁剪/门控/UB 布局/写序/槽号/(-1,-1) 补法**全部一字不动**。
默认策略 RadiusDirectSink = 原 RadiusPut 函数体逐字搬家 ⇒ 非 burst 格逐字节不动。

只吃多批快路：a.seg ∧ k%8==0 ∧ 0<k<=64 ∧ 本核完整拥有 [qs0*k, qs1*k) ∧ ns<=4096。
（慢路/不满足 ⇒ 原样逐槽标量写，AGENTS §4 第 1 条 32 B 粒度风险零暴露。）
"""
import hashlib
import io
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
_BASE = sys.argv[1] if len(sys.argv) > 1 else 'v368-bxone'
SRC = os.path.join(ROOT, 'ops', 'radius', _BASE)   # 基点可传参：v368-bxone（默认）/ v370-ixs（v370 判过之后）
DST = os.path.join(ROOT, 'ops', 'radius', 'v372-burstsink')

# ---------- 8 处 RadiusScanQuery 内的 RadiusPut 调用（其余 10 处是 a.o0 形态，不动） ----------
PUT_MAP = [
    ('RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);', 'sk.Put(slot + cnt, i, t);'),
    ('RadiusPut(o0, o1, slot + cnt, i, j + 0, a0, b0, a1, b1);', 'sk.Put(slot + cnt, i, j + 0);'),
    ('RadiusPut(o0, o1, slot + cnt, i, j + 1, a0, b0, a1, b1);', 'sk.Put(slot + cnt, i, j + 1);'),
    ('RadiusPut(o0, o1, slot + cnt, i, j + 2, a0, b0, a1, b1);', 'sk.Put(slot + cnt, i, j + 2);'),
    ('RadiusPut(o0, o1, slot + cnt, i, j + 3, a0, b0, a1, b1);', 'sk.Put(slot + cnt, i, j + 3);'),
    ('RadiusPut(o0, o1, slot + cnt, i, j, a0, b0, a1, b1);', 'sk.Put(slot + cnt, i, j);'),
    ('RadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);', 'sk.Put(slot + c, -1, -1);'),
]

SINK_STRUCT = '''
// ===================== [v372 · 第 162 炮] 写端策略（SINK 模板） =====================
// 病灶（[推算]，见 build/research/speed/c2.md §1.3）：c2 的 ~36.7 kcycle 里，
//   「每查询 2k 次 8 B 标量 GM 写」占 ~19 kcycle（52%）。弹药量证据：榜首 tbest = 5.350 µs，
//   比我们整条扫描+固定开销还短 ⇒ 它不可能在逐槽标量写这条路上。
// 机制：把 `RadiusPut` 包成策略对象。默认策略的函数体**逐字等于** RadiusPut（含两条归属窗判断）
//   ⇒ 凡是不走 burst 的格子（c1/c3/c4/c5/c6/c7/c8 与所有慢路）行为逐字节不变。
//   新策略 RadiusBurstSink 只把槽值写进 UB，由上层一次 flush。
struct RadiusDirectSink {
    __gm__ int64_t *o0;
    __gm__ int64_t *o1;
    int64_t a0;
    int64_t b0;
    int64_t a1;
    int64_t b1;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        if (s >= a0 && s < b0) { o0[s] = vi; }
        if (s >= a1 && s < b1) { o1[s] = vj; }
    }
};

'''

SIG_OLD = """template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1,
                                       int64_t a0 = 0, int64_t b0 = 0x7FFFFFFFFFFFFFFFLL,
                                       int64_t a1 = 0, int64_t b1 = 0x7FFFFFFFFFFFFFFFLL,
                                       bool probe = false,
                                       int64_t xbe = 0, int64_t n = 0,
                                       bool bhead = false) {"""

SIG_NEW = """template <int DD, bool FP16, class SINK>
__aicore__ inline void RadiusScanQuery(SINK &sk,
                                       int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r, float r2, int64_t k, bool ignSame,
                                       bool probe = false,
                                       int64_t xbe = 0, int64_t n = 0,
                                       bool bhead = false) {"""

CALL_OLD = """RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);"""

CALL_NEW = """RadiusScanQuery<DD, FP16, SINK>(sk, i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame,
                                 a.probe, xbe, a.n, a.bhead);"""

LOOP_INVOKE = """    RadiusDirectSink dsk{a.o0, a.o1, a0, b0, a1, b1};   // [v372] 默认策略 = 原 RadiusPut 逐字行为
    RadiusScanQueries<DD, FP16, RadiusDirectSink>(a, qs0, qs1, a0, b0, a1, b1, dsk);
"""

BURST = '''// ===================== [v372 · 第 162 炮] burst 写策略（真机段） =====================
// 只在本核**完整拥有**自己那段槽时启用；其余全部 fail-closed 回逐槽标量写。
struct RadiusBurstSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};

// 把本核 [qs0, qs1) 的全部槽攒进 UB（两个 int64 段），再各搬一次到 GM。
// 原语形态逐字来自第 116 炮 v302-multibatch-dma（真机多批跑通，无 RE、无 ACL 507035）：
//   `LocalTensor<int64_t>` → `GlobalTensor<int64_t>` 的 `DataCopyPad(output_[start_], tile_, params)`，
//   字节长度 `used_ * sizeof(int64_t)` **不是** 32 B 的倍数也照跑（DataCopyPad 的 padding 语义）。
template <int DD, bool FP16>
__aicore__ inline bool RadiusRunBurst(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (!a.seg) { return false; }                                  // ① 只吃多批（c2）
    if (a.k <= 0 || a.k > 64 || (a.k & 3) != 0) { return false; }   // ② k 必须是 4 的倍数（见 ③）
    const int64_t k = a.k;
    const int64_t slot0 = qs0 * k;
    const int64_t slot1 = qs1 * k;
    const int64_t ns = slot1 - slot0;
    if (ns <= 0) { return false; }
    if (ns > 4096) { return false; }                               // ③ UB：2*ns*8 B <= 64 KB
    // ④ **32 B 写粒度（AGENTS §4 第 1 条）显式复核**：整段字节范围必须是 32 B 的整数倍，
    //    这样 DMA 落盘的字节边界一定落在整块上，不存在"端点 8 B 写踩 32 B 粒度"。
    //    注意条件是 `k % 4 == 0`（不是 `k % 8 == 0`）：k*8 是 32 的倍数 ⟺ k 是 4 的倍数；
    //    而 slot0*8 = qs0*k*8 也同样是 32 的倍数 ⇒ 起点与终点同时对齐。这里仍然逐项算一遍复核。
    if (((slot0 * 8) & 31) != 0 || ((ns * 8) & 31) != 0) { return false; }
    // ⑤ 本核必须完整拥有这段槽（两行都要）：否则段内跨了别的核（写-写冲突）⇒ 回慢路。
    //    这是唯一会碰"相邻核写同一 32 B 块"的地方，用"整段归我"把它彻底排除。
    if (!(a0 <= slot0 && b0 >= slot1 && a1 <= slot0 && b1 >= slot1)) { return false; }

    LocalTensor<int64_t> u0(TPosition::VECCALC, 0u, (uint32_t)ns);
    LocalTensor<int64_t> u1(TPosition::VECCALC, (uint32_t)(ns * 8), (uint32_t)ns);
    RadiusBurstSink sk;
    sk.u0 = u0;
    sk.u1 = u1;
    sk.ubase = slot0;
    RadiusScanQueries<DD, FP16, RadiusBurstSink>(a, qs0, qs1, a0, b0, a1, b1, sk);

    // 标量写 UB → MTE3 读 UB（v302 同位同形）
    SetFlag<HardEvent::S_MTE3>(0);
    WaitFlag<HardEvent::S_MTE3>(0);
    DataCopyExtParams cp;
    cp.blockCount = (uint16_t)1u;
    cp.blockLen = (uint32_t)(ns * 8);
    cp.srcStride = 0u;
    cp.dstStride = 0u;
    cp.rsv = 0u;
    GlobalTensor<int64_t> g0;
    GlobalTensor<int64_t> g1;
    g0.SetGlobalBuffer(a.o0);          // 单参数形态：refs/ascendc-example-celu 实证（与本文件 gx 同）
    g1.SetGlobalBuffer(a.o1);
    DataCopyPad(g0[slot0], u0, cp);
    DataCopyPad(g1[slot0], u1, cp);
    SetFlag<HardEvent::MTE3_S>(0);
    WaitFlag<HardEvent::MTE3_S>(0);
    return true;
}

'''

BURST_GATE = """    // [v372 · 第 162 炮] **本发唯一变量**：写端批量 DMA（只吃多批 c2；不满足就继续往下走标量链）
    if (RadiusRunBurst<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    pn = os.path.join(DST, 'NOTES.md')
    if os.path.isfile(pn):
        os.remove(pn)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        txt = f.read()
    orig = txt
    lines = txt.split('\n')

    # ---- 1) 抽出逐查询循环体并核对锚点（**锚点+花括号配对**，不用硬编码行号：行号随版本漂移）----
    modeline = 'for (int64_t i = qs0; i < qs1; ++i) {'
    i_for = [t for t in range(len(lines)) if lines[t].strip() == modeline]
    assert len(i_for) == 1, '逐查询循环锚点不是 1 处：%r' % (i_for,)
    i_for = i_for[0]
    # 花括号配对（逐字符，忽略同一行内的字符串/注释，本文件该区间无跨行块注释）
    depth = 0
    i_close = None
    for t in range(i_for, len(lines)):
        depth += lines[t].count('{') - lines[t].count('}')
        if depth == 0:
            i_close = t
            break
    assert i_close is not None, '找不到逐查询循环的闭合花括号'
    # 搬走的起点 = 逐查询循环**之前**那段 `int64_t b = 0;` 前导（b 二分 + 批边前进都在里面）
    i_body = None
    for t in range(i_for - 1, max(i_for - 60, 0), -1):
        if lines[t].strip() == 'int64_t b = 0;':
            i_body = t
            break
    assert i_body is not None, '逐查询循环前 60 行内找不到 int64_t b = 0;'
    assert lines[i_close].strip() == '}', repr(lines[i_close])
    assert lines[i_close + 1].strip() == '}', repr(lines[i_close + 1])   # 函数闭合
    i_end = i_close + 1                      # 不含函数闭合那一行
    body = '\n'.join(lines[i_body:i_end])
    assert body.count('int64_t b = 0;') == 1, body.count('int64_t b = 0;')
    assert body.count(CALL_OLD) == 1, '循环体里的 RadiusScanQuery 调用不是 1 处'
    body = body.replace(CALL_OLD, CALL_NEW)
    print('  循环体锚点: L%d..L%d（%d 行）' % (i_body + 1, i_end, i_end - i_body))
    # 去掉循环体 → 换成一次 hoisted 调用
    head = '\n'.join(lines[:i_body])
    tail = '\n'.join(lines[i_end:])
    txt = head + '\n' + LOOP_INVOKE + tail

    # ---- 2) 8 处写调用改成策略调用 ----
    n_put = 0
    for old, new in PUT_MAP:
        c = txt.count(old)
        assert c >= 1, '找不到: ' + old
        n_put += c
        txt = txt.replace(old, new)
    assert n_put == 8, 'RadiusScanQuery 内 RadiusPut 共 %d 处（要求 8）' % n_put
    assert 'RadiusPut(o0, o1,' not in txt, '还有残留的 RadiusPut(o0, o1,'
    # 其余 9 处 a.o0 形态（向量臂与分块臂里的写）必须原样保留
    assert txt.count('RadiusPut(a.o0, a.o1,') == 9, txt.count('RadiusPut(a.o0, a.o1,')

    # ---- 3) 插入 RadiusDirectSink（在 RadiusScanQuery 之前）----
    anchor = '// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。'
    assert txt.count(anchor) == 1
    txt = txt.replace(anchor, SINK_STRUCT + anchor, 1)

    # ---- 4) 改 RadiusScanQuery 签名 ----
    assert txt.count(SIG_OLD) == 1, '签名锚点不是 1 处'
    txt = txt.replace(SIG_OLD, SIG_NEW, 1)

    # ---- 5) 插入 hoisted 的 RadiusScanQueries ----
    # 【必须放在向量段之前】v372 的 RadiusRunBurst 在向量段里**调用**它，
    #   而 C++ 模板里 RadiusScanQueries 是非依赖名 ⇒ 定义点必须在前，否则真机 CE。
    #   （build/_syn_new.py 的 shim 体检抓到过一次：'RadiusScanQueries' was not declared in this scope）
    vec_open = txt.find('#ifdef RADIUS_HAVE_VEC', txt.find('// ======== [CORE-BEGIN] ========'))
    assert vec_open > 0, '找不到 CORE 段里的第一个 #ifdef RADIUS_HAVE_VEC'
    hoisted = ('// ===================== [v372] 逐查询扫描循环（从 RadiusRunRange 提出来，供两条路复用） =====================\n'
               '// 语义与 v371 的循环体逐字相同，只把"落写到哪"参数化成 SINK。\n'
               '// 位置要求：必须在向量段之前（向量段的 RadiusRunBurst 会在模板体里点名调用它）。\n'
               'template <int DD, bool FP16, class SINK>\n'
               '__aicore__ inline void RadiusScanQueries(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
               '                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1,\n'
               '                                         SINK &sk) {\n'
               + body + '\n}\n\n')
    txt = txt[:vec_open] + hoisted + txt[vec_open:]

    # ---- 6) 插入 burst 策略与 gate（都在 #ifdef RADIUS_HAVE_VEC 内）----
    ends = [m.start() for m in re.finditer(r'#endif  // RADIUS_HAVE_VEC', txt)]
    assert len(ends) == 2, 'help-block / in-function 的 #endif 数 = %d' % len(ends)
    txt = txt[:ends[0]] + BURST + txt[ends[0]:]
    ends = [m.start() for m in re.finditer(r'#endif  // RADIUS_HAVE_VEC', txt)]
    assert len(ends) == 2
    txt = txt[:ends[1]] + BURST_GATE + txt[ends[1]:]

    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)

    raw = txt.encode('utf-8')
    print('kernel bytes = %d  (v371 = %d, %+d)   lines = %d'
          % (len(raw), len(orig.encode('utf-8')), len(raw) - len(orig.encode('utf-8')), txt.count('\n') + 1))
    print('md5 = %s' % hashlib.md5(raw).hexdigest().upper())
    print('CRLF = %d   控制字符 = %d' % (raw.count(b'\r\n'),
          len([c for c in txt if ord(c) < 0x20 and c not in '\n\t'])))
    for tok in ['RadiusScanQueries<', 'RadiusDirectSink', 'RadiusBurstSink', 'RadiusRunBurst<',
                'DataCopyPad(', 'sk.Put(', 'ArithProgression<int32_t>', 'CreateVecIndex(']:
        print('  %-24s = %d' % (tok, txt.count(tok)))
    # 结构性断言：burst 段必须在 #ifdef RADIUS_HAVE_VEC 之内
    i_def = txt.find('struct RadiusBurstSink')
    i_if = txt.rfind('#ifdef RADIUS_HAVE_VEC', 0, i_def)
    i_ed = txt.find('#endif  // RADIUS_HAVE_VEC', i_if)
    print('burst 段在 RADIUS_HAVE_VEC 内: %s' % ('YES' if i_if < i_def < i_ed else 'NO!! FAIL'))
    assert i_if < i_def < i_ed
    # CORE 段不许出现 AscendC 类型
    core = txt[txt.find('// ======== [CORE-BEGIN] ========'):txt.find('// ======== [CORE-END] ========')]
    core_wo_vec = re.sub(r'#ifdef RADIUS_HAVE_VEC.*?#endif  // RADIUS_HAVE_VEC', '', core, flags=re.S)
    bad = [t for t in ['LocalTensor', 'TPosition', 'GlobalTensor', 'DataCopyPad(', 'SetFlag<'] if t in core_wo_vec]
    print('CORE 段（去向量段后）残留 AscendC 类型: %s' % (bad if bad else 'NONE'))
    assert not bad


if __name__ == '__main__':
    main()
