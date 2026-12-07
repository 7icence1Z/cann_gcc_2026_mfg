# -*- coding: utf-8 -*-
"""v2583-c3beat 的**半精度分支专项 fixture**（本地 g++ + 伪 UB + 伪 AIV，只证语义与执行计数）。

为什么必须自建：`run_suite.py` / `uslean32` / `us4verify` 三道门都跑 `bn=1`，而本包的
`hpCap = ((qs1-qs0)*k <= 1024)` 在 `bn=1`、`m=346`、`k=64` 下恒假（346*64=22144）⇒ **三道门
一次也进不了新分支**（§9 ⑳ 的同型盲点）。本脚本按判题拓扑 `bn=40` 造 `D=2/fp16/k=64/
n=17515/m=346` 的 fixture，强制 `RadiusGridScan<2,true>` 的半精度分支真跑，并打印：

  q_hp/q_all   hpShape-true 的查询数 / 进入 GridScan 的查询总数（应等于 Σnq，也应等于 m）
  blk_hp/blk_f32  平面降宽次数（每核每块一次）
  ok40         40 个核里"至少一条查询走半精度链"的核数（判题拓扑要求 40/40）
  nb4k        `NB` 真的取到 4096 的次数（=块宽翻倍是否生效）
  wslot/ubEnd/wEnd  实际 UB 账（必须 ubEnd<wEnd<=188 KB）
  gold        与 `tools/radius_ref.py::golden` 的全量扫逐字节对拍

`--mut=cmple_ge` 在**内存里**把半精度链的比较方向翻成 `GE`（只改新分支 ⇒ 非对称变异），
期望判 WA；包文件一个字节不动（跑完打印 md5 自证）。

用法：
  python -X utf8 -B build/c3beat2/fixture.py
  python -X utf8 -B build/c3beat2/fixture.py --mut=cmple_ge
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import run_suite as rs  # noqa: E402

ab = rs.ab
PKG = 'v2583-c3beat'
KERN = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# =====================================================================
# ① 给**内存里的** shim 补 half 算术 + CompareScalar<half> + 执行计数
#    冻结文件（shim2dt.h / shim_sort.h）一个字节都不改；只拼字符串。
#    half 的 float 化转换**逐位照抄**桩里 Cast(half<-float) 的截断语义（自洽 + 保守：
#    截断只让 d²变小 ⇒ 前筛是超集，不会漏掉真命中）。
# =====================================================================
HALF_EXT = r'''
namespace AscendC {
// [v2583 fixture] 计数（只在本地桩里存在；判题机没有）
static long long g_c3_calls = 0;      // RadiusGridScan 进入次数
static long long g_c3_sumnq = 0;      // Σ(qs1-qs0)
static long long g_c3_qhp   = 0;      // 走半精度链的查询数
static long long g_c3_qf32  = 0;      // 走 fp32 链的查询数
static long long g_c3_blkhp = 0;      // 平面降宽（c0/c1 -> half）次数
static long long g_c3_blkf32= 0;
static long long g_c3_nb4k  = 0;      // NB 取到 4096 的次数
static long long g_c3_nb    = 0;      // 最近一次的 NB
static long long g_c3_ws    = 0;      // 最近一次的 wslot
static long long g_c3_ub    = 0;      // 最近一次的 ubEnd
static long long g_c3_we    = 0;      // 最近一次的 wEnd
static int g_c3_bid_enter[40] = {0};
static int g_c3_bid_hp[40]    = {0};
static long long g_c3_qc_try = 0;     // RadiusQueryCells 臂被尝试
static long long g_c3_ub_try = 0;     // RadiusUbDirect 臂被尝试
static long long g_c3_t4ok   = 0;     // RadiusTile4Scan 接管
static long long g_c3_t4no   = 0;     // RadiusTile4Scan 拒绝
static long long g_c3_rej    = 0;     // 复核拒绝数（前筛假阳性）
static long long g_c3_hput   = 0;     // 复核通过并真写槽

static inline uint16_t ShimF32ToHalfBits(float f) {   // 与 Cast(half<-float) 同语义（截断）
    if (f == 0.0f) { return 0u; }
    union { float f; uint32_t u; } cv;
    cv.f = f;
    const uint32_t s = (cv.u >> 16) & 0x8000u;
    const int32_t e = (int32_t)((cv.u >> 23) & 0xFFu) - 127;
    uint32_t m = cv.u & 0x7FFFFFu;
    if (e > 15) { return (uint16_t)(s | 0x7C00u); }
    if (e < -24) { return (uint16_t)s; }
    if (e < -14) {
        const uint32_t sh = (uint32_t)(-14 - e);
        m = (m | 0x800000u) >> (13u + sh);
        return (uint16_t)(s | m);
    }
    return (uint16_t)(s | ((uint32_t)(e + 15) << 10) | (m >> 13));
}
inline half ShimHalfOf(float f) { half h; h.bits = ShimF32ToHalfBits(f); return h; }
inline half operator+(half a, half b) { return ShimHalfOf(ShimHalfToFloat(a.bits) + ShimHalfToFloat(b.bits)); }
inline half operator-(half a, half b) { return ShimHalfOf(ShimHalfToFloat(a.bits) - ShimHalfToFloat(b.bits)); }
inline half operator*(half a, half b) { return ShimHalfOf(ShimHalfToFloat(a.bits) * ShimHalfToFloat(b.bits)); }
// CompareScalar 的 half 重载（位序与 float 版共用 ShimMaskBit）
inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<half> &src, half scalar,
                          CMPMODE m, uint32_t calCount) {
    ++g_n_vec; ++g_n_cmp;
    uint32_t *w32 = reinterpret_cast<uint32_t *>(dst.p);
    const uint32_t words = (calCount + 31u) / 32u;
    for (uint32_t w = 0; w < words; ++w) { w32[w] = 0u; }
    const float sv = ShimHalfToFloat(scalar.bits);
    for (uint32_t i = 0; i < calCount; ++i) {
        const float a = ShimHalfToFloat(src.p[i].bits);
        bool r = false;
        switch (m) {
            case CMPMODE::LT: r = (a <  sv); break;
            case CMPMODE::LE: r = (a <= sv); break;
            case CMPMODE::GT: r = (a >  sv); break;
            case CMPMODE::GE: r = (a >= sv); break;
            case CMPMODE::EQ: r = (a == sv); break;
            case CMPMODE::NE: r = (a != sv); break;
            default:          r = false;     break;
        }
        if (r) { w32[i >> 5] |= (1u << ShimMaskBit(i)); }
    }
}
}   // namespace AscendC
'''

rs.SHIMBASE = rs.SHIMBASE + '\n' + HALF_EXT

# =====================================================================
# ② 插桩锚点（全部在 v2583 的新增/邻近行上；命中次数必须 == 1）
# =====================================================================
rs.INJ = [
    ('    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);',
     '    __atomic_fetch_add(&g_c3_calls, 1, __ATOMIC_RELAXED);\n'
     '    __atomic_fetch_add(&g_c3_sumnq, (long long)(qs1 - qs0), __ATOMIC_RELAXED);\n'
     '    if (a.bid >= 0 && a.bid < 40) { __atomic_store_n(&g_c3_bid_enter[(int)a.bid], 1, __ATOMIC_RELAXED); }\n'
     '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'),
    ('    const uint32_t hpLoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);',
     '__atomic_store_n(&g_c3_nb, (long long)NB, __ATOMIC_RELAXED);\n'
     '    if (NB == (int64_t)4096) { __atomic_fetch_add(&g_c3_nb4k, 1, __ATOMIC_RELAXED); }\n'
     '    const uint32_t hpLoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);'),
    ('    if (ubEnd > (188u * 1024u)) { return false; }',
     '    __atomic_store_n(&g_c3_ub, (long long)ubEnd, __ATOMIC_RELAXED);\n'
     '    __atomic_store_n(&g_c3_we, (long long)wEnd, __ATOMIC_RELAXED);\n'
     '    __atomic_store_n(&g_c3_ws, (long long)wslot, __ATOMIC_RELAXED);\n'
     '    if (ubEnd > (188u * 1024u)) { return false; }'),
    ('\n            if (hpOK) {\n',
     '\n            if (hpOK) { __atomic_fetch_add(&g_c3_blkhp, 1, __ATOMIC_RELAXED); }'
     ' else { __atomic_fetch_add(&g_c3_blkf32, 1, __ATOMIC_RELAXED); }\n'
     '            if (hpOK) {\n'),
    ('\n                if (hpOK) {\n',
     '\n                if (hpOK) { __atomic_fetch_add(&g_c3_qhp, 1, __ATOMIC_RELAXED);'
     ' if (a.bid >= 0 && a.bid < 40) { __atomic_store_n(&g_c3_bid_hp[(int)a.bid], 1, __ATOMIC_RELAXED); } }'
     ' else { __atomic_fetch_add(&g_c3_qf32, 1, __ATOMIC_RELAXED); }\n'
     '                if (hpOK) {\n'),
    # ④ 路由证据：fp16 臂上三门前置臂谁被尝试、Tile4Scan 是否接管
    ('        if (a.bx == 1 && a.by == 1 && armWorth &&',
     '        if (armWorth) { __atomic_fetch_add(&g_c3_qc_try, 1, __ATOMIC_RELAXED); }\n'
     '        if (a.bx == 1 && a.by == 1 && armWorth &&'),
    ('        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '        __atomic_fetch_add(&g_c3_ub_try, 1, __ATOMIC_RELAXED);\n'
     '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('                if (RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '                { const bool _t4 = RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1);\n'
     '                  __atomic_fetch_add(_t4 ? &g_c3_t4ok : &g_c3_t4no, 1, __ATOMIC_RELAXED);\n'
     '                  if (_t4) { return; } }'),
    # 复核计数：与生产同语义（_hi ? 写槽+占槽 : 什么都不做），只多两个计数器（★ 3 处同形 ⇒ 走 MULTI）
]

# 同一段文本出现 N>1 次的插桩：`rs.build_exe` 的 INJ 断言 count==1，故在 extract_core 之后自己做
MULTI = [(
    'if ((!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), (uint32_t)(g - nbase), a.r2, yy0, yy1)) { RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }',
    '{ const bool _hi = (!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), (uint32_t)(g - nbase), a.r2, yy0, yy1);'
    ' if (!_hi) { __atomic_fetch_add(&AscendC::g_c3_rej, 1, __ATOMIC_RELAXED); }'
    ' else { __atomic_fetch_add(&AscendC::g_c3_hput, 1, __ATOMIC_RELAXED);'
    ' RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; } }', 3)]

rs.DUMP = (
    '\nnamespace { struct V2583Dump { ~V2583Dump() {\n'
    '    fprintf(stderr, "HP calls=%lld qhp=%lld qf32=%lld blkhp=%lld blkf32=%lld'
    ' sumnq=%lld nb4k=%lld nb=%lld ws=%lld ub=%lld we=%lld\\n",\n'
    '        AscendC::g_c3_calls, AscendC::g_c3_qhp, AscendC::g_c3_qf32,'
    ' AscendC::g_c3_blkhp, AscendC::g_c3_blkf32,\n'
    '        AscendC::g_c3_sumnq, AscendC::g_c3_nb4k, AscendC::g_c3_nb,'
    ' AscendC::g_c3_ws, AscendC::g_c3_ub, AscendC::g_c3_we);\n'
    '    int e = 0, h = 0;\n'
    '    for (int t = 0; t < 40; ++t) { e += AscendC::g_c3_bid_enter[t]; h += AscendC::g_c3_bid_hp[t]; }\n'
    '    fprintf(stderr, "HP2 enter=%d hp=%d\\n", e, h);\n'
    '    fprintf(stderr, "HP3 qc_try=%lld ub_try=%lld t4ok=%lld t4no=%lld csrok=%lld csrno=%lld\\n",\n'
    '        AscendC::g_c3_qc_try, AscendC::g_c3_ub_try, AscendC::g_c3_t4ok, AscendC::g_c3_t4no,\n'
    '        g_v2202_csr_ok, g_v2202_csr_no);\n'
    '    fprintf(stderr, "HP4 rej=%lld hput=%lld\\n", AscendC::g_c3_rej, AscendC::g_c3_hput);\n'
    '} } g_v2583_dump; }\n'
)

# =====================================================================
# ③ 变异体（只在内存里改 core 文本；非对称：只动新分支)
# =====================================================================
MUT = {
    'cmple_ge': [('CompareScalar(mk, d2h, hR, CMPMODE::LE, (int32_t)cnt);',
                  'CompareScalar(mk, d2h, hR, CMPMODE::GE, (int32_t)cnt);', 1)],
    'celloff': [('RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), (uint32_t)(g - nbase),',
                 'RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), (uint32_t)(g - nbase + 1),', 3)],
    # 「确定命中」带放宽 +2%：快路径过宽 ⇒ 假阳性被当真命中写出去（只影响新分支）
    'lobig': [('    if (db <= loBits) { return true; }', '    if (db <= 0xFFFFu) { return true; }', 1)],
    # 把修复前的「假阳性也占槽」形态装回去（★ 锚点是 MULTI 插桩后的文本）：
    'oldhole': [(
        'RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; } }',
        'RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); } ++cntq; }', 3)],
}

CASES = [
    # name                n      m    k    r   dtype  ign bx by  half  bn
    ('c3-judge-shape', 17515,  346,  64, 1.00, 'f16', 0, 1, 1, 400, 40),
    ('c3-dense-r4',    17515,  346,  64, 4.00, 'f16', 0, 1, 1, 400, 40),
    ('c3-tight-r05',   17515,  346,  64, 0.50, 'f16', 0, 1, 1, 400, 40),
    # 1% 前筛带**真的**产生假阳性：0.5 格点上 d²=1.0 的点落在 r=0.998 ⇒ r²=0.996004 的带内、但不是命中
    ('c3-fp-band',     17515,  346,  64, 0.998, 'f16', 0, 1, 1, 400, 40),
    ('c3-r0-empty',    17515,  346,  64, 0.00, 'f16', 0, 1, 1, 400, 40),
    ('c3-bn1-capoff',  17515,  346,  64, 1.00, 'f16', 0, 1, 1, 400, 1),
    ('c3-m1500-cap',   16540, 1500,  64, 1.00, 'f16', 0, 1, 1, 400, 40),
    ('route-k32-f16',  17515,  346,  32, 1.00, 'f16', 0, 1, 1, 400, 40),
    ('reg-c8-f16-by2',  4097,   40,   8, 1.00, 'f16', 0, 1, 2, 400, 40),
    ('reg-c2-f32-bx2',  4097,   40,   8, 1.00, 'f32', 0, 2, 2, 400, 40),
    ('reg-c3-f32-k64', 17515,  346,  64, 1.00, 'f32', 0, 1, 1, 400, 40),
]


def parse_hp(err):
    d = {}
    for ln in (err or '').split('\n'):
        pre = None
        for p in ('HP ', 'HP2 ', 'HP3 ', 'HP4 '):
            if ln.startswith(p):
                pre = p
                break
        if pre:
            for it in ln[len(pre):].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


def main(argv):
    mut = None
    for a in argv[1:]:
        if a.startswith('--mut='):
            mut = a.split('=', 1)[1]
    os.makedirs(rs.OUTD, exist_ok=True)

    b = io.open(KERN, 'rb').read()
    md5 = hashlib.md5(b).hexdigest()
    log('== v2583-c3beat 半精度分支 fixture ==')
    log('  kernel %s  %d B  md5 %s' % (KERN.replace(ROOT, '').lstrip('\\'), len(b), md5))
    log('  变异体: %s' % (mut if mut else '无（对照）'))

    # ★ MULTI：3 处同形的复核点插桩（INJ 的 count==1 断言装不下）——先于变异，变异看到的是插桩后的文本
    _orig_ec = ab.SIM.extract_core

    def multi_core(p):
        core = _orig_ec(p)
        for old, new, cnt in MULTI:
            assert core.count(old) == cnt, 'MULTI 锚点 %d/%d: %s' % (core.count(old), cnt, old[:60])
            core = core.replace(old, new)
        return core

    ab.SIM.extract_core = multi_core

    if mut:
        assert mut in MUT, '未知变异体 %s' % mut
        base_ec = ab.SIM.extract_core

        def mut_core(p, _m=MUT[mut]):
            core = base_ec(p)
            for old, new, cnt in _m:
                assert core.count(old) == cnt, '变异锚点 %d/%d: %s' % (core.count(old), cnt, old[:60])
                core = core.replace(old, new)
            return core

        ab.SIM.extract_core = mut_core

    exe, cdt = rs.build_exe(PKG, '_hp' + ('_' + mut if mut else ''))
    log('  编译 %.1f s  -> %s' % (cdt, exe.replace(ROOT, '').lstrip('\\')))
    log('')

    hdr = ('%-17s %3s %-6s %6s %6s %6s %6s %6s %5s %5s %6s %6s %5s %6s %6s %s' %
           ('case', 'bn', 'gold', 'q_hp', 'q_f32', 'blk_hp', 'blk_f32', 'sumnq', 'nb4k', 'nb', 'ubEnd', 'wEnd', 'ok40', 'rej', 'hput', 'route'))
    log(hdr)
    log('-' * len(hdr))
    nbad = 0
    for (nm, n, m, k, r, dt, ign, bx, by, hf, bn) in CASES:
        _, c = ab.case_of(nm, n, m, 2, k, r, ign=bool(ign), dtype=dt,
                          seed=(n * 7 + m * 13 + k) & 0xFFFF, same=False, bx=bx, by=by, half=hf)
        out = os.path.join(rs.OUTD, '_o_%s.txt' % nm)
        raw, err = ab.run(exe, c, out, bn=bn)
        hp = parse_hp(err)
        if raw is None:
            res = 'CRASH'
        else:
            ok, res, det = rs.cmp_gold(raw.decode('utf-8', 'replace'), c)
            if not ok:
                res = 'WA: ' + det
        if not res.startswith('OK'):
            nbad += 1
        route = 'csr %d/%d t4 %d/%d qc %d ub %d' % (
            hp.get('csrok', 0), hp.get('csrno', 0), hp.get('t4ok', 0), hp.get('t4no', 0),
            hp.get('qc_try', 0), hp.get('ub_try', 0))
        log('%-17s %3d %-6s %6s %6s %6s %6s %6s %5s %5s %6s %6s %5s %6s %6s %s' % (
            nm, bn, res if res.startswith('OK') else 'WA',
            hp.get('qhp', '-'), hp.get('qf32', '-'), hp.get('blkhp', '-'), hp.get('blkf32', '-'),
            hp.get('sumnq', '-'), hp.get('nb4k', '-'), hp.get('nb', '-'),
            hp.get('ub', '-'), hp.get('we', '-'),
            '%d/40' % hp.get('hp', 0) if bn == 40 else '-', hp.get('rej', '-'), hp.get('hput', '-'), route))
        if not res.startswith('OK'):
            log('      %s' % res)

    log('')
    log('反例 %d / %d' % (nbad, len(CASES)))
    b2 = io.open(KERN, 'rb').read()
    log('包文件 md5 复读: %s %s' % (hashlib.md5(b2).hexdigest(),
                                    '(未变，变异只在内存)' if hashlib.md5(b2).hexdigest() == md5 else '!! 变了 !!'))
    with io.open(os.path.join(ROOT, 'build', 'c3beat2', 'fixture%s.log' % ('_' + mut if mut else '')),
                 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if nbad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
