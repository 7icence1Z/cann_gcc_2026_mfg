# -*- coding: utf-8 -*-
"""v2600-c6cells: copy v2571-yub and apply the single c6->cells dispatch change."""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2600-c6cells')
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

if not os.path.isdir(DST):
    os.makedirs(DST)
for f in FILES:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, 'op_kernel/radius.cpp')
core = io.open(p, encoding='utf-8', newline='').read()
assert '\r' not in core, 'CRLF in source'

OLD_GATE = """    const int64_t slots=a.m*a.k;
    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||
"""
NEW_GATE = """    const int64_t slots=a.m*a.k;
    // [v2600] c6 档（D=2/fp32）允许 n 落到 512；其它档保持 n>=1024。
    const int64_t nmin = (DD == 2 && !FP16) ? 512 : 1024;
    if (a.m<512 || a.m>65536 || a.n<nmin || a.n>0x1000000 || a.k<=0 || (a.k&7) ||
"""
assert core.count(OLD_GATE) == 1
core = core.replace(OLD_GATE, NEW_GATE, 1)

OLD_DISP = """        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f
                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;
        if (a.bx == 1 && a.by == 1 && armWorth &&
            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
"""
NEW_DISP = """        // [v2600-c6cells · 唯一机制变量] c6 档改路由：单批 / D=2 / fp32 /
        //   k<64 且 k%8==0 / n%512==0 且 n<8192 / m in [512,65536]
        //   ⇒ 进入既有 2D cells 臂（父包此档落到 RadiusTile4Scan<2,false>）。
        const bool c6cells = (DD == 2) && (!FP16) && a.bx == 1 && a.by == 1 && !a.seg &&
                             a.k > 0 && (a.k & 7) == 0 && a.k < 64 &&
                             a.n >= 512 && a.n < 8192 && (a.n & 511) == 0 &&
                             a.m >= 512 && a.m <= 65536;
        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f
                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;
        if (a.bx == 1 && a.by == 1 && (c6cells || armWorth) &&
            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
"""
assert core.count(OLD_DISP) == 1
core = core.replace(OLD_DISP, NEW_DISP, 1)
io.open(p, 'w', encoding='utf-8', newline='').write(core)

print('created', DST)
tot = 0
for f in FILES:
    n = os.path.getsize(os.path.join(DST, f))
    tot += n
    h = hashlib.md5(io.open(os.path.join(DST, f), 'rb').read()).hexdigest()
    print('  %-28s %7d B  %s' % (f, n, h))
print('TOTAL', tot)
