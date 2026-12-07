# -*- coding: utf-8 -*-
"""coarse_probe: 检验「格子粗化把 al 从 256 抬到 ~1024 ⇒ 向量 op 缩 4 倍」这条推论。

只读 ops/ 内的包 + 复用 build/v2202_suite 的冻结 shim / 驱动；**不改任何既有文件**。
唯一旋钮 = `RadiusGlobalCSR` 里 D=2/k<=64 档的格数阶梯
  `const int32_t gsC[5] = {32, 24, 16, 12, 8};`   (op_kernel/radius.cpp  L4461)
  ⇒ 格边长 `h = max(span/Gs, r)`（L4658 `const float c = span / (float)G;`）
  把 5 档全设成同一个 GN 即「强制 G=GN」：GN=32 是父包 c4 的选中档。

量：
  * 池长 al64 直方（al64>>6，末桶 >=17）  ← 粗化的直接后果
  * qn 直方 / Σqn（必须 == m）/ 格数
  * vec 总 op（STAT，已改成原子加）、8 条算术按族、gath/cmp/gmsk/cvi
  * PIPE_ALL / PIPE_V 分开计
  * Sort32 / MrgSort 调用数与 pairs（SORT 行）

用法：
  python -X utf8 -B build/coarse/coarse_probe.py [pkg] [G1,G2,...]
  默认 pkg=v2571-yub，GN ∈ {32}
"""
import io
import os
import re
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
OUTD = os.path.join(ROOT, 'build', 'coarse', '_out')
os.makedirs(OUTD, exist_ok=True)
# `_out/` 是全仓共用的临时目录（别的 agent 的 run_suite 会清空它）⇒ 本探针自带目录
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2571-yub'
GNS = ([int(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2 else [32])
BN = 40
K = 64
R = 6.0
NM = 'c4-n24025-m7585-k64-f32'
N = 24025
M = 7585
# 判题 c4 的父包读数（c4sel_count.py 口径，bn=40）—— 复现校验用
EXP = dict(csrok=40, gmsk=7585, cmp=1064, spok=1047, poolg=1047)

FAM = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul']

DECL = RS.DECL + (
    'static long long g_kk_cells = 0;      // qn>0 的格（40 核合计）\n'
    'static long long g_kk_qn = 0;         // Σ qn（必须 == m）\n'
    'static long long g_kk_qnh[9] = {0};   // qn 直方（末桶 = min(qn,8)）\n'
    'static long long g_kk_real = 0;       // Σ real（池内点数）\n'
    'static long long g_kk_alc[18] = {0};  // al64>>6 直方（末桶 >=17）\n'
    'static long long g_kk_pall = 0;       // PipeBarrier<PIPE_ALL>\n'
    'static long long g_kk_pv = 0;         // PipeBarrier<PIPE_V>\n'
    'static long long g_n_lane = 0;\n'
    'static long long g_c_fam[8] = {0,0,0,0,0,0,0,0};\n'
    'static long long g_c_gath = 0, g_c_cmp = 0, g_c_gmsk = 0, g_c_cvi = 0;\n'
    'static long long g_c_bar = 0;\n'
)

DUMP = RS.DUMP + (
    '\nnamespace { struct CoarseDump { ~CoarseDump() {\n'
    '    fprintf(stderr, "CSEL fam=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld gath=%lld cmp=%lld '
    'gmsk=%lld cvi=%lld bar=%lld\\n",\n'
    '        g_c_fam[0], g_c_fam[1], g_c_fam[2], g_c_fam[3], g_c_fam[4], g_c_fam[5], g_c_fam[6], g_c_fam[7],\n'
    '        g_c_gath, g_c_cmp, g_c_gmsk, g_c_cvi, g_c_bar);\n'
    '    fprintf(stderr, "KHIST cells=%lld qn=%lld real=%lld pall=%lld pv=%lld\\n",\n'
    '        g_kk_cells, g_kk_qn, g_kk_real, g_kk_pall, g_kk_pv);\n'
    '    fprintf(stderr, "QNH");\n'
    '    for (int i = 0; i < 9; ++i) { fprintf(stderr, " %lld", g_kk_qnh[i]); }\n'
    '    fprintf(stderr, "\\nALC");\n'
    '    for (int i = 0; i < 18; ++i) { fprintf(stderr, " %lld", g_kk_alc[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '} } g_coarse_dump; }\n'
)

_GS = '            const int32_t gsC[5] = {32, 24, 16, 12, 8};'

