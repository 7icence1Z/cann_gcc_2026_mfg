# -*- coding: utf-8 -*-
"""一次性排障 / 标定：c6 臂里每道 `return false` 单独计数 + `cnt` 最大值采样。

目的：第一次跑 test_v1965.py 时 5 个 c6 用例全部 `c6hit=0`，需确认是哪一道闸在关
（排障结论：`cnt > kPack(1024)` 超容 ⇒ 整臂交回旧路；不是对齐闸、不是相位闸）。
顺带标定出**一个能让 c6 臂真跑起来**的 (n, r, half) 组合，写回 test_v1965.py 的用例矩阵。

不是常设门禁；跑完即可删。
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
PKG = 'v1965-all8-breakthrough'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_dbg')
os.makedirs(OUTD, exist_ok=True)
core = ab.SIM.extract_core(KERNEL)

i0 = core.index('RadiusQueryCellsLocal')
i0 = core.rindex('template', 0, i0)
i1 = core.index('#endif  // RADIUS_HAVE_VEC', i0)
region = core[i0:i1]

cnt = [0]
lines = []
for ln in region.split('\n'):
    if 'return false;' in ln:
        cnt[0] += 1
        n = cnt[0]
        if 'kPack' in ln:
            ln = ln.replace('return false;',
                            '{ if (cnt > dbg_maxcnt) { dbg_maxcnt = cnt; } ++dbg_%d; return false; }' % n)
        else:
            ln = ln.replace('return false;', '{ ++dbg_%d; return false; }' % n)
    lines.append(ln)
n_gates = cnt[0]
core = core[:i0] + '\n'.join(lines) + core[i1:]

core = core.replace("        PipeBarrier<PIPE_ALL>();\n        return true;\n    } else {\n        return false;",
                    "        PipeBarrier<PIPE_ALL>();\n        ++dbg_OK;\n        return true;\n    } else {\n        return false;")
core = core.replace("                } else {\n                    for (int32_t q = 0; q < (int32_t)nqb; ++q) {",
                    "                } else {\n                    ++dbg_yfb;\n                    for (int32_t q = 0; q < (int32_t)nqb; ++q) {")
core = core.replace("            const uint32_t nq64 = ((uint32_t)nqb + 63u) & ~63u;",
                    "            const uint32_t nq64 = ((uint32_t)nqb + 63u) & ~63u;\n            ++dbg_qb;")

with io.open(ab.SHIM, encoding='utf-8') as f:
    shim = f.read()
with io.open(DRV, encoding='utf-8') as f:
    drv = f.read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)

NAMES = ['dbg_%d' % k for k in range(1, n_gates + 1)] + \
        ['dbg_OK', 'dbg_yfb', 'dbg_qb', 'dbg_maxcnt']
defs = '\n'.join(['long long %s;' % s for s in NAMES])
report = ('    fprintf(stderr, "DBG ok=%lld yfb=%lld qb=%lld maxcnt=%lld\\n",\n'
          '            dbg_OK, dbg_yfb, dbg_qb, dbg_maxcnt);\n'
          + ''.join(['    fprintf(stderr, "DBG g%d=%%lld\\n", dbg_%d);\n' % (k, k)
                     for k in range(1, n_gates + 1)])
          + ''.join(['    if (dbg_%d) { fprintf(stderr, "DBG fired g%d\\n"); }\n' % (k, k)
                     for k in range(1, n_gates + 1)]))
drv = drv.replace('    fprintf(stderr, "C5 hit=', report + '    fprintf(stderr, "C5 hit=')
old = 'long long v1965_yfb   = 0;'
assert old in drv
drv = drv.replace(old, old + '\n' + defs)

parts = ['// 临时排障 TU（build/v1965_all8/_dbg.py）', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
         shim, 'using namespace AscendC;']
parts += ['extern long long %s;' % s for s in NAMES]
parts += ['extern long long v1965_c6hit;', 'extern long long v1965_us4;', 'extern long long v1965_cells;',
          'extern long long v1965_seg;', 'extern long long v1965_yfb;',
          '#define RADIUS_HAVE_VEC 1', core, drv]
tu = os.path.join(OUTD, '_tu_dbg.cpp')
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('编译失败')

COMBOS = [(6000, 0.5, 8), (6000, 1.0, 16), (6000, 0.25, 8), (2048, 0.5, 8),
          (6000, 2.0, 32), (6000, 0.05, 8), (4096, 0.5, 8), (6000, 1.0, 32)]
for (n, r, half) in COMBOS:
    name = 'dbg-n%d-r%s-h%d' % (n, r, half)
    _nm, c = ab.case_of(name, n, 12288, 2, 10, r, ign=False, dtype='f32',
                        seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                        same=False, bx=1, by=1, half=half)
    cf = os.path.join(OUTD, '_case.txt')
    ab.REF.dump_case(c, cf)
    out = os.path.join(OUTD, '_out.txt')
    p = subprocess.run([exe, cf, out, '40', '0', '0', '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    fired = [ln for ln in err.split('\n') if 'fired' in ln]
    head = next((ln for ln in err.split('\n') if ln.startswith('DBG ok=')), '?')
    print('%-22s rc=%d  %s  %s' % (name, p.returncode, head.strip(), ' '.join(fired)))
