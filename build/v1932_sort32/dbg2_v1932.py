#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1932 第二调试壳：把查询循环里的中间量打出来（只写 build/v1932_sort32/**）。

用 PROBE 锚点在 Query 循环里注入 dump：候选 id / d2 / 掩码 / 压实后 payload / 排序后 payload。
用法： python -X utf8 -B build/v1932_sort32/dbg2_v1932.py <qi> [argv...]
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_v1932_sort32 as T          # noqa: E402

A_CID = '        Gather(cid, idP, off1u, 0u, (uint32_t)V1932_LANES);\n'
A_CMP = '        CompareScalar(mk8, d2v, r2f, CMPMODE::LE, (uint32_t)V1932_LANES);\n'
A_SRT = '        Gather(ob1, mdstI, off8u, pbase, (uint32_t)kki);\n'

DUMP_CID = '''
        if (qi == (int64_t)V1932_PROBE_QI) {
            fprintf(stderr, "DBGC qi=%lld l0=%d l1=%d l2=%d s0=%d s1=%d s2=%d e0=%d e1=%d e2=%d\\n",
                    (long long)qi, (int)l0, (int)l1, (int)l2, (int)s0, (int)s1, (int)s2,
                    (int)e0, (int)e1, (int)e2);
            for (int t = 0; t < 40; ++t) {
                fprintf(stderr, "  CN %d off=%d id=%d\\n", t,
                        (int)off1i.GetValue((uint32_t)t), (int)cid.GetValue((uint32_t)t));
            }
            for (int r = 0; r < NS; ++r) {
                fprintf(stderr, "  CSR %d:", r);
                for (int c = 0; c < NS; ++c) {
                    fprintf(stderr, " %d", (int)csP.GetValue((uint32_t)(r * NS + c)));
                }
                fprintf(stderr, "\\n");
            }
            for (int t = 0; t < 40; ++t) {
                fprintf(stderr, "  JR %d = %d\\n", t, (int)idP.GetValue((uint32_t)t));
            }
        }
'''

DUMP_CMP = '''
        if (qi == (int64_t)V1932_PROBE_QI) {
            const uint32_t *mw = reinterpret_cast<const uint32_t *>(mk8.p);
            int cnt = 0;
            for (int t = 0; t < 128; ++t) {
                if (d2v.GetValue((uint32_t)t) <= r2f) { ++cnt; }
            }
            fprintf(stderr, "DBGD r2f=%g ign=%d D2LE=%d MASK=%08x %08x %08x %08x\\n",
                    (double)r2f, (int)a.ignSame, cnt, mw[0], mw[1], mw[2], mw[3]);
            for (int t = 0; t < 40; ++t) {
                fprintf(stderr, "  D2 %d id=%d d2=%g\\n", t, (int)cid.GetValue((uint32_t)t),
                        (double)d2v.GetValue((uint32_t)t));
            }
        }
'''

DUMP_SRT = '''
        if (qi == (int64_t)V1932_PROBE_QI) {
            fprintf(stderr, "DBGS h=%d h8=%d pbase=%d kki=%d\\n", (int)h, (int)h8,
                    (int)pbase, (int)kki);
            for (int t = 0; t < 16; ++t) {
                fprintf(stderr, "  SRT %d pay=%d sf=%g mdi=%d\\n", t,
                        (int)cidc.GetValue((uint32_t)t), (double)sf.GetValue((uint32_t)t),
                        (int)mdstI.GetValue((uint32_t)t));
            }
        }
'''


def main():
    qi = int(sys.argv[1])
    argv = sys.argv[2:] or ['1', '1']
    tu = T.compose_tu('on', '// probe')
    txt = T.rd(tu)
    txt = txt.replace('#define RADIUS_HAVE_VEC 1',
                      '#define RADIUS_HAVE_VEC 1\n#define V1932_PROBE_QI %d' % qi, 1)
    for a, blk in ((A_CID, DUMP_CID), (A_CMP, DUMP_CMP), (A_SRT, DUMP_SRT)):
        assert txt.count(a) == 1, a
        txt = txt.replace(a, a + blk)
    tu2 = os.path.join(T.RUN, '_tu_probe.cpp')
    with io.open(tu2, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    exe = os.path.join(T.RUN, '_probe.exe')
    T.build(tu2, exe)
    cf = os.path.join(T.RUN, '_case.txt')
    of = os.path.join(T.RUN, '_o_probe.txt')
    p = subprocess.run([exe, cf, of, '1'] + argv, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    for ln in (p.stderr or '').split('\n'):
        if ln.startswith(('DBG', '  CN', '  D2', '  SRT', '  CSR', '  JR')):
            print(ln)


if __name__ == '__main__':
    main()
