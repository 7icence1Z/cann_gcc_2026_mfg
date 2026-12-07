# -*- coding: utf-8 -*-
"""一次性排障 #2：只插 4 个点（c6 入口 / c6 成功尾 / 全局 return false / y 兜底），
目的是解开"c6 臂明明进了（yfb>0）却没走到成功尾（c6hit==0）"的矛盾。

不是常设门禁；跑完即删。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(HERE, 'drv_v1965.cpp')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v1965-all8-breakthrough', 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_dbg')
os.makedirs(OUTD, exist_ok=True)
core = ab.SIM.extract_core(KERNEL)

ENTRY = "    if constexpr (DD == 2 && !FP16) {\n        const int64_t n  = a.n;"
TAIL = "        PipeBarrier<PIPE_ALL>();\n        return true;\n    } else {\n        return false;"
YFB = "                } else {\n                    for (int32_t q = 0; q < (int32_t)nqb; ++q) {"

for nm, s in (('ENTRY', ENTRY), ('TAIL', TAIL), ('YFB', YFB)):
    print('%-6s count=%d' % (nm, core.count(s)))
core = core.replace(ENTRY, "    if constexpr (DD == 2 && !FP16) {\n        ++dbg_entry;\n        const int64_t n  = a.n;")
core = core.replace(TAIL, "        PipeBarrier<PIPE_ALL>();\n        ++dbg_tail;\n        return true;\n    } else {\n        return false;")
core = core.replace(YFB, "                } else {\n                    ++dbg_yfb;\n                    for (int32_t q = 0; q < (int32_t)nqb; ++q) {")
core = core.replace('return false;', '{ ++dbg_allfalse; return false; }')

with io.open(ab.SHIM, encoding='utf-8') as f:
    shim = f.read()
with io.open(DRV, encoding='utf-8') as f:
    drv = f.read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
NAMES = ['dbg_entry', 'dbg_tail', 'dbg_yfb', 'dbg_allfalse']
defs = '\n'.join(['long long %s;' % s for s in NAMES])
report = '    fprintf(stderr, "DBG entry=%lld tail=%lld yfb=%lld allfalse=%lld\\n", dbg_entry, dbg_tail, dbg_yfb, dbg_allfalse);\n'
drv = drv.replace('    fprintf(stderr, "C5 hit=', report + '    fprintf(stderr, "C5 hit=')
drv = drv.replace('long long v1965_yfb   = 0;', 'long long v1965_yfb   = 0;\n' + defs)

parts = ['// 临时排障 TU #2', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
         'using namespace AscendC;']
parts += ['extern long long %s;' % s for s in NAMES]
parts += ['extern long long v1965_c6hit;', 'extern long long v1965_us4;', 'extern long long v1965_cells;',
          'extern long long v1965_seg;', 'extern long long v1965_yfb;',
          '#define RADIUS_HAVE_VEC 1', core, drv]
tu = os.path.join(OUTD, '_tu_dbg2.cpp')
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg2.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('编译失败')

COMBOS = [(6000, 0.25, 8, 0), (6000, 0.5, 8, 0), (6000, 6.0, 8, 0), (2048, 0.5, 8, 0),
          (6000, 0.25, 8, 1)]
for (n, r, half, mode) in COMBOS:
    name = 'dbg-n%d-r%s-h%d-m%d' % (n, r, half, mode)
    _nm, c = ab.case_of(name, n, 12288, 2, 10, r, ign=False, dtype='f32',
                        seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                        same=False, bx=1, by=1, half=half)
    cf = os.path.join(OUTD, '_case.txt')
    ab.REF.dump_case(c, cf)
    out = os.path.join(OUTD, '_out.txt')
    p = subprocess.run([exe, cf, out, '40', '0', str(mode), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    d = next((ln for ln in err.split('\n') if ln.startswith('DBG entry=')), '?')
    print('%-26s rc=%d %s' % (name, p.returncode, d.strip()))
