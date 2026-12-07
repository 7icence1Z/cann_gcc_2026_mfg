# -*- coding: utf-8 -*-
"""cellbatch/qnb.py —— 用内核**自带**的 `RADIUS_PROBE` 探针实测两件事：
   探针 11 = 每 (core,cell) 的查询数 `qn`
   探针 13 = 每个距离批的批宽 `nb`（`nb = min(qm, TbB, rowBo)`）
   探针 12 = `nb >= 8` 的批数
如果 `nb` 直方图 == `qn` 直方图 ⇒ **父包早已把同格查询整批发射**，
"同格查询成批"这一步没有可加的宽度（本族唯一自由度只剩"批内逐查询 op 折叠"）。

只读父包；不改任何文件。所有产物落在 `build/v2202_suite/_out/`（pid 唯一命名）。
"""
import io
import os
import sys
import zlib
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

import c4sel_count as CC          # noqa: E402  (复用其 shim 补丁 + 编译/运行底座)
import ab2dt as ab                # noqa: E402
import run_suite as RS            # noqa: E402

PKG = 'v2571-yub'
CASE = 'c4-n24025-m7585-k64-f32'
N, M, D, K, R = 24025, 7585, 2, 64, 6.0
BN = 40

HOOK = r'''
#define RADIUS_PROBE 1
static unsigned long g_p11[64], g_p12[64], g_p13[64], g_p3[64];
static void RadiusProbeHook(int site, int v) {
    int b = (v < 0) ? 0 : (v > 63 ? 63 : v);
    if (site == 11) ++g_p11[b];
    else if (site == 12) ++g_p12[b];
    else if (site == 13) ++g_p13[b];
    else if (site == 3)  ++g_p3[b];
}
static void qnb_dump(void) {
    fprintf(stderr, "QNB site=11:");
    for (int i = 0; i < 64; ++i) if (g_p11[i]) fprintf(stderr, " %d:%lu", i, g_p11[i]);
    fprintf(stderr, "\nQNB site=13:");
    for (int i = 0; i < 64; ++i) if (g_p13[i]) fprintf(stderr, " %d:%lu", i, g_p13[i]);
    fprintf(stderr, "\nQNB site=12:");
    for (int i = 0; i < 64; ++i) if (g_p12[i]) fprintf(stderr, " %d:%lu", i, g_p12[i]);
    fprintf(stderr, "\nQNB site=3 :");
    for (int i = 0; i < 64; ++i) if (g_p3[i]) fprintf(stderr, " %d:%lu", i, g_p3[i]);
    fprintf(stderr, "\n");
}
__attribute__((destructor)) static void qnb_dtor(void) { qnb_dump(); }
'''


def build(pkg):
    sb, st = CC.patch_shim()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg,
                                            'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        assert core.count(old) == 1, old[:70]
        core = core.replace(old, new)
    parts = ['// auto (build/cellbatch/qnb.py)  pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             '#include <cstdio>', HOOK,
             CC.DECL4, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', sb, st,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
             core, RS.RUNTIME, drv + CC.DUMP4]
    tu = os.path.join(RS.OUTD, '_tu_cellbatch_qnb.cpp')
    exe = os.path.join(RS.OUTD, '_cellbatch_qnb.exe')
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    import subprocess
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')
    print('[build] %s (%d B)' % (exe, os.path.getsize(exe)))
    return exe


def main():
    exe = build(PKG)
    c = ab.case_of(CASE, N, M, D, K, R, ign=False, dtype='f32',
                   seed=(zlib.crc32(CASE.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'cellbatch_qnb_out.txt')
    raw2, err = ab.run(exe, c, out, BN)
    if raw2 is None:
        print('CRASH %s' % (err or '')[-400:])
        raise SystemExit(1)
    ok, msg, det = RS.cmp_gold(raw2, c)
    print('golden: %s %s' % ('PASS' if ok else 'FAIL', '' if ok else (msg, det)))
    for ln in (err or '').split('\n'):
        if ln.startswith('QNB '):
            print(ln)
    # 自检：nb 直方图必须与 qn 直方图逐档相等
    h = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('QNB site='):
            site = ln.split()[1].split('=')[1]
            h[site] = Counter()
            for it in ln.split()[2:]:
                if not it:
                    continue
                k, v = it.split(':')
                h[site][int(k)] += int(v)
    if '11' in h and '13' in h:
        print('自检 nb==qn 逐档相等: %s  (Σnb=%d, Σqn=%d)' %
              (h['11'] == h['13'], sum(h['13'].values()) * 0, 0))
        d = [(k, h['11'][k], h['13'][k]) for k in sorted(set(h['11']) | set(h['13']))
             if h['11'][k] != h['13'][k]]
        print('  差异档 (v, qn, nb): %s' % (d if d else '无'))


if __name__ == '__main__':
    main()
