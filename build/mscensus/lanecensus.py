# -*- coding: utf-8 -*-
"""mscensus · lane 普查：把 c4pool/laneprobe 的插桩挪到 c3 / c5 / c6（c4 作校准）。

只读 + 只计数：不改任何包本体、不改任何 build/ 既有脚本。
插桩（全部在内存里拼 TU）：
  ① 8 条逐元素算术 + Gather/CmpScalar/GatherMask/CreateVecIndex/Sort/MrgSort/Cast：
     调用次数 + 实际铺的 lane 数（按 op 分开记）。
  ② `PipeBarrier<P>` 按 P 分开计数（PIPE_V / PIPE_ALL / PIPE_S）。
  ③ 标量：UB GetValue/SetValue、GM GetValue（GlobalTensor）。
  ④ 臂路由：RunRange 里每个臂的"尝试次数"与"返回 true 次数"（判题形状下哪条臂真跑）。
  ⑤ CSR：csrok/csrno/poolg/spok + 每核 `Σnq==m`。

用法：python -X utf8 -B build/mscensus/lanecensus.py [包名] [--cases=c3,c4,c5,c6]
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = 'v2552-us4all'
WANT = None
for a in sys.argv[1:]:
    if a.startswith('--cases='):
        WANT = set(a.split('=', 1)[1].split(','))
    elif not a.startswith('-'):
        PKG = a
BN = 40

# ---------------- 计数器声明 ----------------
DECL = RS.DECL + (
    'static long long g_n_lane = 0;\n'
    'static long long g_n_op[16] = {0};\n'
    'static long long g_n_opl[16] = {0};\n'
    'static long long g_n_gl = 0;\n'
    'static long long g_bar[4] = {0};\n'
    'static long long g_arm[12] = {0};\n'
    'static long long g_armhit[12] = {0};\n'
    'static long long g_n_getgm = 0;\n'
)

DUMP = RS.DUMP + (
    '\nnamespace { struct MsDump { ~MsDump() {\n'
    '    fprintf(stderr, "LANE total=%lld vec=%lld gath=%lld gmsk=%lld cmp=%lld cvi=%lld dc=%lld\\n",\n'
    '        g_n_lane, g_n_vec, g_n_gath, g_n_gmsk, g_n_cmp, g_n_cvi, g_n_dc);\n'
    '    fprintf(stderr, "OPN");\n'
    '    for (int i = 0; i < 16; ++i) { fprintf(stderr, " %lld", g_n_op[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '    fprintf(stderr, "OPL");\n'
    '    for (int i = 0; i < 16; ++i) { fprintf(stderr, " %lld", g_n_opl[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '    fprintf(stderr, "BAR %lld %lld %lld %lld\\n", g_bar[0], g_bar[1], g_bar[2], g_bar[3]);\n'
    '    fprintf(stderr, "ARM");\n'
    '    for (int i = 0; i < 12; ++i) { fprintf(stderr, " %lld", g_arm[i]); }\n'
    '    fprintf(stderr, "\\nARMH");\n'
    '    for (int i = 0; i < 12; ++i) { fprintf(stderr, " %lld", g_armhit[i]); }\n'
    '    fprintf(stderr, "\\nGLANES gl=%lld getgm=%lld\\n", g_n_gl, g_n_getgm);\n'
    '} } g_ms_dump; }\n')

OPIDX = {'Duplicate': 0, 'Adds': 1, 'Muls': 2, 'Maxs': 3,
         'Mins': 4, 'Add': 5, 'Sub': 6, 'Mul': 7}
OPNAME = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul',
          'Gather', 'CmpScalar', 'GatherMask', 'CreateVecIndex',
          'Sort32x4', 'Sort32x3', 'MrgSort', 'Cast']

# ---------------- 臂路由锚点（每条都实测唯一）----------------
# 顺序 = 源码顺序；hit 计数器给"真正 return 掉本核"的臂。
ARMS = [
    ('SmallDirect', 'if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('QueryCells', 'if (a.bx == 1 && a.by == 1 && armWorth &&\n'
                   '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('UbDirect', 'if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('RunSegVec', 'if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('Tile4Scan_f32', 'if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('GridScan_f32', 'if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('VecGateScan_f32', 'RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'),
    ('Tile4Scan_f16', 'if (RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('GridScan_f16', 'if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('VecGateScan_f16', 'RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);'),
    ('RangeBlocked', 'RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'),
    ('ScanQuery', 'RadiusScanQuery<DD, FP16>(i, xb, xe, yb'),
]
ARMIDX = {nm: i for i, (nm, _) in enumerate(ARMS)}

# ---------------- shim 补丁 ----------------
ARITH = __import__('re').compile(
    r'^(inline void (Duplicate|Adds|Muls|Maxs|Mins|Add|Sub|Mul)'
    r'\(.*?, uint32_t count\) \{ )\+\+g_n_vec;$')


def patch_shim():
    sb, st = RS.SHIMBASE, RS.SHIMTXT
    out, n_arith = [], 0
    for ln in sb.split('\n'):
        m = ARITH.match(ln)
        if m:
            n_arith += 1
            oi = OPIDX[m.group(2)]
            out.append('%s++g_n_vec; __atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);'
                       ' __atomic_fetch_add(&g_n_op[%d], 1LL, __ATOMIC_RELAXED);'
                       ' __atomic_fetch_add(&g_n_opl[%d], (long long)count, __ATOMIC_RELAXED);'
                       % (m.group(1), oi, oi))
        else:
            out.append(ln)
    sb = '\n'.join(out)
    pairs = [
        ('    ++g_n_gath;   //',
         '    ++g_n_gath; __atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[8], 1LL, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_opl[8], (long long)count, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_gl, (long long)count, __ATOMIC_RELAXED);   //'),
        ('    ++g_n_vec; ++g_n_cmp;',
         '    ++g_n_vec; ++g_n_cmp; __atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[9], 1LL, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_opl[9], (long long)calCount, __ATOMIC_RELAXED);'),
        ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
         '    (void)srcMode; ++g_n_vec; ++g_n_gmsk;'
         ' __atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[10], 1LL, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_opl[10], (long long)calCount, __ATOMIC_RELAXED);'),
        ('    ++g_n_vec; ++g_n_cvi;',
         '    ++g_n_vec; ++g_n_cvi; __atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[11], 1LL, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_opl[11], (long long)calCount, __ATOMIC_RELAXED);'),
    ]
    for old, new in pairs:
        assert sb.count(old) == 1, 'SHIMBASE 补丁命中 %d: %r' % (sb.count(old), old[:50])
        sb = sb.replace(old, new)
    old = ('    ++g_n_vec;\n    for (int32_t i = 0; i < count; ++i)'
           ' { dst.p[i] = (T)(startValue + stride * (T)i); }')
    assert sb.count(old) == 1, 'ArithProgression 锚点 %d' % sb.count(old)
    sb = sb.replace(old, '    ++g_n_vec; __atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);'
                         ' __atomic_fetch_add(&g_n_opl[12], (long long)count, __ATOMIC_RELAXED);\n'
                         '    for (int32_t i = 0; i < count; ++i)'
                         ' { dst.p[i] = (T)(startValue + stride * (T)i); }')
    # 屏障：按 P 分开计
    oldbar = 'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }'
    assert sb.count(oldbar) == 1
    sb = sb.replace(oldbar,
                    'template <int32_t P> inline void PipeBarrier()'
                    ' { ++g_n_bar; __atomic_fetch_add(&g_bar[(P) < 4 ? (P) : 3], 1LL, __ATOMIC_RELAXED); }')
    # GM 标量读
    oldgm = 'T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }'
    assert sb.count(oldgm) == 1
    sb = sb.replace(oldgm, 'T GetValue(uint32_t i) const { ++g_n_get_gm;'
                           ' __atomic_fetch_add(&g_n_getgm, 1LL, __ATOMIC_RELAXED); return p[i]; }')
    # SHIMTXT 四个独立 `++g_n_vec;`
    tl = st.split('\n')
    spec = {90: ('repeatTimes * 32', 12), 121: ('repeatTimes * 32', 13),
            159: ('repeatTimes * 128', 14), 202: ('count', 15)}
    for ln_no, (expr, oi) in spec.items():
        i = ln_no - 1
        assert tl[i] == '    ++g_n_vec;', 'TXT L%d 实际是 %r' % (ln_no, tl[i])
        tl[i] = ('    ++g_n_vec; __atomic_fetch_add(&g_n_lane, (long long)(%s), __ATOMIC_RELAXED);'
                 ' __atomic_fetch_add(&g_n_op[%d], 1LL, __ATOMIC_RELAXED);'
                 ' __atomic_fetch_add(&g_n_opl[%d], (long long)(%s), __ATOMIC_RELAXED);'
                 % (expr, oi, oi, expr))
    st = '\n'.join(tl)
    print('[shim] 算术 %d 处 / 屏障按 P 分桶 / GM 标量读计数 / TXT 4 处' % n_arith)
    return sb, st


def patch_arms(core):
    for nm, anc in ARMS:
        n = core.count(anc)
        assert n == 1, '臂锚点 %s 命中 %d' % (nm, n)
        i = ARMIDX[nm]
        hit_counted = not anc.startswith('Radius')
        if nm in ('QueryCells',):
            new = ('__atomic_fetch_add(&g_arm[%d], 1LL, __ATOMIC_RELAXED); '
                   'if (a.bx == 1 && a.by == 1 && armWorth && '
                   'RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) '
                   '{ __atomic_fetch_add(&g_armhit[%d], 1LL, __ATOMIC_RELAXED); return; }' % (i, i))
        elif hit_counted:
            new = ('__atomic_fetch_add(&g_arm[%d], 1LL, __ATOMIC_RELAXED); '
                   '%s' % (i, anc.replace(
                       '{ return; }',
                       '{ __atomic_fetch_add(&g_armhit[%d], 1LL, __ATOMIC_RELAXED); return; }' % i)))
        else:
            # void 臂（VecGateScan / ScanQuery）：只计尝试
            new = ('__atomic_fetch_add(&g_arm[%d], 1LL, __ATOMIC_RELAXED); ' % i) + anc
        core = core.replace(anc, new)
    return core


def build_exe(pkg, sb, st):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    core = patch_arms(core)
    parts = [
        '// auto (build/mscensus/lanecensus.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tu = os.path.join(RS.OUTD, '_tu_msc_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_msc_%s.exe' % pkg)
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


# name, n, m, d, k, r, dtype, us(judge µs), note
CASES = [
    ('c3-n17515-m346-k64-f16', 17515,   346, 2, 64, 6.0, 'f16',  64.833, 'c3 · m<512 ⇒ CSR 不进（尺子 m）'),
    ('c3-n17515-m600-k64-f16', 17515,   600, 2, 64, 6.0, 'f16',  64.833, 'c3 · m>=512 ⇒ CSR 进'),
    ('c3-n17515-m1200-k64-f16', 17515, 1200, 2, 64, 6.0, 'f16',  64.833, 'c3 · m>=512 ⇒ CSR 进（大 m）'),
    ('c4-n24025-m7585-k64-f32', 24025,  7585, 2, 64, 6.0, 'f32', 424.223, 'c4 校准（应复现 28.92M lane）'),
    ('c5-n57344-m1515-k64-f16', 57344,  1515, 3, 64, 6.0, 'f16', 200.353, 'c5 判题形状（v2546 c5gate）'),
    ('c5-n57344-m2500-k64-f16', 57344,  2500, 3, 64, 6.0, 'f16', 200.353, 'c5 · 夹逼上沿（容量闸 2518 的下方）'),
    ('c5-n57344-m5100-k64-f16', 57344,  5100, 3, 64, 6.0, 'f16', 200.353, 'c5 · AGENTS§0.3 的 m≈5.1e3（容量闸上方）'),
    ('c6-n5184-m600-k17-f32',  5184,   600, 2, 17, 6.0, 'f32', 187.623, 'c6 · m<1024 ⇒ UbDirect 臂'),
    ('c6-n5184-m15232-k17-f32',  5184, 15232, 2, 17, 6.0, 'f32', 187.623, 'c6 · m>=1024 ⇒ CSR 臂'),
]


def main():
    sb, st = patch_shim()
    exe = build_exe(PKG, sb, st)
    print('%-27s %-4s %13s %9s %8s %8s %9s %8s' %
          ('case', 'ok', 'lane', 'vec', 'lane/vec', 'lane/n', 'lane/(q*n)', 'lane/q'))
    for (nm, n, m, d, k, r, dt, us, note) in CASES:
        if WANT and nm.split('-')[0] not in WANT:
            continue
        c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'msc_%s.txt' % nm)
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-27s CRASH %s' % (nm, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c)
        lane = vec = -1
        gl = 0
        opc = opl = bar = arm = armh = [0] * 16, [0] * 16, [0] * 4, [0] * 12, [0] * 12
        opc, opl, bar, arm, armh = [0] * 16, [0] * 16, [0] * 4, [0] * 12, [0] * 12
        getgm = 0
        for ln in (err or '').split('\n'):
            if ln.startswith('LANE '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if kv[0] == 'total':
                        lane = int(kv[1])
                    elif kv[0] == 'vec':
                        vec = int(kv[1])
            elif ln.startswith('OPN '):
                opc = [int(x) for x in ln[4:].split()]
            elif ln.startswith('OPL '):
                opl = [int(x) for x in ln[4:].split()]
            elif ln.startswith('BAR '):
                bar = [int(x) for x in ln[4:].split()]
            elif ln.startswith('ARM '):
                arm = [int(x) for x in ln[4:].split()]
            elif ln.startswith('ARMH '):
                armh = [int(x) for x in ln[5:].split()]
            elif ln.startswith('GLANES '):
                gl = int(ln[7:].split()[0].split('=')[1])
                getgm = int(ln[7:].split()[1].split('=')[1])
        pa = RS.parse_all(err)
        print('%-27s %-4s %13d %9d %8.1f %8.2f %9.4f %9.1f' %
              (nm, 'PASS' if ok else 'FAIL', lane, vec,
               (lane / float(vec) if vec > 0 else -1), lane / float(n),
               lane / float(m * n), lane / float(m)))
        print('    [CSR] csrok=%s csrno=%s poolg=%s spok=%s qsarm=%s | dc=%s gmsk=%s'
              % (pa.get('csrok'), pa.get('csrno'), pa.get('poolg'), pa.get('spok'),
                 pa.get('qsarm'), pa.get('dc'), pa.get('gmsk')))
        print('    [臂] ' + '  '.join('%s=%d/%d' % (nm2, armh[i], arm[i])
                                     for i, (nm2, _) in enumerate(ARMS) if arm[i] > 0))
        tot = float(sum(opc)) or 1.0
        rows = [(OPNAME[i], opc[i], opl[i]) for i in range(16) if opc[i] > 0]
        rows.sort(key=lambda x: -x[1])
        print('    [逐原语] 总调用 %d（40 核合计），lane 总 %d；宽度=lane/调用'
              % (sum(opc), sum(opl)))
        for nm3, cn, ln3 in rows:
            print('      %-14s %9d %5.1f%%  %6.0f 条/核  宽度 %7.1f  lane/核 %9.0f'
                  % (nm3, cn, 100.0 * cn / tot, cn / float(BN),
                     (ln3 / float(cn) if cn else 0), ln3 / float(BN)))
        gv, sv, dcc = int(pa.get('get') or 0), int(pa.get('set') or 0), int(pa.get('dcCalls') or 0)
        # shim 里向量原语一律直接 `dst.p[i]=src.p[i]`（不经过 GetValue/SetValue）⇒
        # `g_n_get/g_n_set` **就是**内核代码里的真标量访问，不需要减 Gather。
        res = gv + sv
        print('    [标量] get=%d set=%d ⇒ 真标量 %d（Gather 的 %d 次元素搬运不经过 GetValue，别减）'
              ' GM读=%d dcCalls=%d' % (gv, sv, res, gl, getgm, dcc))
        print('    [每核] 真标量 %.0f 次 ×7.4 = %.0f cycle ; GM 标量读 %.0f ×73 = %.0f cycle'
              % (res / float(BN), res / float(BN) * 7.4, getgm / float(BN), getgm / float(BN) * 73.0))
        print('    [屏障] V=%d ALL=%d S=%d 其他=%d（每核 V %.1f 道 ⇒ %.0f cycle @1.04）'
              % (bar[0], bar[1], bar[2], bar[3], bar[0] / float(BN), bar[0] / float(BN) * 1.04))
        if lane > 0 and vec > 0:
            cyc = us * 1800.0
            lpc = lane / float(BN)
            vpc = vec / float(BN)
            vcyc = lpc * 0.156
            scyc = res / float(BN) * 7.4
            gcyc = getgm / float(BN) * 73.0
            bcyc = bar[0] / float(BN) * 1.04
            print('    [时间分解/每核] 实测 %.0f cycle（%.3f µs @1.8GHz）' % (cyc, us))
            print('       向量 lane×0.156 = %.0f (%.1f%%) | UB标量×7.4 = %.0f (%.1f%%) | '
                  'GM标量×73 = %.0f (%.1f%%) | PIPE_V×1.04 = %.0f (%.1f%%) | 残差 = %.0f (%.1f%%)'
                  % (vcyc, 100 * vcyc / cyc, scyc, 100 * scyc / cyc, gcyc, 100 * gcyc / cyc,
                     bcyc, 100 * bcyc / cyc,
                     cyc - vcyc - scyc - gcyc - bcyc,
                     100 * (cyc - vcyc - scyc - gcyc - bcyc) / cyc))
        if not ok:
            print('    DIFF %s %s' % (msg, det))


if __name__ == '__main__':
    main()
