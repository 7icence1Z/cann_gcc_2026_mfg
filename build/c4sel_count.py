# -*- coding: utf-8 -*-
"""c4sel_count：把 laneprobe 的 `vec` 拆成逐族指令数（Sort32/MrgSort/算术/GatherMask/Cast/Compare）。

只读 + 只计数；不改包本体、不改 build/ 里任何既有脚本。
新增计数器：8 条算术按族分开、Sort32/MrgSort 按调用数、Cast 两种。

用法：python -X utf8 -B build/c4sel_count.py [包名] [-n]
"""
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = 'v2335-us4-fma'
NOISE = False
args = [a for a in sys.argv[1:]]
if args:
    PKG = args[0]
if '-n' in args:
    NOISE = True
BN = 40

FAM = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul']

DECL4 = RS.DECL + 'static long long g_n_lane = 0;\n' + '''
static long long g_c_fam[8] = {0,0,0,0,0,0,0,0};
static long long g_c_gath = 0, g_c_cmp = 0, g_c_gmsk = 0, g_c_cvi = 0;
static long long g_c_s32 = 0, g_c_mrg = 0, g_c_s32rep = 0, g_c_mrgpairs = 0;
static long long g_c_castf = 0, g_c_casth = 0, g_c_apr = 0, g_c_red = 0;
static long long g_c_bar = 0;
'''

DUMP4 = RS.DUMP + ('''
namespace { struct CSelDump { ~CSelDump() {
    fprintf(stderr, "CSEL fam=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld gath=%lld cmp=%lld gmsk=%lld cvi=%lld "
            "s32=%lld s32rep=%lld mrg=%lld mrgpairs=%lld castf=%lld casth=%lld apr=%lld bar=%lld\\n",
        g_c_fam[0], g_c_fam[1], g_c_fam[2], g_c_fam[3], g_c_fam[4], g_c_fam[5], g_c_fam[6], g_c_fam[7],
        g_c_gath, g_c_cmp, g_c_gmsk, g_c_cvi, g_c_s32, g_c_s32rep, g_c_mrg, g_c_mrgpairs,
        g_c_castf, g_c_casth, g_c_apr, g_c_bar);
} } g_csel_dump; }
''')

_ARITH = re.compile(r'^(inline void (?:Duplicate|Adds|Muls|Maxs|Mins|Add|Sub|Mul)'
                    r'\(.*?, uint32_t count\) \{ )\+\+g_n_vec;$')


