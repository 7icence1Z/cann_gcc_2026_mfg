# -*- coding: utf-8 -*-
"""v2329 · slide3D 机制探针（只插桩，不改包）。

回答三件事（打 `SL ` 一行 stderr）：
  1. **机制真触发了吗** —— 每核合并池里 `wb` 的分布（`w1/w2/w3`）、合并后格访问数 `cells`；
  2. **装池点数降了多少** —— `Σ used`（合并池真实点数）与 `Σ al64`；
  3. **多算的 lane 涨了多少** —— `Σ qn*al64`（= 严格等于批内 `nb*al` 之和，因为 Σnb==qn）。

用法：python -B build/v2329_probe.py [包名] [bn]
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2329-c5-slide3d'
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 40

FIELDS = [
    ('cells', '进过阶段 5 的池数（合并后）'),
    ('qn', 'Σ qn（40 核加总应 == m）'),
    ('used', 'Σ used（装池点数，对齐前）'),
    ('al64', 'Σ al64（装池 lane）'),
    ('lane', 'Σ qn*al64（计算 lane，= Σ nb*al）'),
    ('a512', 'al64<=512 的池数'),
    ('a1k', 'al64<=1024 的池数'),
    ('a2k', 'al64<=2048 的池数'),
    ('aov', 'al64>2048 的池数'),
    ('ahi', 'al64 最大值'),
    ('w1', 'wb==1 的池数'),
    ('w2', 'wb==2 的池数'),
    ('w3', 'wb==3 的池数'),
    ('dman', 'GM→UB DataCopy/DataCopyPad 调用数'),
    ('dmab', 'GM→UB 读入字节数'),
    ('dcc2', 'GM→UB DataCopy 元素数（旧 g_n_dcc 口径另存）'),
    ('cvis', 'Σ wb（真实格访问数）'),
    ('batch', 'Stage-5 批数'),
    ('nb1', 'nb==1 的批数'),
    ('gx', '网格 x'), ('gy', '网格 y'), ('gz', '网格 z'),
    ('spn', 'spNmax'), ('spokc', 'spOK 池数'),
]

DECL = RS.DECL + 'static long long ' + ', '.join('g_' + k for k, _ in FIELDS) + ';\n'

DUMP = RS.DUMP + ('\nnamespace { struct V2329SlideDump { ~V2329SlideDump() {\n'
                  '    fprintf(stderr, "SL ' + ' '.join('%s=%%lld' % k for k, _ in FIELDS) + '\\n",\n'
                  '        ' + ', '.join('g_' + k for k, _ in FIELDS) + ');\n'
                  '} } g_v2329_slide_dump; }\n')

A_CELL = 'const int32_t al64 = (used + 63) & ~63;'


def cell_new(wv):
    return (A_CELL + '\n'
            '        __atomic_fetch_add(&g_cells, 1, __ATOMIC_RELAXED);\n'
            '        __atomic_fetch_add(&g_qn, (long long)qn, __ATOMIC_RELAXED);\n'
            '        __atomic_fetch_add(&g_used, (long long)used, __ATOMIC_RELAXED);\n'
            '        __atomic_fetch_add(&g_al64, (long long)al64, __ATOMIC_RELAXED);\n'
            '        __atomic_fetch_add(&g_lane, (long long)qn * (long long)al64, __ATOMIC_RELAXED);\n'
            '        __atomic_fetch_add(&g_cvis, (long long)' + wv + ', __ATOMIC_RELAXED);\n'
            '        if (' + wv + ' == 1) { __atomic_fetch_add(&g_w1, 1, __ATOMIC_RELAXED); }\n'
            '        if (' + wv + ' == 2) { __atomic_fetch_add(&g_w2, 1, __ATOMIC_RELAXED); }\n'
            '        if (' + wv + ' == 3) { __atomic_fetch_add(&g_w3, 1, __ATOMIC_RELAXED); }\n'
            '        if (al64 <= 512) { __atomic_fetch_add(&g_a512, 1, __ATOMIC_RELAXED); }\n'
            '        if (al64 <= 1024) { __atomic_fetch_add(&g_a1k, 1, __ATOMIC_RELAXED); }\n'
            '        if (al64 <= 2048) { __atomic_fetch_add(&g_a2k, 1, __ATOMIC_RELAXED); }\n'
            '        if (al64 > 2048) { __atomic_fetch_add(&g_aov, 1, __ATOMIC_RELAXED); }\n'
            '        if ((long long)al64 > g_ahi) { __atomic_store_n(&g_ahi, (long long)al64, __ATOMIC_RELAXED); }')

A_GRID = 'const int32_t gx = gn[0], gy = gn[1], gz = gn[2];'
A_GRID_NEW = (A_GRID + '\n    g_gx = gx; g_gy = gy; g_gz = gz;')

A_NB = ('                    if (nb < 1) { nb = 1; }\n'
        '#ifdef RADIUS_PROBE')
A_NB_NEW = ('                    if (nb < 1) { nb = 1; }\n'
            '                    __atomic_fetch_add(&g_batch, 1, __ATOMIC_RELAXED);\n'
            '                    if (nb == 1) { __atomic_fetch_add(&g_nb1, 1, __ATOMIC_RELAXED); }\n'
            '#ifdef RADIUS_PROBE')


def shim2():
    """SHIMBASE + GM→UB 搬运的**硬计数器**（调用数 / 字节数 / 元素数）。

    只挂两个 GM→UB 落点：
      · `DataCopy(LocalTensor<T>, const GlobalTensor<T>&, count)`  —— c5 f16 池装跑的正是这条
      · `DataCopyPad(LocalTensor<T>, const GlobalTensor<T>&, ext, pad)` —— f32/池装另一条
    UB→UB / UB→GM 不计数（`DataCopyPad(GlobalTensor,...)` 是 UB→GM 写回）。
    """
    s = RS.SHIMBASE
    old1 = '    ++g_n_dcc; ++g_n_dc;\n'
    new1 = ('    ++g_n_dcc; ++g_n_dc;\n'
            '    ++g_dman; g_dcc2 += (long long)count;\n'
            '    g_dmab += (long long)count * (long long)sizeof(T);\n')
    assert s.count(old1) == 1, 'shim DataCopy anchor'
    s = s.replace(old1, new1)
    old2 = '    (void)pp;\n    ++g_n_dc;\n'
    new2 = ('    (void)pp;\n    ++g_n_dc;\n'
            '    ++g_dman;\n'
            '    g_dmab += (long long)p.blockCount * (long long)p.blockLen;\n'
            '    g_dcc2 += (long long)p.blockCount * (long long)(p.blockLen / (uint32_t)sizeof(T));\n')
    assert s.count(old2) == 1, 'shim DataCopyPad anchor'
    s = s.replace(old2, new2)
    return s


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        assert core.count(old) == 1
        core = core.replace(old, new)
    wv = 'wb' if 'int32_t wb = 1;' in core else '1'
    for pat, rep, why in ((A_CELL, cell_new(wv), 'cell anchor'),
                          (A_GRID, A_GRID_NEW, 'grid anchor'),
                          (A_NB, A_NB_NEW, 'nb anchor')):
        assert core.count(pat) == 1, why
        core = core.replace(pat, rep)
    A_SP = '        spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);'
    assert core.count(A_SP) == 1, 'calib anchor'
    core = core.replace(A_SP, A_SP + ' g_spn = spNmax;')
    parts = [
        '// auto (build/v2329_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', shim2(), RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '_sl_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe


CASES = [
    ('c4 n20480 m16384 k64 D2 f32', 20480, 16384, 2, 64, 'f32'),
    ('c6 n8192  m12288 k17 D2 f32', 8192, 12288, 2, 17, 'f32'),
    ('c3 n16384 m8192  k64 D2 f16', 16384, 8192, 2, 64, 'f16'),
    ('c5 n57344 m5120  k64 D3 f16', 57344, 5120, 3, 64, 'f16'),
]


def main():
    exe = build_exe(PKG)
    print('=' * 132)
    print('[v2329_probe] %s  bn=%d' % (PKG, BN))
    for (name, n, m, d, k, dt) in CASES:
        if len(sys.argv) > 3 and sys.argv[3] not in name:
            continue
        c = ab.case_of(name, n, m, d, k, 6.0, dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7, half=400)[1]
        out = os.path.join(RS.OUTD, 'sl_%s.txt' % name.replace(' ', '_'))
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-29s CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        for ln in (err or '').split('\n'):
            if ln.startswith('SL '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        blocks = st.get('cells', 0) or 1
        qn = st.get('qn', 0)
        used = st.get('used', 0)
        al64 = st.get('al64', 0)
        lane = st.get('lane', 0)
        print('-' * 132)
        print('%-29s %s  diff=%s  Gs=(%d,%d,%d)' % (
            name, 'OK' if ok else 'DIFF', det if not ok else '',
            st.get('gx', 0), st.get('gy', 0), st.get('gz', 0)))
        print('    池数 %d | 格访问 %d | wb 分布 1:%d 2:%d 3:%d | Σqn=%d (m=%d) %s' % (
            blocks, st.get('cvis', 0), st.get('w1', 0), st.get('w2', 0), st.get('w3', 0),
            qn, m, 'MATCH' if qn == m else 'MISMATCH'))
        print('    装池点数 Σused=%d (%.1f/池) | Σal64=%d (%.1f/池) | 计算 lane Σqn*al64=%d (%.1f/查询)'
              ' | ahi=%d aov=%d' % (
                  used, used / blocks, al64, al64 / blocks, lane, lane / (qn or 1),
                  st.get('ahi', 0), st.get('aov', 0)))
        print('    批数 %d (%.1f/核) | nb==1 %d | spOK 池 %d | spNmax %d | csr ok/no %s/%s | poolg %s' % (
            st.get('batch', 0), st.get('batch', 0) / float(BN), st.get('nb1', 0),
            st.get('spokc', 0), st.get('spn', 0), st.get('csrok', '?'), st.get('csrno', '?'),
            st.get('poolg', '?')))
        print('    GM→UB 硬计数：调用 %d 次 (%.1f/池) | 字节 %d (%.1f B/池, %.1f B/查询) | 元素 %d' % (
            st.get('dman', 0), st.get('dman', 0) / blocks,
            st.get('dmab', 0), st.get('dmab', 0) / blocks, st.get('dmab', 0) / float(qn or 1),
            st.get('dcc2', 0)))
    print('=' * 132)


if __name__ == '__main__':
    main()
