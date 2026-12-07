# -*- coding: utf-8 -*-
"""验 v867 的改动**真的被执行过**（否则 A==B 是空证据）。

数三件事：
  G_fast  进入快路径（count==0 && nh>=k && k<=256）的次数
  G_ok    快路径校验通过、真的走了整行 DMA 的次数
  G_bis   `ignSame` 二分被执行的次数
  G_pad   填充槽写入次数（改动一是否真的发生）
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v867-nopadcheck'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_count_cells')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_p_%d.txt' % os.getpid())

GLOB = ('\nlong long G_fast=0,G_ok=0,G_bis=0,G_pad=0,G_ex=0;\n'
        'struct _CntPrinter2 { ~_CntPrinter2(){\n'
        '  fprintf(stderr, "[PATH] fast=%lld ok=%lld bis=%lld pad=%lld exact=%lld\\n",'
        'G_fast,G_ok,G_bis,G_pad,G_ex); } } _cnt_printer2_instance;\n')


def instrument(core):
    a1 = 'if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {'
    assert core.count(a1) == 1, ('A1', core.count(a1))
    core = core.replace(a1, 'G_fast++; ' + a1)
    a2 = '                u.counts.SetValue(q, kk);'
    assert core.count(a2) == 1, ('A2', core.count(a2))
    core = core.replace(a2, '                G_ok++; ' + a2)
    a3 = 'while (lo <= hi) {'
    if core.count(a3) == 1:
        core = core.replace(a3, 'G_bis++; ' + a3)
    else:
        print('  (无二分，可能是父包)')
    a4 = 'u.packed(3).SetValue(j,-1.0f);'
    if core.count(a4) == 1:
        core = core.replace(a4, 'G_pad++; ' + a4)
    a5 = 'if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }'
    core = core.replace(a5, 'G_ex++; ' + a5)
    return core


def compose(tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = instrument(ab.SIM.extract_core(KERNEL))
    parts = ['// pathcount %s %s' % (PKG, tag), ab.SIM.PRELUDE, ab.SIM.HELPER,
             ab.SIM.HALF_REF, shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
             GLOB, core, drv]
    tu = os.path.join(OUTD, '_tu_p_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_p_%s_%s.exe' % (PKG, tag))
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe


exe = compose('B')
CASES = [
    ('dense64', 20000, 6000, 2, 64, 2.0, 'f32', False, 4),
    ('k64r6', 20000, 6000, 2, 64, 6.0, 'f32', False, 400),
    ('ign-k16', 20000, 20000, 2, 16, 6.0, 'f32', True, 400),
    ('ign-dense', 20000, 20000, 2, 64, 2.0, 'f32', True, 4),
]
for (name, n, m, d, k, r, dt, ign, half) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                        same=ign, half=half)
    o = os.path.join(OUTD, 'p_%s.txt' % name)
    r1, e1 = ab.run(exe, c, o, 1)
    line = [l for l in (e1 or '').split('\n') if '[PATH]' in l]
    print('%-10s ign=%-5s %s' % (name, ign, line[0].strip() if line else '(无)'))
