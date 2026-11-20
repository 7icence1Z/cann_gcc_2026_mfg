# -*- coding: utf-8 -*-
"""按**生成的 kernel 源码原文**结算伪 UB 峰值（不手算、不信注释）。

做法：把函数体里
    const uint32_t oXXX = cur; cur = ((cur + <expr> + <A>u) & ~<M>u);
这些行原样抽出来，用 NB/DD/QM/NS/NC 的编译期取值代进去算一遍（C 的无符号整数语义）。
"""
import io
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
OPS = ROOT + r'\ops\radius'

RE_LV = re.compile(r'const uint32_t (LV_MK|GRID_NB|GRID_QMAX)\s*=\s*(.*?);')
RE_O = re.compile(r'const uint32_t (o\w+)\s*=\s*cur;\s*cur\s*=\s*\(\(cur \+ (.*) \+ (\d+)u\) & ~(\d+)u\);')


def to_py(e, env):
    e = re.sub(r'NRC_GM_PLANE \? 0 : (.*)', r'\1', e)
    e = re.sub(r'\((uint32_t|int64_t|int32_t)\)', '', e)
    e = re.sub(r'(\d+)u\b', r'\1', e)
    e = e.replace('&&', ' and ').replace('||', ' or ').replace('/', '//')
    e = re.sub(r'\(([\w\s]+) == 3 \? (\w+) : (\w+)\)', r'(\2 if \1 == 3 else \3)', e)
    return eval(e, {}, env)


def layout_of(path, fn, NB, NC, NS, QM, DD):
    t = io.open(path, encoding='utf-8', newline='').read()
    i = t.index('__aicore__ inline bool %s(' % fn)
    j = t.index('\n    return true;\n}', i)
    body = t[i:j]
    env = {'NRC_GM_PLANE': 0, 'NB': NB, 'NC': NC, 'NS': NS, 'QM': QM, 'DD': DD}
    cur = 0
    names = []
    for ln in body.split('\n'):
        m0 = RE_LV.search(ln)
        if m0:
            try:
                env[m0.group(1)] = to_py(m0.group(2), env)
            except Exception as ex:
                sys.stderr.write('LV skip %s: %s\n' % (m0.group(1), ex))
            continue
        m = RE_O.search(ln)
        if not m:
            continue
        val = to_py(m.group(2), env)
        cur = (cur + val + int(m.group(3))) & ~int(m.group(4))
        names.append((m.group(1), cur))
    return cur, names


def main():
    rows = []
    for DD in (2, 3):
        u, _ = layout_of(OPS + r'\v348-densefp16nb2048\op_kernel\radius.cpp',
                         'RadiusDenseScanHalf', 2048, 0, 0, 512, DD)
        rows.append(('v348 dense fp16 NB2048', DD, 2048, u))
    for DD in (2, 3):
        u, _ = layout_of(OPS + r'\v348-densefp16nb2048\op_kernel\radius.cpp',
                         'RadiusGridScan', 2048, 0, 0, 512, DD)
        rows.append(('v348 dense fp32 NB2048', DD, 2048, u))
    for DD in (2, 3):
        NB = 2944 if DD == 3 else 4096
        u, _ = layout_of(OPS + r'\v347-densefp16\op_kernel\radius.cpp',
                         'RadiusDenseScanHalf', NB, 0, 0, 512, DD)
        rows.append(('v347 RadiusDenseScanHalf', DD, NB, u))
    for DD in (2, 3):
        u, _ = layout_of(OPS + r'\v346-gridfp16\op_kernel\radius.cpp',
                         'RadiusGridScanHalf', 2048,
                         2025 if DD == 2 else 1728, 45 if DD == 2 else 12, 512, DD)
        rows.append(('v346 RadiusGridScanHalf', DD, 2048, u))
    for DD in (2, 3):
        NB = 3840 if DD == 3 else 4864
        u, _ = layout_of(OPS + r'\v340-gridgm\op_kernel\radius.cpp',
                         'RadiusGridScan', NB, 0, 0, 512, DD)
        rows.append(('(base) v340 dense fp32', DD, NB, u))
    for DD in (2, 3):
        u, _ = layout_of(OPS + r'\v344-seggm-grid\op_kernel\radius.cpp',
                         'RadiusGridScan', 2048,
                         2025 if DD == 2 else 1728, 45 if DD == 2 else 12, 512, DD)
        rows.append(('(base) v344 grid fp32', DD, 2048, u))
    for nm, DD, NB, u in rows:
        print('%-28s DD=%d NB=%-5d ubEnd=%7d B  (%5.1f%% of 196608)' %
              (nm, DD, NB, u, 100.0 * u / 196608.0))


if __name__ == '__main__':
    main()