def patch_shim():
    sb = RS.SHIMBASE
    out, n_arith = [], 0
    for ln in sb.split('\n'):
        m = _ARITH.match(ln)
        if m:
            name = re.match(r'inline void (\w+)\(', ln).group(1)
            idx = FAM.index(name)
            n_arith += 1
            out.append('%s++g_n_vec; __atomic_fetch_add(&g_c_fam[%d], 1, __ATOMIC_RELAXED); '
                       '__atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);'
                       % (m.group(1), idx))
        elif ln.strip() == 'inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<float> &src, float scalar,':
            out.append(ln)
        else:
            out.append(ln)
    sb = '\n'.join(out)
    # 单行计数器（各恰好一次）
    one = [
        ('    ++g_n_gath;   //', '    ++g_n_gath; __atomic_fetch_add(&g_c_gath, 1, __ATOMIC_RELAXED); '
                                '__atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);   //'),
        ('    ++g_n_vec; ++g_n_cmp;', '    ++g_n_vec; ++g_n_cmp; __atomic_fetch_add(&g_c_cmp, 1, __ATOMIC_RELAXED); '
                                      '__atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'),
        ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;', '    (void)srcMode; ++g_n_vec; ++g_n_gmsk; __atomic_fetch_add(&g_c_gmsk, 1, __ATOMIC_RELAXED); '
                                                      '__atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'),
        ('    ++g_n_vec; ++g_n_cvi;', '    ++g_n_vec; ++g_n_cvi; __atomic_fetch_add(&g_c_cvi, 1, __ATOMIC_RELAXED); '
                                      '__atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'),
    ]
    for old, new in one:
        assert sb.count(old) == 1, 'anchor %d: %r' % (sb.count(old), old[:50])
        sb = sb.replace(old, new)
    # 两条 Cast（float<-half 在第 198，half<-float 在第 203 一段）
    for ln_no in (198, 203):
        pass
    lines = sb.split('\n')
    # 用文本锚点代替行号
    sb = sb.replace('inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {',
                    'inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    ++g_c_casth;')
    sb = sb.replace('inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {',
                    'inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    ++g_c_casth;')
    sb = sb.replace('template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }',
                    'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; __atomic_fetch_add(&g_c_bar, 1, __ATOMIC_RELAXED); }')
    # ArithProgression
    old = '    ++g_n_vec;\n    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (T)(startValue + stride * (T)i); }'
    assert sb.count(old) == 1
    sb = sb.replace(old, '    ++g_n_vec; __atomic_fetch_add(&g_c_apr, 1, __ATOMIC_RELAXED); __atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);\n'
                         '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (T)(startValue + stride * (T)i); }')
    assert sb.count('g_n_lane') > 0

    st = RS.SHIMTXT
    tl = st.split('\n')
    spec = {90: ('g_c_s32', 'repeatTimes'), 121: ('g_c_s32', 'repeatTimes'),
            159: ('g_c_mrg', '1'), 202: ('g_c_castf', 'count')}
    for ln_no, (cnt, expr) in spec.items():
        i = ln_no - 1
        assert tl[i] == '    ++g_n_vec;', 'TXT L%d = %r' % (ln_no, tl[i])
        tl[i] = ('    ++g_n_vec; __atomic_fetch_add(&%s, 1, __ATOMIC_RELAXED); __atomic_fetch_add(&g_n_lane, (long long)(%s)*32, __ATOMIC_RELAXED);'
                 % (cnt, expr)) if ln_no != 159 else \
                ('    ++g_n_vec; __atomic_fetch_add(&%s, 1, __ATOMIC_RELAXED); __atomic_fetch_add(&g_n_lane, (long long)128, __ATOMIC_RELAXED);' % cnt)
    st = '\n'.join(tl)
    return sb, st


CASES = [
    ('c4-n24025-m7585-k64-f32',  24025,  7585, 2, 64, 6.0, 'f32', 0, False, 424.375),
    ('c6-n5184-m15232-k17-f32',   5184, 15232, 2, 17, 6.0, 'f32', 0, False, 185.147),
]


def build_exe(pkg, sb, st):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'INJ anchor %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4sel_count.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL4, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP4,
    ]
    tu = os.path.join(RS.OUTD, '_tu_csel_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_csel_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


def main():
    sb, st = patch_shim()
    exe = build_exe(PKG, sb, st)
    for (nm, n, m, d, k, r, dt, ign, same, us) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'csel_%s.txt' % nm)
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-28s CRASH %s' % (nm, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c)
        lane = vec = -1
        cs = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('LANE '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if kv[0] == 'total':
                        lane = int(kv[1])
                    elif kv[0] == 'vec':
                        vec = int(kv[1])
            if ln.startswith('CSEL '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if kv[0] == 'fam':
                        for i2, v2 in enumerate(kv[1].split(',')):
                            cs['fam:' + FAM[i2]] = int(v2)
                    else:
                        cs[kv[0]] = int(kv[1])
        pa = RS.parse_all(err)
        print('=' * 100)
        print('%-28s %s  lane=%d vec=%d  (per-core: lane=%.0f vec=%.1f)'
              % (nm, 'PASS' if ok else 'FAIL', lane, vec, lane / float(BN), vec / float(BN)))
        print('    [LOCAL] csrok=%s csrno=%s poolg=%s spok=%s gmsk=%s'
              % (pa.get('csrok'), pa.get('csrno'), pa.get('poolg'), pa.get('spok'), pa.get('gmsk')))
        tot = 0
        for kk2 in sorted(cs, key=lambda z: -cs[z]):
            if cs[kk2] <= 0:
                continue
            tot += cs[kk2]
            print('    %-12s %8d   /核 %8.1f' % (kk2, cs[kk2], cs[kk2] / float(BN)))
        print('    %-12s %8d   (sum of tracked)' % ('TRACKED', tot))
        if not ok:
            print('    DIFF %s %s' % (msg, det))


if __name__ == '__main__':
    main()
