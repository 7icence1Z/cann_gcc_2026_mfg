#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1932 几何探针：把内核**自己算出来**的 NS / NC / stage-A 占用 / 行压实占用打出来。

为什么不能只靠 cap_geo_v1932.py：那份脚本用 float64 复算桶号，而内核在 float32 里做
   `Adds(-xmn) → Muls(invw) → Maxs → Mins → Cast(FLOOR)`；桶号在格边界上会分叉，
   于是「每格点数的分布」两边不等，容量闸的结论可能相反。**以本探针为准。**
用法： python -X utf8 -B build/v1932_sort32/dbg3_v1932.py [argv...]
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_v1932_sort32 as T          # noqa: E402

A_CAP = '    csP.SetValue((uint32_t)NC, cellAcc);'
DUMP_CAP = '''    csP.SetValue((uint32_t)NC, cellAcc);
    if (1) {
        int32_t cx = 0, mx1 = 0, emp = 0;
        for (int32_t t = 0; t < NC; ++t) {
            const int32_t e = (int32_t)csP.GetValue((uint32_t)(t + 1)) -
                              (int32_t)csP.GetValue((uint32_t)t);
            cx += e;
            if (e > mx1) { mx1 = e; }
            if (e == 0) { ++emp; }
        }
        int32_t rmx = 0, rem = 0;
        for (int32_t t = 0; t < NS; ++t) {
            const int32_t e = (int32_t)rsP.GetValue((uint32_t)(t + 1)) -
                              (int32_t)rsP.GetValue((uint32_t)t);
            if (e > rmx) { rmx = e; }
            if (e == 0) { ++rem; }
        }
        fprintf(stderr, "GEOM n=%d NS=%d NC=%d cellAcc=%d TCAP=%d maxcell=%d empty=%d "
                        "rmax=%d emptyrows=%d rowAcc=%d JRCAP=%d\\n",
                (int)n, (int)NS, (int)NC, (int)cellAcc, (int)V1932_TCAP, mx1, emp,
                rmx, rem, (int)rsP.GetValue((uint32_t)NS), (int)V1932_JRCAP);
    }
'''

A_NS = '        if (NS < 3) { return false; }                                   // G11'
DUMP_NS = '''    {
        fprintf(stderr, "GEOM2 NS=%d sx=%g sy=%g r=%g nsLim=%d\\n",
                (int)NS, (double)sx, (double)sy, (double)a.r, (int)nsLim);
    }
        if (NS < 3) { return false; }                                   // G11'''

A_B13 = 'if (cellAcc + V1932_LANES > V1932_TCAP) { return false; }'
DUMP_B13 = ('if (cellAcc + V1932_LANES > V1932_TCAP) {\n'
            '                fprintf(stderr, "BAILR row=%d c=%d selv=%d c8=%d cellAcc=%d\\n",\n'
            '                        r, c, (int)selv, c8, (int)cellAcc);\n'
            '                return false;\n'
            '            }')


def main():
    argv = sys.argv[1:] if len(sys.argv) > 1 else ['1', '1']
    txt = T.rd(T.compose_tu('on', '// geom probe'))
    for a, b in ((A_CAP, DUMP_CAP), (A_NS, DUMP_NS)):
        if txt.count(a) != 1:
            raise SystemExit('anchor not unique: %r (%d)' % (a, txt.count(a)))
        txt = txt.replace(a, b)
    if txt.count(A_B13) < 1:
        raise SystemExit('anchor missing: %r' % A_B13)
    txt = txt.replace(A_B13, DUMP_B13, 1)
    tu = os.path.join(T.RUN, '_tu_on_geom.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    exe = os.path.join(T.RUN, '_on_geom.exe')
    T.build(tu, exe)
    cf = os.path.join(T.RUN, '_case.txt')
    of = os.path.join(T.RUN, '_o_geom.txt')
    p = subprocess.run([exe, cf, of, '1'] + argv, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    for ln in (p.stderr or '').split('\n'):
        if ln.startswith('GEOM') or ln.startswith('BAIL') or ln.startswith('BLK'):
            print('  ' + ln)


if __name__ == '__main__':
    main()
