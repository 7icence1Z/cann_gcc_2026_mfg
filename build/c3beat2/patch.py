# -*- coding: utf-8 -*-
"""v2583-c3beat: 把 v2516-c3beat 的三件事（半精度前筛链 / NB 4096 / wslot 1024）移植进
v2571-yub 的 `RadiusGridScan<DD,FP16>`，其余字节一律不动。

按**行号**改（行号取自 v2571，与拷贝逐字节相同），改前先用 `expect()` 断言每一行内容，
任何一条不符就整脚本退出、不写文件。用法：
    python -X utf8 -B build/c3beat2/patch.py --dry   # 只打印将被替换的区间
    python -X utf8 -B build/c3beat2/patch.py         # 写入
"""
import hashlib
import io
import sys

P = 'ops/radius/v2583-c3beat/op_kernel/radius.cpp'

src = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in src, 'CR found'
L = src.split('\n')

FAIL = []


def expect(i, sub):
    if sub not in L[i - 1]:
        FAIL.append('L%d 期望含 %r，实际 %r' % (i, sub, L[i - 1]))


# ---------------------------------------------------------------- 锚点自检
expect(74, '};')
expect(75, '')
expect(151, '')
expect(822, 'const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512')
expect(824, 'const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);')
expect(850, 'const uint32_t ubEnd = cur;')
expect(851, 'enum { WSLOT = 4096 };')
expect(856, 'if (ubEnd > (188u * 1024u)) { return false; }')
expect(874, 'rawH')
expect(975, 'bool bs = wOK && (nslot <= (int64_t)WSLOT)')
expect(981, 'sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)WSLOT);')
expect(1121, '#endif')
expect(1122, '')
expect(1135, 'Adds(d2, c0, -yy0, al);')
expect(1145, 'CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);')
expect(1178, 'RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;')
expect(1180, 'RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;')
expect(1184, 'RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);')
expect(1245, 'for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {')
expect(1247, 'const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;')

if FAIL:
    sys.stderr.write('\n'.join(FAIL) + '\n')
    raise SystemExit('锚点自检失败，未写文件')

# ---------------------------------------------------------------- 新代码
A = [
    '// ===== [v2583-c3beat · 机制 1/3] 能力自检：Arith && Cmp，**不用 Gather 作门**（桩 half 无算术、CompareScalar 只有 float 重载 ⇒ Gather 会假开） =====',
    'template <typename HT, typename = void> struct RadiusHalfCmp {',
    '    static constexpr bool value = false;',
    '};',
    'template <typename HT> struct RadiusHalfCmp<HT, decltype(void(CompareScalar(',
    '        LocalTensor<uint8_t>(), LocalTensor<HT>(), HT(), CMPMODE::LE, (int32_t)0)))> {',
    '    static constexpr bool value = true;',
    '};',
    'template <typename HT> struct RadiusHalfFast {',
    '    static constexpr bool value = RadiusHalfArith<HT>::value && RadiusHalfCmp<HT>::value;',
    '};',
    '',
]

B = [
    '// ===== [v2583-c3beat · 机制 1/3] 两个 half 算子壳：`if constexpr` 之外不实例化任何 half 算术 =====',
    'template <typename HT>',
    '__aicore__ inline void RadiusHalfPlane(LocalTensor<HT> dh, LocalTensor<float> sf, uint32_t cnt) {',
    '    if constexpr (RadiusHalfFast<HT>::value) {',
    '        Cast(dh, sf, RoundMode::CAST_NONE, (int)cnt);',
    '        PipeBarrier<PIPE_V>();',
    '    } else { (void)dh; (void)sf; (void)cnt; }',
    '}',
    'template <typename HT>',
    '__aicore__ inline void RadiusHalfChain(LocalTensor<HT> d2h, LocalTensor<HT> tth,',
    '                                       LocalTensor<HT> c0h, LocalTensor<HT> c1h,',
    '                                       HT h0, HT h1, HT hR, uint32_t cnt,',
    '                                       LocalTensor<uint8_t> mk) {',
    '    if constexpr (RadiusHalfFast<HT>::value) {',
    '        Adds(d2h, c0h, h0, (int32_t)cnt);',
    '        Mul(d2h, d2h, d2h, (int32_t)cnt);',
    '        Adds(tth, c1h, h1, (int32_t)cnt);',
    '        Mul(tth, tth, tth, (int32_t)cnt);',
    '        Add(d2h, d2h, tth, (int32_t)cnt);',
    '        CompareScalar(mk, d2h, hR, CMPMODE::LE, (int32_t)cnt);',
    '    } else { (void)d2h; (void)tth; (void)c0h; (void)c1h; (void)h0; (void)h1; (void)hR; (void)cnt; (void)mk; }',
    '}',
    '',
]

C = [
    '    // ===== [v2583-c3beat · 唯一机制] 半精度链块宽 2048 → 4096：fp32@2048 / fp16@2048 都贴字节价地板（净零），',
    '    //   fp16@4096 = 16 384 B < 16 899 B 仍在 73 cyc 地板内，但每查询 op 数 54→30 ⇒ 链价 ∝ 块数；攒批槽配套 4096→1024。',
    '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);',
    '    const bool hpCap  = ((qs1 - qs0) * a.k <= (int64_t)1024);   // 形状无关：只问"这一 chunk 装得进 1024 槽吗"',
    '    const bool hpShape = FP16 && (DD == 2) && (!a.seg) && (!a.ignSame) && (!segGate) && hpCap &&',
    '                         (a.r2 > 1.0e-4f) && (a.r2 <= 6.0e4f);',
    '    const int64_t NB  = hpShape ? (int64_t)4096',
    '                      : (((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512',
    '                                                             : (int64_t)GrdChunk<DD>::NB);',
    '    const float hpR2S = a.r2 * 1.01f + 1.0e-6f;                  // 前筛阈值：比真 r² 宽 1%',
    '    const uint32_t hpLoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);  // 「确定命中」带（与 Tile4 的 v2047 同值）',
]

