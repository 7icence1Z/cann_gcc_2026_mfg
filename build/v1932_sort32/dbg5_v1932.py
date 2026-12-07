# -*- coding: utf-8 -*-
"""v1932 候选窗探针：打印每查询的 l0/l1/l2/ltot（前若干条）+ G15 的两个 return false 位置。

用法： python -X utf8 -B build/v1932_sort32/dbg5_v1932.py <用例名> [bn] [前多少条=8]
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_v1932_sort32 as T          # noqa: E402

A_LTOT = '        const int32_t ltot = l0 + l1 + l2;'
P_LTOT = '''        const int32_t ltot = l0 + l1 + l2;
        if (qi < 8) {
            fprintf(stderr, "WIN qi=%d qb=%d,%d NS=%d rA=%d s0=%d e0=%d l0=%d l1=%d l2=%d ltot=%d\\n",
                    (int)qi, (int)qbx, (int)qby, (int)NS, (int)rA, (int)s0, (int)e0,
                    (int)l0, (int)l1, (int)l2, (int)ltot);
        }
'''

A_W1 = '        if (ltot > 4 * V1932_LANES) { return false; }                   // G15 窗口车道上限'
P_W1 = ('        if (ltot > 4 * V1932_LANES) {\n'
        '            fprintf(stderr, "BAILW qi=%d ltot=%d\\n", (int)qi, (int)ltot);\n'
        '            return false;\n'
        '        }')

A_W2 = '            if (lim < 8) { return false; }                               // G15 命中顶满 cidc'
P_W2 = ('            if (lim < 8) {\n'
        '                fprintf(stderr, "BAILH qi=%d hp=%d hn=%d base=%d ltot=%d\\n",\n'
        '                        (int)qi, (int)hp, (int)hn, (int)base, (int)ltot);\n'
        '                return false;\n'
        '            }')

# 阶段 B 跑完后的容量检查（4 空格缩进的那个）—— 这里才拿得到**最终** cellAcc
A_CAP = ('    if (cellAcc + V1932_LANES > V1932_TCAP) { return false; }\n'
         '    csP.SetValue((uint32_t)NC, cellAcc);')
P_CAP = ('    fprintf(stderr, "CAP n=%d NS=%d NC=%d cellAcc=%d TCAP=%d TSENT=%d\\n",\n'
         '            (int)n, (int)NS, (int)NC, (int)cellAcc, (int)V1932_TCAP, (int)V1932_TSENT);\n'
         '    if (cellAcc + V1932_LANES > V1932_TCAP) { return false; }\n'
         '    csP.SetValue((uint32_t)NC, cellAcc);')

A_JR = '            if (acc > V1932_JRCAP - 64) { return false; }               // G13 行压实容量'
P_JR = ('            if (acc > V1932_JRCAP - 64) {\n'
        '                fprintf(stderr, "BAILJ r=%d acc=%d JRCAP=%d\\n",\n'
        '                        (int)r, (int)acc, (int)V1932_JRCAP);\n'
        '                return false;\n'
        '            }')


def find_case(name):
    for c in T.matrix() + T.frozen():
        if c['name'] == name:
            return c['case']
    raise SystemExit('没有这个用例: %s' % name)


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    name = sys.argv[1]
    bn = sys.argv[2] if len(sys.argv) > 2 else '1'
    txt = T.rd(T.compose_tu('on', '// win probe'))
    for a, b in ((A_LTOT, P_LTOT), (A_W1, P_W1), (A_W2, P_W2), (A_CAP, P_CAP), (A_JR, P_JR)):
        if txt.count(a) != 1:
            raise SystemExit('anchor not unique: %r (%d)' % (a, txt.count(a)))
        txt = txt.replace(a, b)
    tu = os.path.join(T.RUN, '_tu_on_win.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    exe = os.path.join(T.RUN, '_on_win.exe')
    T.build(tu, exe)
    cf = os.path.join(T.RUN, '_case.txt')
    of = os.path.join(T.RUN, '_o_win.txt')
    case = find_case(name)
    T.REF.dump_case(case, cf)
    p = subprocess.run([exe, cf, of, '1', bn], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    print('=== %s bn=%s' % (name, bn))
    for ln in (p.stderr or '').split('\n'):
        if ln.startswith(('WIN', 'BAIL', 'BLK', 'ST4', 'ST3')):
            print('  ' + ln)


if __name__ == '__main__':
    main()