INJ = list(RS.INJ) + [
    # 1) qn>0 的格 + Σqn + qn 直方
    ('        const int32_t qn  = qHi - qLo;                 // 本核在该格要处理的查询数',
     '        const int32_t qn  = qHi - qLo;\n'
     '        if (qn > 0) { __atomic_fetch_add(&g_kk_cells, 1, __ATOMIC_RELAXED);\n'
     '                      __atomic_fetch_add(&g_kk_qn, (long long)qn, __ATOMIC_RELAXED);\n'
     '                      __atomic_fetch_add(&g_kk_qnh[qn < 8 ? qn : 8], 1, __ATOMIC_RELAXED); }'),
    # 2) 池长 al64 直方 + Σreal
    ('        const int32_t al64 = (used + 63) & ~63;',
     '        const int32_t al64 = (used + 63) & ~63;\n'
     '        if (real > 0) { __atomic_fetch_add(&g_kk_real, (long long)real, __ATOMIC_RELAXED);\n'
     '                        __atomic_fetch_add(&g_kk_alc[(al64 >> 6) > 17 ? 17 : (al64 >> 6)], 1, '
     '__ATOMIC_RELAXED); }'),
]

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
        else:
            out.append(ln)
    sb = '\n'.join(out)
    assert n_arith == 8, '算术族只命中 %d/8' % n_arith
    one = [
        ('    ++g_n_gath;   //', '    ++g_n_gath; __atomic_fetch_add(&g_c_gath, 1, __ATOMIC_RELAXED);   //'),
        ('    ++g_n_vec; ++g_n_cmp;', '    ++g_n_vec; ++g_n_cmp; __atomic_fetch_add(&g_c_cmp, 1, __ATOMIC_RELAXED);'),
        ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
         '    (void)srcMode; ++g_n_vec; ++g_n_gmsk; __atomic_fetch_add(&g_c_gmsk, 1, __ATOMIC_RELAXED);'),
        ('    ++g_n_vec; ++g_n_cvi;', '    ++g_n_vec; ++g_n_cvi; __atomic_fetch_add(&g_c_cvi, 1, __ATOMIC_RELAXED);'),
    ]
    for old, new in one:
        assert sb.count(old) == 1, 'anchor %d: %r' % (sb.count(old), old[:50])
        sb = sb.replace(old, new)
    # `g_n_vec` 本身是裸 `++`，40 线程会丢更新 ⇒ 改成原子（相对比较才可信）
    sb = sb.replace('++g_n_vec;', '__atomic_fetch_add(&g_n_vec, 1, __ATOMIC_RELAXED);')
    # 屏障按通道分开计
    old = 'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }'
    new = ('template <int32_t P> inline void PipeBarrier() { ++g_n_bar; '
           '__atomic_fetch_add(&g_c_bar, 1, __ATOMIC_RELAXED);\n'
           '    if (P == PIPE_ALL) { __atomic_fetch_add(&g_kk_pall, 1, __ATOMIC_RELAXED); }\n'
           '    else if (P == PIPE_V) { __atomic_fetch_add(&g_kk_pv, 1, __ATOMIC_RELAXED); } }')
    assert sb.count(old) == 1
    sb = sb.replace(old, new)
    return sb


def build_exe(gn):
    sb = patch_shim()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    assert core.count(_GS) == 1, 'gsC 锚点 %d 次' % core.count(_GS)
    core = core.replace(_GS, '            const int32_t gsC[5] = {%d, %d, %d, %d, %d};'
                        % (gn, gn, gn, gn, gn))
    for old, new in INJ:
        n = core.count(old)
        assert n == 1, 'INJ anchor %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/coarse/coarse_probe.py)  pkg=%s GN=%d' % (PKG, gn),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_coarse_g%d.cpp' % gn)
    exe = os.path.join(OUTD, '_coarse_g%d.exe' % gn)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed GN=%d' % gn)
    return exe, time.monotonic() - t0


def parse_kv(err, prefix):
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith(prefix):
            for it in ln[len(prefix):].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d[kv[0]] = ([int(x) for x in kv[1].split(',')] if ',' in kv[1]
                                else int(kv[1]))
    return d


def parse_hist(err, tag):
    for ln in (err or '').split('\n'):
        if ln.startswith(tag):
            return [int(x) for x in ln[len(tag):].split()]
    return []