D = [
    '    const uint32_t ubEnd = cur;',
    '    // [v2583-c3beat · 机制 2/3] 块宽 4096 ⇒ ubEnd≈163 KB，4096 槽写缓冲会顶穿 188 KB ⇒ 该路只给 1024 槽（其余路径不变）',
    '    const int64_t wslot = hpShape ? (int64_t)1024 : (int64_t)4096;',
    '    const uint32_t oW0 = (ubEnd + 63u) & ~63u;',
    '    const uint32_t oW1 = oW0 + (uint32_t)(wslot * 8);',
    '    const uint32_t wEnd = oW1 + (uint32_t)(wslot * 8);',
    '    if (ubEnd > (188u * 1024u)) { return false; }',
    '    const bool wOK = (wEnd <= (188u * 1024u));',
]

E = [
    '    // [v2583-c3beat] 半平面零新增 UB：c0h/c1h 借 rawH（Cast 之后已死，且下一块必重载）、d2h 借 d2、tth 借 tt（先于 sel 写入）',
    '    LocalTensor<half>     c0h (TPosition::VECCALC, oRAWH, (uint32_t)NB);',
    '    LocalTensor<half>     c1h (TPosition::VECCALC, (uint32_t)(oRAWH + (uint32_t)(NB * 2)), (uint32_t)NB);',
    '    LocalTensor<half>     d2h (TPosition::VECCALC, oD2, (uint32_t)NB);',
    '    LocalTensor<half>     tth (TPosition::VECCALC, oTT, (uint32_t)NB);',
    '    LocalTensor<int32_t>  d2i (TPosition::VECCALC, oD2, (uint32_t)NB);   // d2h 的 32 位视图（RadiusBandHit 用）',
]

F = [
    '        bool bs = wOK && (nslot <= wslot) && (a0 <= sbase) && (b0 >= sbase + nslot) &&',
    '                  (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&',
    '                  (((nslot * 8) & 31) == 0) &&',
    '                  ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);',
    '        RadiusGridSink sk;',
    '        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)wslot);',
    '        sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)wslot);',
]

G = [
    '            // ===== [v2583-c3beat] 平面一次性降宽（每块一次，不随查询重复）=====',
    '            const bool hpOK = hpShape && RadiusHalfFast<half>::value && (al > 0u);',
    '            if (hpOK) {',
    '                RadiusHalfPlane<half>(c0h, c0, al);',
    '                RadiusHalfPlane<half>(c1h, c1, al);',
    '            }',
    '',
]

H = [
    '                if (hpOK) {',
    '                    RadiusHalfChain<half>(d2h, tth, c0h, c1h,',
    '                        RadiusHalfFromFloat<half>(-yy0), RadiusHalfFromFloat<half>(-yy1),',
    '                        RadiusHalfFromFloat<half>(hpR2S), al, mk8);',
    '                } else {',
    '                Adds(d2, c0, -yy0, al);',
    '                Mul(d2, d2, d2, al);',
    '                Adds(tt, c1, -yy1, al);',
    '                Mul(tt, tt, tt, al);',
    '                Add(d2, d2, tt, al);',
    '                if (DD == 3) {',
    '                    Adds(tt, c2, -yy2, al);',
    '                    Mul(tt, tt, tt, al);',
    '                    Add(d2, d2, tt, al);',
    '                }',
    '                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);',
    '                }',
]

HIT = ('if ((!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), '
       '(uint32_t)(g - nbase), a.r2, yy0, yy1)) { RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); }')
I1 = ['                            ' + HIT + ' ++cntq;']
I2 = ['                            ' + HIT]

EDITS = [
    ('replace', 822, 824, C),
    ('replace', 850, 857, D),
    ('insert', 874, 874, E),
    ('replace', 975, 981, F),
    ('insert', 1122, 1122, G),
    ('replace', 1135, 1145, H),
    ('replace', 1178, 1178, I1),
    ('replace', 1180, 1180, I1),
    ('replace', 1184, 1184, I2),
    ('insert', 151, 151, B),
    ('insert', 75, 75, A),
    ('replace', 1245, 1245, ['            for (int64_t f = 0; f < nslot; f += wslot) {']),
    ('replace', 1247, 1247, ['                const int64_t len = (rem < wslot) ? rem : wslot;']),
]

if '--dry' in sys.argv:
    for kind, s, e, new in EDITS:
        print('== %s %d..%d  (%d 行 -> %d 行)' % (kind, s, e, e - s + 1, len(new)))
        for i in range(s, e + 1):
            print('  - %d: %r' % (i, L[i - 1]))
        for t in new:
            print('  + %r' % t)
    raise SystemExit(0)

L2 = list(L)
for kind, s, e, new in sorted(EDITS, key=lambda x: -x[1]):
    if kind == 'replace':
        L2[s - 1:e] = new
    else:
        L2[e:e] = new

out = '\n'.join(L2)
assert '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)

b = out.encode('utf-8')
print('WROTE %s  bytes=%d lines=%d md5=%s' % (P, len(b), out.count('\n') + 1, hashlib.md5(b).hexdigest()))
