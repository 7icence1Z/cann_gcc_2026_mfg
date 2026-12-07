# -*- coding: utf-8 -*-
"""c4ops_probe：把 c4 的向量指令预算**按内核区段**拆开（Step-0 Q1/Q2 的判决性仪器）。

与 build/laneprobe.py 的区别：laneprobe 只给"全局总数"，本脚本利用内核里**已存在**的
`#ifdef RADIUS_PROBE` 钩子（`RadiusProbeHook(id, v)`），在每个钩子点给 `g_n_vec /
g_n_lane / g_n_get+g_n_set / g_n_dcc` 拍快照，按 (上一个钩子 → 这个钩子) 的转移分桶。
=> 每条转移 = 一段**真实内核代码区段**的 指令数 / lane / 标量访问 / DMA 调用。

只读 + 只计数：不改包本体（`ops/radius/<pkg>/**` 一个字节都不动），不改任何既有 build/ 脚本；
只在 build/v2202_suite/_out/ 下产 `_tu_zone_*.cpp` / `_zone_*.exe`。

用法：python -X utf8 -B build/c4ops_probe.py [包名]
"""
import io
import os
import re
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as RS  # noqa: E402
import laneprobe as LP   # 复用它的 shim 补丁（算术 8 处 + Gather/掩码/排序/Cast）

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2442-c4ops'
BN = 40

# ---- 钩子号 -> 语义（全部来自 ops/radius/v2335-us4-fma/op_kernel/radius.cpp 的行号）----
NAMES = {
    63: 'START',
    1: 'L4996 spOK=0 used', 2: 'L4996 spOK=1 used',
    3: 'L5580 st6 batch', 4: 'L5323 qsArm nhx', 5: 'L4946 real',
    6: 'L4997 qsArm used', 7: 'L5270 nhx(非spOK)',
    8: 'L4535 cidCache', 9: 'L4535 重算', 10: 'L4106 entry',
    11: 'L4936 cell qn', 12: 'L5144 nb>=8', 13: 'L5143 batch nb',
    14: 'L4380 G', 15: 'L4381 C', 16: 'L4308 gsC',
    20: 'L4189 DMA 对齐 ok', 21: 'L4190 DMA 对齐拒绝',
    22: 'L4975 nsl', 23: 'L4976 used>>3',
    30: 'L6069 薄路径 nq', 31: 'L6070 薄路径', 32: 'L6029 入口拒', 33: 'L5993 形状拒',
    34: 'L6036 零槽', 35: 'L6083 厚路径', 36: 'L6075 小路径拒',
}

def patch_local(sb, st):
    """给 shim 的全局计数器加 thread_local 镜像（40 线程共享一个全局计数器时，
    钩子窗口里读到的是"其它 39 核的进度" ⇒ 区段归因被污染；镜像后窗口=本核自己的 ops）。"""
    anc = 'static long long g_n_get_gm = 0;'
    assert sb.count(anc) == 1, '镜像插入锚点命中 %d' % sb.count(anc)
    sb = sb.replace(anc, anc + '\nstatic thread_local long long t_n_vec = 0, t_n_lane = 0,'
                                ' t_n_scal = 0, t_n_dcc = 0;   // [c4ops] 本核镜像')
    pairs = [('++g_n_vec;', '++g_n_vec; ++t_n_vec;'),
             ('++g_n_get;', '++g_n_get; ++t_n_scal;'),
             ('++g_n_set;', '++g_n_set; ++t_n_scal;'),
             ('++g_n_dcc;', '++g_n_dcc; ++t_n_dcc;')]
    for old, new in pairs:
        c0 = sb.count(old)
        assert c0 > 0, old
        sb = sb.replace(old, new)
    pat = re.compile(r'__atomic_fetch_add\(&g_n_lane, \(long long\)([^;]*?), __ATOMIC_RELAXED\);')
    sb, n1 = pat.subn(r'{ const long long _lq = (long long)(\1);'
                      r' __atomic_fetch_add(&g_n_lane, _lq, __ATOMIC_RELAXED); t_n_lane += _lq; }', sb)
    st, n2 = pat.subn(r'{ const long long _lq = (long long)(\1);'
                      r' __atomic_fetch_add(&g_n_lane, _lq, __ATOMIC_RELAXED); t_n_lane += _lq; }', st)
    assert n1 > 0 and n2 > 0, (n1, n2)
    print('[mirror] sb lane 补丁 %d 处 / txt %d 处' % (n1, n2))
    return sb, st


DECL = LP.DECL4 + (
    '// [c4ops] 区段桶：按 (上一个钩子 -> 这个钩子) 累计\n'
    'static long long g_r_vec[64 * 64], g_r_lane[64 * 64], g_r_scal[64 * 64],\n'
    '                 g_r_dcc[64 * 64], g_r_cnt[64 * 64];\n')