def main():
    src = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
    raw_src = io.open(src, 'rb').read()
    print('pkg=%s  radius.cpp %d B  md5 %s  CRLF %d'
          % (PKG, len(raw_src), zlib.crc32(raw_src) & 0xFFFFFFFF, raw_src.count(b'\r\n')))
    print('fixture: %s n=%d m=%d d=2 k=%d r=%.1f half=400 seed=crc32+7 bn=%d'
          % (NM, N, M, K, R, BN))
    print('旋钮: op_kernel/radius.cpp L4461 gsC[5] 全设成 GN（GN=32 = 父包 c4 选中档）')
    print('=' * 118)

    c = ab.case_of(NM, N, M, 2, K, R, ign=False, dtype='f32',
                   seed=(zlib.crc32(NM.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]

    rows = []
    for gn in GNS:
        exe, dts = build_exe(gn)
        t0 = time.monotonic()
        out = os.path.join(OUTD, 'coarse_%s_g%d.txt' % (NM, gn))
        raw, err = ab.run(exe, c, out, BN)
        dtr = time.monotonic() - t0
        if raw is None:
            print('GN=%-3d CRASH %s' % (gn, (err or '')[-300:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        pa = RS.parse_all(err)
        cs = parse_kv(err, 'CSEL ')
        kh = parse_kv(err, 'KHIST ')
        qnh = parse_hist(err, 'QNH')
        alc = parse_hist(err, 'ALC')
        rows.append((gn, ok, msg, det, pa, cs, kh, qnh, alc, dts, dtr))
        print('GN=%-3d  G=%-3d C=%-4d  golden=%s  编译%.1fs 跑%.1fs'
              % (gn, gn, (gn * gn + 7) & ~7, 'PASS' if ok else ('FAIL ' + str(msg)),
                 dts, dtr))
        print('   csrok=%-3s csrno=%-3s spok=%-5s poolg=%-5s qsarm=%-4s gmsk=%-5s cmp=%-5s'
              % (pa.get('csrok'), pa.get('csrno'), pa.get('spok'), pa.get('poolg'),
                 pa.get('qsarm'), cs.get('gmsk'), cs.get('cmp')))
        if pa.get('gmsk') != cs.get('gmsk'):
            print('   ⚠ ST3 的 g_n_gmsk=%s / g_n_cmp=%s 是**非原子全局量**，40 线程丢更新；'
                  '以下一律用原子口径 g_c_*' % (pa.get('gmsk'), pa.get('cmp')))
        print('   cells=%-5d Σqn=%-6d (m=%d %s)  Σreal=%-6d  al64/格=%.1f  real/格=%.1f'
              % (kh.get('cells', -1), kh.get('qn', -1), M,
                 'OK' if kh.get('qn') == M else '**MISMATCH**', kh.get('real', -1),
                 kh.get('real', 0) / float(max(kh.get('cells', 1), 1)),
                 kh.get('real', 0) / float(max(kh.get('cells', 1), 1))))
        print('   qn直方 [0..7,>=8] = %s'
              % ' '.join('%d:%d' % (i, v) for i, v in enumerate(qnh) if v))
        print('   al64直方 = %s'
              % ' '.join('%d:%d' % (i * 64, v) for i, v in enumerate(alc) if v))
        print('   vec=%-6s (Σfam=%-6d) PIPE_ALL=%-5s PIPE_V=%-6s Sort32=%-5s mrg=%-4s mpairs=%-6s'
              % (pa.get('vec'), sum(cs.get('fam', []) or [0]),
                 kh.get('pall'), kh.get('pv'), pa.get('sort32'), pa.get('mrg'),
                 pa.get('mpairs')))
        fam = cs.get('fam') or [0] * 8
        print('   fam: %s'
              % ' '.join('%s=%d' % (FAM[i], fam[i]) for i in range(8) if i < len(fam) and fam[i]))
        print('   gath=%-6s cmp=%-5s gmsk=%-5s cvi=%-5s bar=%-5s calib=%-4s spcal=%-5s'
              % (cs.get('gath'), cs.get('cmp'), cs.get('gmsk'), cs.get('cvi'),
                 cs.get('bar'), pa.get('calib'), pa.get('spcal')))
        if not ok:
            print('   DIFF %s %s' % (msg, det))
        print('-' * 118)

    if rows:
        base = rows[0]
        print('相对 GN=%d 的比值（父包 c4）：' % base[0])
        print('%-6s %-8s %-8s %-8s %-9s %-8s %-8s %-8s %-8s'
              % ('GN', 'vec', 'PIPE_ALL', 'PIPE_V', 'Sort32', 'mrg', 'Duplicate', 'cells', 'al64均'))
        for (gn, ok, msg, det, pa, cs, kh, qnh, alc, dts, dtr) in rows:
            tot = sum(alc)
            almean = (sum(i * 64 * v for i, v in enumerate(alc)) / float(tot)) if tot else 0.0
            fam = cs.get('fam') or [0]
            print('%-6d %-8.2f %-8.2f %-8.2f %-8.2f %-8.2f %-8.2f %-8.2f %-8.1f'
                  % (gn, pa.get('vec', 0) / float(max(base[4].get('vec', 1), 1)),
                     kh.get('pall', 0) / float(max(base[6].get('pall', 1), 1)),
                     kh.get('pv', 0) / float(max(base[6].get('pv', 1), 1)),
                     pa.get('sort32', 0) / float(max(base[4].get('sort32', 1), 1)),
                     pa.get('mrg', 0) / float(max(base[4].get('mrg', 1), 1)),
                     fam[0] / float(max((base[5].get('fam') or [1])[0], 1)),
                     kh.get('cells', 0) / float(max(base[6].get('cells', 1), 1)), almean))
        print('（粗化倍率 = al64 均值比；cells 比 = 每查询要扫的格数比）')
        print('=' * 118)
        # 预登记口径的复现校验（只对 GN=32 有意义）
        g0 = dict(rows[0][4])
        g0.update(rows[0][5])          # 原子口径覆盖 cmp/gmsk/spok/poolg
        bad = [(k, g0.get(k), v) for k, v in EXP.items() if g0.get(k) != v]
        if bad:
            print('复现校验 GN=%d: **不符** %s' % (rows[0][0], bad))
        else:
            print('复现校验 GN=%d: **40/40 核 + gmsk/cmp/spok/poolg 逐项与父包读数相同**' % rows[0][0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
