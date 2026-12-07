# -*- coding: utf-8 -*-
"""c6run_probe（新建，只读）：量阶段 4 那 6 个 GM 标量存的**目标地址连续性**。

问题（lead Step 0 Q3）：`dst = cMy[cid] + slot` 随 `t` 是否 `dst == prev+1`？
  - 若连续段（run）很长 ⇒ 可以「先攒进 UB，再按 run 一发 DataCopyPad」；
  - 若 run 长恒 1~2 ⇒ 只能逐元素标量（布局下界）。

只在 `ab.SIM.extract_core()` 的**副本**上插桩，`ops/radius/` 只读。
输出：build/c6run_probe_out/c6r_<case>.{txt,log} + 控制台表。
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

OUT = os.path.join(ROOT, 'build', 'c6run_probe_out')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BN = 40

CASES = [
    ('c6-n5184-m15232-k17-f32', 5184, 15232, 2, 17, 0),
    ('c6-n4096-m15232-k31-f32', 4096, 15232, 2, 31, 0),
]

CNT = ['q_el', 'q_run', 'q_b1', 'q_b2', 'q_b4', 'q_b8', 'q_b32', 'q_l8', 'q_l32', 'q_dist',
       'p_el', 'p_run', 'p_b1', 'p_b2', 'p_b4', 'p_b8', 'p_b32', 'p_l8', 'p_l32', 'p_dist']
DECL = RS.DECL + ''.join('static long long g_%s = 0;\n' % n for n in CNT)
DUMP = RS.DUMP + (
    '\nnamespace { struct C6RDump { ~C6RDump() {\n'
    '    fprintf(stderr, "C6R'
    + ''.join(' %s=%%lld' % n for n in CNT) + '\\n",\n        '
    + ', '.join('g_' + n for n in CNT) + ');\n'
    '} } g_c6r_dump; }\n')

# run 跟踪体：进入新 run 时结算旧 run（按长度分桶）
TRK = (
    'if (!(_X_dst == _X_prev + 1)) {\n'
    '                if (_X_rl) { ++_X_run; if (_X_rl == 1) ++_X_b1; else if (_X_rl < 4) ++_X_b2;'
    ' else if (_X_rl < 8) ++_X_b4; else if (_X_rl < 32) { ++_X_b8; _X_l8 += _X_rl; }'
    ' else { ++_X_b32; _X_l32 += _X_rl; } }\n'
    '                _X_rl = 0;\n'
    '            }\n'
    '            ++_X_rl; ++_X_el; _X_prev = _X_dst;\n'
    '            if (!_X_seen[_X_cid & 8191]) { _X_seen[_X_cid & 8191] = 1; ++_X_dist; }\n')

INJ = [
    # ---- 点循环：局部量声明（锚点用 `sS4` 那行，避开阶段 2 的同名循环）----
    ('    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();',
     '    int32_t _p_run = 0, _p_b1 = 0, _p_b2 = 0, _p_b4 = 0, _p_b8 = 0, _p_b32 = 0, _p_l8 = 0, _p_l32 = 0;\n'
     '    int32_t _p_el = 0, _p_prev = -2, _p_rl = 0, _p_dist = 0;\n'
     '    static thread_local unsigned char _p_seen[8192];\n'
     '    for (int32_t _z = 0; _z < 8192; ++_z) { _p_seen[_z] = 0; }\n'
     '    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();', 1),
    # ---- 点循环：dst 已算出（非 halo 腿，三处分支之后、写之前）----
    ('            if (f16s) {                               // [v2221 · S4PACK]',
     TRK.replace('_X_dst', 'dst').replace('_X_prev', '_p_prev').replace('_X_rl', '_p_rl')
        .replace('_X_run', '_p_run').replace('_X_b1', '_p_b1').replace('_X_b2', '_p_b2')
        .replace('_X_b4', '_p_b4').replace('_X_b8', '_p_b8').replace('_X_b32', '_p_b32')
        .replace('_X_l8', '_p_l8').replace('_X_l32', '_p_l32').replace('_X_el', '_p_el').replace('_X_seen', '_p_seen').replace('_X_dist', '_p_dist').replace('_X_cid', 'cid')
     + '            if (f16s) {                               // [v2221 · S4PACK]', 1),
    # ---- 查询循环：局部量声明（锚点带上一行 PipeBarrier，避开阶段 2）----
    ('    PipeBarrier<PIPE_ALL>();\n    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB<DD>::pblk) {',
     '    int32_t _q_run = 0, _q_b1 = 0, _q_b2 = 0, _q_b4 = 0, _q_b8 = 0, _q_b32 = 0, _q_l8 = 0, _q_l32 = 0;\n'
     '    int32_t _q_el = 0, _q_prev = -2, _q_rl = 0, _q_dist = 0;\n'
     '    static thread_local unsigned char _q_seen[8192];\n'
     '    for (int32_t _z2 = 0; _z2 < 8192; ++_z2) { _q_seen[_z2] = 0; }\n'
     '    PipeBarrier<PIPE_ALL>();\n    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB<DD>::pblk) {', 1),
    # ---- 查询循环：写之前 ----
    ('            pQX[(uint32_t)dst] = vx;',
     TRK.replace('_X_dst', 'dst').replace('_X_prev', '_q_prev').replace('_X_rl', '_q_rl')
        .replace('_X_run', '_q_run').replace('_X_b1', '_q_b1').replace('_X_b2', '_q_b2')
        .replace('_X_b4', '_q_b4').replace('_X_b8', '_q_b8').replace('_X_b32', '_q_b32')
        .replace('_X_l8', '_q_l8').replace('_X_l32', '_q_l32').replace('_X_el', '_q_el').replace('_X_seen', '_q_seen').replace('_X_dist', '_q_dist').replace('_X_cid', 'cid')
     + '            pQX[(uint32_t)dst] = vx;', 1),
    # ---- 两个循环之后：结算末 run + 汇总 ----
    ('    PipeBarrier<PIPE_ALL>();\n    syncAll();                                   // #3',
     '    { int32_t rl = _p_rl, run = _p_run, b1 = _p_b1, b2 = _p_b2, b4 = _p_b4, b8 = _p_b8, b32 = _p_b32;\n'
     '      long long l8 = _p_l8, l32 = _p_l32; int32_t el = _p_el;\n'
     '      if (rl) { ++run; if (rl == 1) ++b1; else if (rl < 4) ++b2; else if (rl < 8) ++b4;'
     ' else if (rl < 32) { ++b8; l8 += rl; } else { ++b32; l32 += rl; } }\n'
     '      __atomic_fetch_add(&g_p_el, el, __ATOMIC_RELAXED); __atomic_fetch_add(&g_p_run, run, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_p_b1, b1, __ATOMIC_RELAXED); __atomic_fetch_add(&g_p_b2, b2, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_p_b4, b4, __ATOMIC_RELAXED); __atomic_fetch_add(&g_p_b8, b8, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_p_b32, b32, __ATOMIC_RELAXED); __atomic_fetch_add(&g_p_l8, l8, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_p_l32, l32, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_p_dist, _p_dist, __ATOMIC_RELAXED); }\n'
     '    { int32_t rl = _q_rl, run = _q_run, b1 = _q_b1, b2 = _q_b2, b4 = _q_b4, b8 = _q_b8, b32 = _q_b32;\n'
     '      long long l8 = _q_l8, l32 = _q_l32; int32_t el = _q_el;\n'
     '      if (rl) { ++run; if (rl == 1) ++b1; else if (rl < 4) ++b2; else if (rl < 8) ++b4;'
     ' else if (rl < 32) { ++b8; l8 += rl; } else { ++b32; l32 += rl; } }\n'
     '      __atomic_fetch_add(&g_q_el, el, __ATOMIC_RELAXED); __atomic_fetch_add(&g_q_run, run, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_q_b1, b1, __ATOMIC_RELAXED); __atomic_fetch_add(&g_q_b2, b2, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_q_b4, b4, __ATOMIC_RELAXED); __atomic_fetch_add(&g_q_b8, b8, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_q_b32, b32, __ATOMIC_RELAXED); __atomic_fetch_add(&g_q_l8, l8, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_q_l32, l32, __ATOMIC_RELAXED);\n'
     '      __atomic_fetch_add(&g_q_dist, _q_dist, __ATOMIC_RELAXED); }\n'
     '    PipeBarrier<PIPE_ALL>();\n    syncAll();                                   // #3', 1),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for it in RS.INJ:
        old, new = it[0], it[1]
        assert core.count(old) == 1, 'RS.INJ 锚点命中 %d: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    for old, new, n in INJ:
        got = core.count(old)
        assert got == n, '锚点期望 %d 实得 %d: %s' % (n, got, old[:90])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c6run_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '_c6r_' + pkg
    tu = os.path.join(OUT, '_tu%s.cpp' % tag)
    exe = os.path.join(OUT, '_%s.exe' % tag)
    os.makedirs(OUT, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


def main():
    exe, cdt = build_exe(PKG)
    print('=' * 120)
    print('[c6run_probe] %s   bn=%d   编译 %.1f s' % (PKG, BN, cdt))
    print('=' * 120)
    for (name, n, m, d, k, ign) in CASES:
        c = ab.case_of(name, n, m, d, k, 6.0, ign=bool(ign), dtype='f32',
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'c6r_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-26s CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('C6R '):
                for it in ln[4:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2 and kv[0] in CNT:
                        st[kv[0]] = int(kv[1])
        with io.open(os.path.join(OUT, 'c6r_%s.log' % name), 'w', encoding='utf-8',
                     newline='\n') as f:
            f.write((err or ''))
        print('\n%s   %s   m=%d k=%d n=%d  （伪核 %d）' % (name, 'PASS' if ok else 'FAIL', m, k, n, BN))
        if not ok:
            print('   DIFF %s %s' % (msg, det))
        for pfx, lab in (('q', '查询面 pQX/pQY/pQJ'), ('p', '点面  pSX/pSY/pSJ')):
            el = st.get(pfx + '_el', 0) or 1
            run = st.get(pfx + '_run', 0) or 1
            print('   %-22s 元素/核=%.1f  run/核=%.2f  平均段长=%.2f  每核不同格=%.1f  每(核,格)元素=%.2f'
                  % (lab, st.get(pfx + '_el', 0) / float(BN), run / float(BN), el / float(run),
                     st.get(pfx + '_dist', 0) / float(BN),
                     st.get(pfx + '_el', 0) / float(st.get(pfx + '_dist', 1) or 1)))
            print('      段长分布: ==1 %d | 2-3 %d | 4-7 %d | 8-31 %d | >=32 %d'
                  % (st.get(pfx + '_b1', 0), st.get(pfx + '_b2', 0), st.get(pfx + '_b4', 0),
                     st.get(pfx + '_b8', 0), st.get(pfx + '_b32', 0)))
            conv = st.get(pfx + '_l8', 0) + st.get(pfx + '_l32', 0)
            print('      可合批覆盖率（段长>=8 的元素占比）= %.1f %%   （段长>=32 占 %.1f %%）'
                  % (100.0 * conv / el, 100.0 * st.get(pfx + '_l32', 0) / el))


if __name__ == '__main__':
    main()