HOOK = r'''
// ---- [c4ops] 区段探针：内核在 `#ifdef RADIUS_PROBE` 下调 `RadiusProbeHook(id, v)` ----
//  shim 的计数器（g_n_vec/g_n_lane/g_n_get/g_n_set/g_n_dcc）都在 `namespace AscendC` 里 ⇒ 钩子也放进去
namespace AscendC {
static thread_local int t_zone_last = 63;
static thread_local long long t_zone_vec = 0, t_zone_lane = 0, t_zone_scal = 0, t_zone_dcc = 0;
static void RadiusProbeHook(int32_t id, int32_t v) {
    (void)v;
    if (id < 0 || id >= 63) { return; }
    const int ix = t_zone_last * 64 + id;
    const long long vv = t_n_vec, ll = t_n_lane, ss = t_n_scal, dd = t_n_dcc;
    __atomic_fetch_add(&g_r_vec[ix],  vv - t_zone_vec,   __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_r_lane[ix], ll - t_zone_lane,  __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_r_scal[ix], ss - t_zone_scal,  __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_r_dcc[ix],  dd - t_zone_dcc,   __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_r_cnt[ix],  1LL,               __ATOMIC_RELAXED);
    t_zone_vec = vv; t_zone_lane = ll; t_zone_scal = ss; t_zone_dcc = dd; t_zone_last = id;
}
}  // namespace AscendC
'''

DUMP = LP.DUMP4 + (
    '\nnamespace { struct ZoneDump { ~ZoneDump() {\n'
    '    for (int a = 0; a < 64; ++a) { for (int b = 0; b < 64; ++b) {\n'
    '        const int ix = a * 64 + b;\n'
    '        if (g_r_cnt[ix] == 0 && g_r_vec[ix] == 0 && g_r_lane[ix] == 0) { continue; }\n'
    '        fprintf(stderr, "ZONE %d %d %lld %lld %lld %lld %lld\\n", a, b,\n'
    '            g_r_cnt[ix], g_r_vec[ix], g_r_lane[ix], g_r_scal[ix], g_r_dcc[ix]);\n'
    '    } }\n'
    '    fprintf(stderr, "ZONETOT %lld %lld %lld %lld\\n", g_n_vec, g_n_lane,\n'
    '        g_n_get + g_n_set, g_n_dcc);\n'
    '} } g_zone_dump; }\n')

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
        '// auto (build/c4ops_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        HOOK,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', '#define RADIUS_PROBE 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tu = os.path.join(RS.OUTD, '_tu_zone_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_zone_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    import subprocess
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-6000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


def main():
    sb, st = LP.patch_shim()
    sb, st = patch_local(sb, st)
    exe = build_exe(PKG, sb, st)
    for (nm, n, m, d, k, r, dt, ign, same, us) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'zone_%s.txt' % nm)
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-28s CRASH %s' % (nm, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c)
        rows, tot = [], None
        for ln in (err or '').split('\n'):
            if ln.startswith('ZONE '):
                p = ln[5:].split()
                rows.append([int(x) for x in p])
            elif ln.startswith('ZONETOT '):
                tot = [int(x) for x in ln[8:].split()]
        print('=' * 108)
        print('%s   ok=%s   (%s)' % (nm, 'PASS' if ok else 'FAIL', det))
        if not tot:
            print('  没有区段数据（钩子未触发？）'); continue
        print('  ZONETOT  vec=%d lane=%d scal(get+set)=%d dcc=%d  (%d 核)'
              % (tot[0], tot[1], tot[2], tot[3], BN))
        print('  %-30s %7s %8s %9s %9s %8s %8s' %
              ('区段 (上一钩子 -> 本钩子)', '次数', '次/核', '指令/核', 'lane/核',
               '标量/核', 'DCC/核'))
        tv = max(1, tot[0])
        rows.sort(key=lambda x: -x[2])
        for a, b, cnt, vec, lane, scal, dcc in rows:
            print('  %-30s %7d %8.1f %9.1f %9.0f %8.0f %8.1f   %s'
                  % ('%d(%s) -> %d(%s)' % (a, NAMES.get(a, '?')[:12], b, NAMES.get(b, '?')[:12]),
                     cnt, cnt / float(BN), vec / float(BN), lane / float(BN),
                     scal / float(BN), dcc / float(BN),
                     '%.1f%% 指令' % (100.0 * vec / tv)))
        print('  --- 合并（每条转移）---')
        agg = {}
        for a, b, cnt, vec, lane, scal, dcc in rows:
            key = (a, b)
            o = agg.setdefault(key, [0, 0, 0, 0, 0])
            o[0] += cnt; o[1] += vec; o[2] += lane; o[3] += scal; o[4] += dcc
        print('  合计覆盖指令 %d / %d' % (sum(v[1] for v in agg.values()), tot[0]))


if __name__ == '__main__':
    main()
