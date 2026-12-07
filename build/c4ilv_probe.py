# -*- coding: utf-8 -*-
"""c4ilv_probe：量 c4（`RadiusGlobalCSR<2,false>` 阶段 5）**每格走哪条臂**。

为什么需要它：阶段 5 的格内分支是三选一，三条臂的代价差 10~100 倍：
  ① `spOK` 整池排序 + 批处理向量臂（要求 `qn>=2 && real>=64 && al64<=nmax`）
  ② `qsArm` 逐查询 96-lane 小排序臂（要求 `qn<8 && al64>=512 && !ignSame`）
  ③ **fail-open 全量扫臂**：`for (int64_t j = 0; j < n && cnt < kk; ++j) RadiusLoadPoint(...)`
     —— 这是 `qn==1 且 al64<512` 时的唯一出路，每查询要逐点读 n 个 GM 标量。
⇒ 判题 c4 = 422 µs 是 763 875 cycle/核。若该核里有哪怕 1 条查询掉进 ③，
  光它就要 ≈ n×(2~3)×73 cycle（n=24k ⇒ 3.5M cycle）⇒ **③ 的次数是硬约束，必须为 0**。

本脚本只读 + 只计数（原子 RMW），不改包、不改任何既有 build/ 脚本。
用法：
  python -X utf8 -B build/c4ilv_probe.py [包名] [m1,m2,...] [n]
默认包 `v2335-us4-fma`，默认 `m ∈ {512,1024,1280,1600,3200,7585}`、`n=24576`。
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import numpy as np  # noqa: E402
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
MS = ([int(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2
      else [512, 1024, 1280, 1600, 3200, 7585])
N = int(sys.argv[3]) if len(sys.argv) > 3 else 24576
# ⚠️ 本目录只属于本探针：`RS.OUTD` 是**全仓共用**的 `_out/`，别的 agent 的
#    `run_suite.main()` 收尾会把整个 `_out/` 清空（本脚本已被清掉过一次 exe）
OUTD2 = os.path.join(ROOT, 'build', 'c4ilv_out')
BN = 40
K = 64
R = 6.0

# ---------------------------------------------------------------------------
# 计数器：全部 `__atomic_fetch_add`（40 核伪并发下非原子读-改-写会串味）
# ---------------------------------------------------------------------------
DECL5 = RS.DECL + (
    'static long long g_ilv_cell = 0;      // qn>0 的格（本核实处理格数，40 核合计）\n'
    'static long long g_ilv_qn = 0;        // Σ qn（必须 == m）\n'
    'static long long g_ilv_qnh[9] = {0};  // qn 直方（末桶 = min(qn,8)）\n'
    'static long long g_ilv_real = 0;      // Σ real（池内点数）\n'
    'static long long g_ilv_alc[18] = {0}; // al64>>6 直方（末桶 ≥17）\n'
    'static long long g_ilv_gate = 0;      // 过 (spOK||qsWant) 外闸的格数\n'
    'static long long g_ilv_nb = 0;        // Σ nb（批宽合计）\n'
    'static long long g_ilv_nbat = 0;      // 批数\n'
    'static long long g_ilv_fullcell = 0;  // 进 fail-open 全扫臂的格数\n'
    'static long long g_ilv_full = 0;      // 进 fail-open 全扫臂的查询数（必须 0）\n'
)

DUMP5 = RS.DUMP + (
    '\nnamespace { struct C4IlvDump { ~C4IlvDump() {\n'
    '    fprintf(stderr, "ILV cell=%lld qn=%lld real=%lld gate=%lld nb=%lld nbat=%lld '
    'fullcell=%lld full=%lld\\n",\n'
    '        g_ilv_cell, g_ilv_qn, g_ilv_real, g_ilv_gate, g_ilv_nb, g_ilv_nbat,\n'
    '        g_ilv_fullcell, g_ilv_full);\n'
    '    fprintf(stderr, "QNH");\n'
    '    for (int i = 0; i < 9; ++i) { fprintf(stderr, " %lld", g_ilv_qnh[i]); }\n'
    '    fprintf(stderr, "\\nALC");\n'
    '    for (int i = 0; i < 18; ++i) { fprintf(stderr, " %lld", g_ilv_alc[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '} } g_c4ilv_dump; }\n'
)

INJ5 = list(RS.INJ) + [
    # 1) qn>0 的格 + Σqn + qn 直方
    ('        const int32_t qn  = qHi - qLo;                 // 本核在该格要处理的查询数',
     '        const int32_t qn  = qHi - qLo;\n'
     '        if (qn > 0) { __atomic_fetch_add(&g_ilv_cell, 1, __ATOMIC_RELAXED);\n'
     '                      __atomic_fetch_add(&g_ilv_qn, (long long)qn, __ATOMIC_RELAXED);\n'
     '                      __atomic_fetch_add(&g_ilv_qnh[qn < 8 ? qn : 8], 1, __ATOMIC_RELAXED); }'),
    # 2) 池长 al64 直方 + Σreal
    ('        const int32_t al64 = (used + 63) & ~63;',
     '        const int32_t al64 = (used + 63) & ~63;\n'
     '        if (real > 0) { __atomic_fetch_add(&g_ilv_real, (long long)real, __ATOMIC_RELAXED);\n'
     '                        __atomic_fetch_add(&g_ilv_alc[(al64 >> 6) > 17 ? 17 : (al64 >> 6)], 1, __ATOMIC_RELAXED); }'),
    # 3) (spOK||qsWant) 外闸命中格数
    ('            const bool qsArm = qsWant && spCal && (spLeg96 != 0);',
     '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n'
     '            { __atomic_fetch_add(&g_ilv_gate, 1, __ATOMIC_RELAXED); }'),
    # 4) 批宽
    ('                    if (nb < 1) { nb = 1; }',
     '                    if (nb < 1) { nb = 1; }\n'
     '                    __atomic_fetch_add(&g_ilv_nb, (long long)nb, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_ilv_nbat, 1, __ATOMIC_RELAXED);'),
    # 5) fail-open 全扫臂：格数 + 查询数
    ('        } else if (real > 0) {',
     '        } else if (real > 0) {\n'
     '            __atomic_fetch_add(&g_ilv_fullcell, 1, __ATOMIC_RELAXED);'),
    ('                    for (int64_t j = 0; j < n && cnt < (int32_t)kk; ++j) {',
     '                    __atomic_fetch_add(&g_ilv_full, 1, __ATOMIC_RELAXED);\n'
     '                    for (int64_t j = 0; j < n && cnt < (int32_t)kk; ++j) {'),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点命中 %d: %s' % (drv.count(old), old[:60])
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg,
                                            'op_kernel', 'radius.cpp'))
    for old, new in INJ5:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4ilv_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL5, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP5,
    ]
    os.makedirs(RS.OUTD, exist_ok=True)
    tu = os.path.join(RS.OUTD, '_tu_c4ilv_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_c4ilv_%s.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stderr.write((r.stdout or '') + (r.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    print('[build] %s' % exe)
    return exe


def parse5(err):
    d = RS.parse_all(err)
    for ln in (err or '').split('\n'):
        if ln.startswith('ILV '):
            for it in ln[4:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d['ilv_' + kv[0]] = int(kv[1])
        elif ln.startswith('QNH '):
            d['qnh'] = [int(x) for x in ln[4:].split()]
        elif ln.startswith('ALC '):
            d['alc'] = [int(x) for x in ln[4:].split()]
    return d


def main():
    exe = build_exe(PKG)
    print('pkg=%s  n=%d  k=%d  r=%.1f  bn=%d' % (PKG, N, K, R, BN))
    print('%-8s %-4s %6s %6s %6s %7s %6s %5s %6s %6s %8s %9s'
          % ('m', 'ok', 'cell', 'Σqn', 'gate', 'poolg', 'spok', 'qsarm', 'nb', 'nbat',
             'full(q)', 'real/cell'))
    for m in MS:
        nm = 'c4-n%d-m%d' % (N, m)
        c = ab.case_of(nm, N, m, 2, K, R, ign=False, dtype='f32',
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'c4ilv_%s.txt' % nm)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-8d CRASH %s' % (m, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        d = parse5(err)
        cell = d.get('ilv_cell', -1)
        nfull = d.get('ilv_full', -1)
        print('%-8d %-4s %6d %6d %6d %7s %6s %5s %6s %6s %8d %9.1f'
              % (m, 'PASS' if ok else 'FAIL', cell, d.get('ilv_qn', -1),
                 d.get('ilv_gate', -1), d.get('poolg'), d.get('spok'), d.get('qsarm'),
                 d.get('ilv_nb', -1), d.get('ilv_nbat', -1), nfull,
                 (d.get('ilv_real', 0) / float(cell) if cell > 0 else -1)))
        qnh = d.get('qnh') or []
        alc = d.get('alc') or []
        print('         qn直方 [0..7,>=8] = %s   (Σ=%d, 每核 %.2f 格)'
              % (' '.join('%d:%d' % (i, v) for i, v in enumerate(qnh) if v),
                 cell, cell / float(BN)))
        print('         al64直方 (x64 lane) = %s'
              % (' '.join('%d:%d' % (i * 64, v) for i, v in enumerate(alc) if v)))
        print('         全扫臂: 格=%s 查询=%s ；spOK 池=%s ；批宽均值=%.2f'
              % (d.get('ilv_fullcell'), nfull, d.get('poolg'),
                 (d.get('ilv_nb', 0) / float(d.get('ilv_nbat', 1) or 1))))
        if not ok:
            print('         DIFF %s %s' % (msg, det))


if __name__ == '__main__':
    main()
