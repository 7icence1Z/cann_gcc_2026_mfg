# -*- coding: utf-8 -*-
"""laneprobe：量 c4 到底做了多少 lane-op —— 判 VERDICTS §20.4 那个病人的唯一缺失数。

只读 + 只计数，不改包本体、不改任何 build/ 既有脚本。
唯一新增计数器 g_n_lane：每个向量原语把自己的 count/calCount/repeatTimes 累进去。
用法：python -X utf8 -B build/laneprobe.py [包名]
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BN = 40

DECL4 = RS.DECL + (
    'static long long g_n_lane = 0;   // 向量原语实际铺的 lane 总数\n'
    '// [逐原语指令预算] 0..7 = 八条逐元素算术；8 Gather；9 CompareScalar；10 GatherMask；\n'
    '// 11 CreateVecIndex；12 Sort32(4参)；13 Sort32(3参)；14 MrgSort；15 Cast\n'
    'static long long g_n_op[16] = {0};\n'
    '// Gather 一共铺了多少 lane（用来扣掉 shim 标量模拟冒充的 get/set）\n'
    'static long long g_n_gl = 0;\n')

OPIDX = {'Duplicate': 0, 'Adds': 1, 'Muls': 2, 'Maxs': 3,
         'Mins': 4, 'Add': 5, 'Sub': 6, 'Mul': 7}
OPNAME = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul',
          'Gather', 'CmpScalar', 'GatherMask', 'CreateVecIndex',
          'Sort32x4', 'Sort32x3', 'MrgSort', 'Cast']

DUMP4 = RS.DUMP + (
    '\nnamespace { struct LaneDump { ~LaneDump() {\n'
    '    fprintf(stderr, "LANE total=%lld vec=%lld gath=%lld gmsk=%lld cmp=%lld cvi=%lld dc=%lld\\n",\n'
    '        g_n_lane, g_n_vec, g_n_gath, g_n_gmsk, g_n_cmp, g_n_cvi, g_n_dc);\n'
    '    fprintf(stderr, "OP0 %lld %lld %lld %lld %lld %lld %lld %lld "\n'
    '        "%lld %lld %lld %lld %lld %lld %lld %lld\\n",\n'
    '        g_n_op[0], g_n_op[1], g_n_op[2], g_n_op[3], g_n_op[4], g_n_op[5],\n'
    '        g_n_op[6], g_n_op[7], g_n_op[8], g_n_op[9], g_n_op[10], g_n_op[11],\n'
    '        g_n_op[12], g_n_op[13], g_n_op[14], g_n_op[15]);\n'
    '    fprintf(stderr, "GLANES gl=%lld\\n", g_n_gl);\n'
    '} } g_lane_dump; }\n')

# ---- 8 条逐元素算术：签名都以 `, uint32_t count) { ++g_n_vec;` 结尾 ----
_ARITH = re.compile(r'^(inline void (Duplicate|Adds|Muls|Maxs|Mins|Add|Sub|Mul)'
                    r'\(.*?, uint32_t count\) \{ )\+\+g_n_vec;$')


def patch_shim():
    sb, st = RS.SHIMBASE, RS.SHIMTXT
    out, n_arith = [], 0
    for ln in sb.split('\n'):
        m = _ARITH.match(ln)
        if m:
            n_arith += 1
            out.append('%s++g_n_vec; __atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);'
                       ' __atomic_fetch_add(&g_n_op[%d], 1LL, __ATOMIC_RELAXED);'
                       % (m.group(1), OPIDX[m.group(2)]))
        else:
            out.append(ln)
    sb = '\n'.join(out)

    # Gather / CompareScalar / GatherMask / CreateVecIndex / ArithProgression
    pairs = [
        ('    ++g_n_gath;   //',
         '    ++g_n_gath; __atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[8], 1LL, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_gl, (long long)count, __ATOMIC_RELAXED);   //'),
        ('    ++g_n_vec; ++g_n_cmp;',
         '    ++g_n_vec; ++g_n_cmp; __atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[9], 1LL, __ATOMIC_RELAXED);'),
        ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
         '    (void)srcMode; ++g_n_vec; ++g_n_gmsk;'
         ' __atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[10], 1LL, __ATOMIC_RELAXED);'),
        ('    ++g_n_vec; ++g_n_cvi;',
         '    ++g_n_vec; ++g_n_cvi; __atomic_fetch_add(&g_n_lane, (long long)calCount, __ATOMIC_RELAXED);'
         ' __atomic_fetch_add(&g_n_op[11], 1LL, __ATOMIC_RELAXED);'),
    ]
    applied = []
    for old, new in pairs:
        assert sb.count(old) == 1, 'BASE 补丁命中 %d 次: %r' % (sb.count(old), old[:50])
        sb = sb.replace(old, new)
        applied.append(old[:28])
    # ArithProgression 是 SHIMBASE 里唯一一行独立的 `    ++g_n_vec;`
    old = '    ++g_n_vec;\n    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (T)(startValue + stride * (T)i); }'
    assert sb.count(old) == 1, 'ArithProgression 锚点命中 %d' % sb.count(old)
    sb = sb.replace(old, '    ++g_n_vec; __atomic_fetch_add(&g_n_lane, (long long)count, __ATOMIC_RELAXED);\n'
                         '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (T)(startValue + stride * (T)i); }')
    applied.append('ArithProgression')

    # SHIMTXT：4 个独立 `    ++g_n_vec;`，按行号改（Sort32x2 / MrgSort / Cast）
    tl = st.split('\n')
    spec = {90: ('repeatTimes * 32', 12), 121: ('repeatTimes * 32', 13),
            159: ('repeatTimes * 128', 14), 202: ('count', 15)}
    for ln_no, (expr, oi) in spec.items():
        i = ln_no - 1
        assert tl[i] == '    ++g_n_vec;', 'TXT L%d 实际是 %r' % (ln_no, tl[i])
        tl[i] = ('    ++g_n_vec; __atomic_fetch_add(&g_n_lane, (long long)(%s), __ATOMIC_RELAXED);'
                 ' __atomic_fetch_add(&g_n_op[%d], 1LL, __ATOMIC_RELAXED);' % (expr, oi))
    st = '\n'.join(tl)
    assert st.count('g_n_lane') == 4, st.count('g_n_lane')
    assert sb.count('g_n_lane') == n_arith + 5, (sb.count('g_n_lane'), n_arith)
    print('[shim] 算术 %d 处 + %s + TXT 4 处' % (n_arith, ' / '.join(applied)))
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
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/laneprobe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL4, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP4,
    ]
    tu = os.path.join(RS.OUTD, '_tu_lane_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_lane_%s.exe' % pkg)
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
    print('%-28s %-4s %14s %10s %8s %9s %10s' %
          ('case', 'ok', 'lane', 'vec', 'lane/vec', 'lane/n', 'lane/(q*n)'))
    for (nm, n, m, d, k, r, dt, ign, same, us) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'lane_%s.txt' % nm)
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-28s CRASH %s' % (nm, (err or '')[-160:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c)
        lane = vec = -1
        gl = 0
        opv = None
        for ln in (err or '').split('\n'):
            if ln.startswith('LANE '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if kv[0] == 'total':
                        lane = int(kv[1])
                    elif kv[0] == 'vec':
                        vec = int(kv[1])
            elif ln.startswith('OP0 '):
                opv = [int(x) for x in ln[4:].split()]
            elif ln.startswith('GLANES '):
                gl = int(ln[7:].split('=')[1])
        pa = RS.parse_all(err)
        print('%-28s %-4s %14d %10d %8.1f %9.2f %10.4f' %
              (nm, 'PASS' if ok else 'FAIL', lane, vec,
               (lane / float(vec) if vec > 0 else -1),
               (lane / float(n) if n else -1),
               (lane / float(m * n) if m and n else -1)))
        print('    [LOCAL COUNT] csrok=%s csrno=%s nbatch=%s poolg=%s spok=%s dc=%s gmsk=%s'
              % (pa.get('csrok'), pa.get('csrno'), pa.get('nbatch'), pa.get('poolg'),
                 pa.get('spok'), pa.get('dc'), pa.get('gmsk')))
        if opv and sum(opv) > 0:
            tot = float(sum(opv))
            print('    [逐原语指令预算] 总计 %d 条（全局，40 核合计）' % int(tot))
            rows = sorted(zip(OPNAME, opv), key=lambda x: -x[1])
            for k_nm, v in rows:
                if v <= 0:
                    continue
                print('      %-17s %9d  %5.1f%%  %6.0f 条/核'
                      % (k_nm, v, 100.0 * v / tot, v / float(BN)))
        gv, sv, dcc = int(pa.get('get') or 0), int(pa.get('set') or 0), int(pa.get('dcCalls') or 0)
        if gv + sv > 0:
            raw = (gv + sv) / float(BN)
            res = (gv + sv - gl) / float(BN)
            print('    [标量账] gl=%d  get=%d set=%d dcCalls=%d'
                  % (gl, gv, sv, dcc))
            print('      每核 get+set=%.0f 次（%.0f cycle @7.4）; 扣掉 Gather 铺的 %d lane 后'
                  ' 真标量=%.0f 次 = %.0f cycle = %s 实测的 %.1f%%'
                  % (raw, raw * 7.4, gl, res, res * 7.4,
                     '占' if us else '', 100.0 * res * 7.4 / (us * 1800.0) if us else -1))
            print('      每核 DataCopyPad=%.1f 次（按 1317 cycle/2K-lane 块访问 ≈ %.0f cycle = %.1f%%）'
                  % (dcc / float(BN), dcc / float(BN) * 1317.0,
                     100.0 * dcc / float(BN) * 1317.0 / (us * 1800.0) if us else -1))
        if lane > 0 and vec > 0:
            cyc = us * 1800.0                       # judge cycle budget PER CORE
            lpc = lane / float(BN)                  # lane-ops per core
            vpc = vec / float(BN)                   # vector instructions per core
            print('    => 每核 lane=%.0f 指令=%.0f ; lane*0.156=%.0f cycle vs 实测 %.0f cycle/核'
                  ' => 向量占 %.1f%% ; 每指令 %.1f cycle（其中 lane 工作 %.1f）'
                  % (lpc, vpc, lpc * 0.156, cyc, 100.0 * lpc * 0.156 / cyc,
                     cyc / vpc, lpc * 0.156 / vpc))
        if not ok:
            print('    DIFF %s %s' % (msg, det))


if __name__ == '__main__':
    main()
