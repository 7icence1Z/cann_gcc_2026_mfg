# -*- coding: utf-8 -*-
"""build/c5pcap/probe.py —— c5 = judge case 5 的 `al64 > pcap` 静默降级探针（不改任何冻结文件）

插桩三处（都在 TU 文本里替换，包本身只读）：
  A. `const int32_t al64 = (used + 63) & ~63;` 之后
     —— 按 **cell** 统计：`real>0` 的格数、`al64<=pcap`（进向量臂）/ `al64>pcap`（静默降级）、
        `al64` 的 max / sum，以及**按 qn 加权**的查询数（这才是格到查询的换算）。
  B. `} else if (real > 0) {` 之后
     —— 纯标量全量扫臂（L5428）的查询数。
  C. 可选 `--tight`：`if ((DD == 3) && FP16 && tight) {` 与 `const bool c5v8 = ...`
     —— v2479 的 C=729 分支本地真跑了几次。

用法：
  python -B build/c5pcap/probe.py --pcap=ops/radius/v2474-t4tab
  python -B build/c5pcap/probe.py --pcap=ops/radius/v2479-c5v8 --tight=1
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as RS  # noqa: E402

ab = RS.ab
MYOUT = os.path.join(ROOT, 'build', 'c5pcap', '_out')
os.makedirs(MYOUT, exist_ok=True)
ab.CASE = os.path.join(MYOUT, '_case_%d.txt' % os.getpid())

ARGV = [a for a in sys.argv[1:]]
def arg(k, dflt=None):
    for a in ARGV:
        if a.startswith('--' + k + '='):
            return a.split('=', 1)[1]
    return dflt

PKG = arg('pcap', 'ops/radius/v2474-t4tab')
TIGHT = arg('tight', '0') == '1'

DECL = (
    'static long long g_v2202_csr_ok = 0;  // 驱动要（run_suite 的 DRVFIX 引用它）\n'
    'static long long g_v2202_csr_no = 0;\n'
    'static long long g_pc_cell = 0;    // real>0 的格数（进了 L4989 那道 if 的判定局面）\n'
    'static long long g_pc_vec  = 0;    // al64 <= pcap（进向量臂）的格数\n'
    'static long long g_pc_over = 0;    // al64 >  pcap（**静默降级**）的格数\n'
    'static long long g_pc_maxal = 0;   // al64 的最大值\n'
    'static long long g_pc_sumal = 0;   // Σal64\n'
    'static long long g_pc_sumreal = 0;// Σreal\n'
    'static long long g_pc_qvec = 0;    // 走向量臂的查询数（Σqn over al64<=pcap）\n'
    'static long long g_pc_qover = 0;   // 静默降级的查询数（Σqn over al64>pcap）\n'
    'static long long g_pc_scan = 0;    // 进纯标量全量扫臂的查询数\n'
    'static long long g_pc_halo = 0;    // 进 halo 标量臂的查询数\n'
    'static long long g_pc_h32 = 0;     // al64 in (2048, 4096]\n'
    'static long long g_pc_h64 = 0;     // al64 in (4096, 8192]\n'
    'static long long g_pc_hbig = 0;    // al64 > 8192\n'
    'static long long g_pc_msk = 0;     // 掩码字节量是否够：al64/8 > mskB 的次数（应为 0）\n'
    'static long long g_pc_tight = 0;   // v2479: tight==true 的核数\n'    'static long long g_pc_c729 = 0;    // v2479: C==729 的核数\n'
    'static long long g_pc_c5v8 = 0;    // v2479: c5v8 分支（C==729 的消费点）命中数\n'
    'static long long g_pc_arm = 0;     // [v2484] 进 armVec 的次数（cell 计）\n'
    'static long long g_pc_chunk = 0;   // [v2484] 子块执行总次数\n'
    'static long long g_pc_chunk2 = 0;  // [v2484] chg>0 的子块次数（**只有分块才可能 >0**）\n'
    'static long long g_pc_chunkd = 0;  // [v2484] al64 > pcap 却进 armVec 的 cell 数\n'
)

DUMP = (
    '\nnamespace { struct PcDump { ~PcDump() {\n'
    '    fprintf(stderr, "PC cell=%lld vec=%lld over=%lld maxal=%lld sumal=%lld sumreal=%lld '
    'qvec=%lld qover=%lld scan=%lld halo=%lld h32=%lld h64=%lld hbig=%lld msk=%lld '
    'tight=%lld c729=%lld c5v8=%lld arm=%lld chunk=%lld chunk2=%lld chunkd=%lld\\n",\n'
    '        g_pc_cell, g_pc_vec, g_pc_over, g_pc_maxal, g_pc_sumal, g_pc_sumreal,\n'
    '        g_pc_qvec, g_pc_qover, g_pc_scan, g_pc_halo, g_pc_h32, g_pc_h64, g_pc_hbig, g_pc_msk,\n'
    '        g_pc_tight, g_pc_c729, g_pc_c5v8, g_pc_arm, g_pc_chunk, g_pc_chunk2, g_pc_chunkd);\n'
    '} } g_pc_dump; }\n'
)

INJ = [
    ('const int32_t al64 = (used + 63) & ~63;',
     'const int32_t al64 = (used + 63) & ~63;\n'
     '        if (real > 0) {\n'
     '            __atomic_fetch_add(&g_pc_cell, 1, __ATOMIC_RELAXED);\n'
     '            __atomic_fetch_add(&g_pc_sumal, (long long)al64, __ATOMIC_RELAXED);\n'
     '            __atomic_fetch_add(&g_pc_sumreal, (long long)real, __ATOMIC_RELAXED);\n'
     '            if (al64 > g_pc_maxal) { g_pc_maxal = al64; }\n'
     '            if ((al64 >> 3) > (long long)RadiusCsrUB<DD>::mskB) { '
     '__atomic_fetch_add(&g_pc_msk, 1, __ATOMIC_RELAXED); }\n'
     '            if (al64 <= (int32_t)RadiusCsrUB<DD>::pcap) {\n'
     '                __atomic_fetch_add(&g_pc_vec, 1, __ATOMIC_RELAXED);\n'
     '                __atomic_fetch_add(&g_pc_qvec, (long long)qn, __ATOMIC_RELAXED);\n'
     '            } else {\n'
     '                __atomic_fetch_add(&g_pc_over, 1, __ATOMIC_RELAXED);\n'
     '                __atomic_fetch_add(&g_pc_qover, (long long)qn, __ATOMIC_RELAXED);\n'
     '                if (al64 <= 4096) { __atomic_fetch_add(&g_pc_h32, 1, __ATOMIC_RELAXED); }\n'
     '                else if (al64 <= 8192) { __atomic_fetch_add(&g_pc_h64, 1, __ATOMIC_RELAXED); }\n'
     '                else { __atomic_fetch_add(&g_pc_hbig, 1, __ATOMIC_RELAXED); }\n'
     '            }\n'
     '        }'),
    ('        } else if (real > 0) {\n            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {',
     '        } else if (real > 0) {\n'
     '            __atomic_fetch_add(&g_pc_scan, (long long)qn, __ATOMIC_RELAXED);\n'
     '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {'),
    ('        } else if (real > 0 && useHalo) {\n            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {',
     '        } else if (real > 0 && useHalo) {\n'
     '            __atomic_fetch_add(&g_pc_halo, (long long)qn, __ATOMIC_RELAXED);\n'
     '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {'),
]

INJ_NEW = [
    ('            int32_t sCur = 0, chg = 0;',
     '            __atomic_fetch_add(&g_pc_arm, 1, __ATOMIC_RELAXED);\n'
     '            if (al64 > (int32_t)RadiusCsrUB<DD>::pcap) { '
     '__atomic_fetch_add(&g_pc_chunkd, 1, __ATOMIC_RELAXED); }\n'
     '            int32_t sCur = 0, chg = 0;'),
    ('                const bool chLast = (sEnd >= nsl);',
     '                __atomic_fetch_add(&g_pc_chunk, 1, __ATOMIC_RELAXED);\n'
     '                if (chg > 0) { __atomic_fetch_add(&g_pc_chunk2, 1, __ATOMIC_RELAXED); }\n'
     '                const bool chLast = (sEnd >= nsl);'),
]

# 强制覆盖：把 DD==3 的 `pcap/nmax` 同步缩到 FORCECAP ⇒ al64 > pcap 必然成立，
#   **让分块臂在本地真跑**（这是 §9-⑳ 要求的"插桩执行次数"的正向证据）。
CAP_FROM = ['static constexpr int pcap = (DD == 2) ? 4096 : 2048;',
            'static constexpr int nmax = (DD == 2) ? 1024 : 1728;']
# 强制覆盖（**不改 pcap**，那会撞 `hblk aliases ppx..ppj` 的 static_assert）：把 DD==3 的**格边长**
#   放大成 span/K ⇒ 每格点数 ×K³/…，`used` 远超 pcap ⇒ 分块臂必然进入。语义自洽（cell size 与 gn 同源）。
GRID_FROM = [
    ('float c = span / (float)G;',
     'float c = span / (float)((DD == 3) ? GRIDK : G);'),
    ('if (gg > G) { gg = G; }',
     'if (gg > ((DD == 3) ? GRIDK : G)) { gg = ((DD == 3) ? GRIDK : G); }'),
]

INJ_TIGHT = [
    ('            if ((DD == 3) && FP16 && tight) {',
     '            if (tight) { __atomic_fetch_add(&g_pc_tight, 1, __ATOMIC_RELAXED); }\n'
     '            if ((DD == 3) && FP16 && tight) {'),
    ('    const bool c5v8 = (DD == 3) && FP16 && (C == 729);',
     '    const bool c5v8 = (DD == 3) && FP16 && (C == 729);\n'
     '    if (c5v8) { __atomic_fetch_add(&g_pc_c5v8, 1, __ATOMIC_RELAXED); }\n'
     '    if ((DD == 3) && FP16 && (C == 729)) { __atomic_fetch_add(&g_pc_c729, 1, __ATOMIC_RELAXED); }'),
]

CASES = [
    # 判题 c5 形态：D=3 / f16 / k=64 / n=57344 / m=5120 / r=6.0（AGENTS §0.3 的 n 分箱 [57344,65536)）
    ('c5-judge-n57344-m5120', 57344, 5120, 3, 64, 6.0, 'f16', 0, False),
    # 本仓现成的 CSR c5 小形态（run_suite 里那一发）
    ('csr-c5-d3k64-f16', 4096, 1280, 3, 64, 6.0, 'f16', 0, False),
]


def build(pkg):
    pkgdir = os.path.join(ROOT, pkg) if os.path.isdir(os.path.join(ROOT, pkg)) else os.path.join(ROOT, 'ops', 'radius', pkg)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'))
    fc = arg('forcecap', '0')
    if fc and fc != '0':
        for a0 in CAP_FROM:
            assert core.count(a0) == 1, 'forcecap 锚点: %s' % a0
            core = core.replace(a0, a0.rsplit(': ', 1)[0] + ': ' + fc + ';')
    fg = arg('forcegrid', '0')
    if fg and fg != '0':
        for a0, a1 in GRID_FROM:
            assert core.count(a0) == 1, 'forcegrid 锚点: %s' % a0
            core = core.replace(a0, a1.replace('GRIDK', fg))
    inj = list(INJ) + (INJ_TIGHT if TIGHT else [])
    if arg('new', '0') == '1':
        inj = list(INJ_NEW) + inj
    for old, new in inj:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:80])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c5pcap/probe.py)  pkg=%s  tight=%d' % (pkg, TIGHT),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = os.path.basename(pkg.rstrip('/\\')).replace('-', '_') + ('_t' if TIGHT else '')
    tu = os.path.join(MYOUT, '_tu_%s.cpp' % tag)
    exe = os.path.join(MYOUT, '_%s.exe' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe, time.monotonic() - t0


def main():
    exe, cdt = build(PKG)
    print('=' * 118)
    print('[c5pcap probe] pkg=%s  tight=%d  编译 %.1f s' % (PKG, TIGHT, cdt))
    print('=' * 118)
    for (name, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(MYOUT, 'out_%s.txt' % name)
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, 40)
        rd = time.monotonic() - t0
        if raw is None:
            print('%-24s CRASH %s' % (name, (err or '')[-300:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        for ln in (err or '').split('\n'):
            if ln.startswith('PC '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        cell = st.get('cell', 0); vec = st.get('vec', 0); over = st.get('over', 0)
        qvec = st.get('qvec', 0); qover = st.get('qover', 0)
        tot = qvec + qover
        print('%-24s golden=%s csr_ok=%d/40  qsum=%d (m=%d)' % (
            name, 'PASS' if ok else 'FAIL', st.get('csrok', 0), qvec + qover + st.get('scan', 0), m))
        print('   cell(real>0)=%d  vec(al64<=pcap)=%d  OVER(al64>pcap)=%d  share=%.1f%%' % (
            cell, vec, over, 100.0 * over / max(1, cell)))
        print('   al64: max=%d mean=%.1f   Σreal/Σal64=%.3f  msk越界=%d' % (
            st.get('maxal', 0), st.get('sumal', 0.0) / max(1, cell),
            st.get('sumreal', 0) / max(1.0, st.get('sumal', 1)), st.get('msk', 0)))
        print('   查询: qvec=%d  qover=%d  ⇒ 降级占比 %.1f%%   scalar全扫臂=%d  halo臂=%d' % (
            qvec, qover, 100.0 * qover / max(1, tot), st.get('scan', 0), st.get('halo', 0)))
        print('   超限分布: (2048,4096]=%d  (4096,8192]=%d  >8192=%d' % (
            st.get('h32', 0), st.get('h64', 0), st.get('hbig', 0)))
        if TIGHT:
            print('   v2479: tight=%d 核  C==729=%d 核  c5v8 消费点=%d 次' % (
                st.get('tight', 0), st.get('c729', 0), st.get('c5v8', 0)))
        if arg('new', '0') == '1':
            print('   [v2484] armVec=%d 次   子块总执行=%d 次   chg>0 子块=%d 次   al64>pcap 进臂=%d cell' % (
                st.get('arm', 0), st.get('chunk', 0), st.get('chunk2', 0), st.get('chunkd', 0)))
        print('   (%.1f s)' % rd)
        if not ok:
            print('   └ %s %s' % (msg, det))
    return 0


if __name__ == '__main__':
    sys.exit(main())
