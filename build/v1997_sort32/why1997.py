# -*- coding: utf-8 -*-
# =====================================================================
# [v1997 私有诊断]  "为什么 40 个核一个都没进 `RadiusGrid2DSort32`？"
#   做法：把臂体内**每一个** `return` 换成「记下本源行号 + return」，
#   每核只留**第一条**触发的那道闸（`g_first[bid]`），再加一张全局直方图。
#   退出时打印 `行号 -> 源码` 对照，一眼看出是哪道闸把整格拒了。
#
# 用法: python -B build/v1997_sort32/why1997.py [n m k r]
# =====================================================================
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
PKG = 'v1997-c6-sort32-anyk'
GXX = r'C:\mingw64\bin\g++.exe'
BN = 40

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF
SIM = ab.SIM

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

lines = ksrc.split('\n')
i0 = next(i for i, l in enumerate(lines)
          if l.startswith('__aicore__ bool RadiusGrid2DSort32(const RadiusCoreArgs'))
i1 = next(i for i, l in enumerate(lines) if l.startswith('    // [v1997] MARK_DONE'))
# 函数末尾：MARK_DONE 之后第一个 "    return true;" 再跟 "}"
j = i1
while not (lines[j].strip() == 'return true;' and lines[j + 1] == '}'):
    j += 1
i2 = j
print('[dbg] 臂体 = L%d..L%d（%d 行）' % (i0 + 1, i2 + 1, i2 - i0 + 1))

label = {}
out = []
for idx, l in enumerate(lines):
    if i0 <= idx <= i2:
        m = re.match(r'^(\s*)(return (?:false|true);)(.*)$', l)
        if m:
            ind, ret, rest = m.group(1), m.group(2), m.group(3)
            lid = idx + 1
            label[lid] = l.strip()
            l = '%sif (g_v1997_first[(int)a.bid] == 0) { g_v1997_first[(int)a.bid] = %d; }\n' \
                '%s++g_v1997_gate[%d]; %s%s' % (ind, lid, ind, lid, ret, rest)
        elif l.strip() == '// [v1997] MARK_ENTER':
            l = l + '\n    if (g_v1997_first[(int)a.bid] == 0) { g_v1997_first[(int)a.bid] = -1; }'
    out.append(l)
ksrc = '\n'.join(out)

kpath = os.path.join(OUTD, '_k_why.cpp')
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)

with io.open(os.path.join(OUTD, 'shim1997.h'), encoding='utf-8') as f:
    shim = f.read()

COUNTERS = r'''
static const int *g_v1997_lut = nullptr;
struct V1997Why {
    ~V1997Why() {
        fprintf(stderr, "[WHY] 每核第一条触发的闸（-1 = 进臂了；0 = 没进函数）:\n");
        for (int i = 0; i < 128; ++i) {
            if (g_v1997_first[i] == 0) { continue; }
            fprintf(stderr, "[WHY] bid=%3d first=%d\n", i, g_v1997_first[i]);
        }
        fprintf(stderr, "[WHY] 闸直方图（全部命中次数）:\n");
        for (int i = 0; i < 8192; ++i) {
            if (g_v1997_gate[i] == 0) { continue; }
            fprintf(stderr, "[WHY] L%-5d n=%-4d %s\n", i, g_v1997_gate[i],
                    (i >= 1 && i <= 8192) ? g_v1997_lut_src[i - 1] : "?");
        }
    }
};
static V1997Why g_v1997_why;
'''

tu = os.path.join(OUTD, '_tu_why.cpp')
parts = [SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
         'static long long g_v1997_first[128];\n',
         'static long long g_v1997_gate[8192];\n',
         'static const char *g_v1997_lut_src[8192];\n',
         f'#include "{kpath.replace(chr(92), "/")}"\n',
         f'#include "{os.path.join(OUTD, "drv1997.cpp").replace(chr(92), "/")}"\n',
         COUNTERS]
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))

# 源码对照表用 Python 侧生成（避免往 C++ 里塞几百个中文字符串）
srcs = []
for i in range(1, 8193):
    srcs.append(label.get(i, '-'))
lut = os.path.join(OUTD, '_why_lut.txt')
with io.open(lut, 'w', encoding='utf-8', newline='\n') as f:
    for i, s in enumerate(srcs, 1):
        f.write('%d\t%s\n' % (i, s))

exe = os.path.join(OUTD, '_why1997.exe')
cmd = [GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu,
       '-I', os.path.join(ROOT, 'build', 'v1978_all8', 'inc'),
       '-I', os.path.join(ROOT, 'tools'),
       '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
       '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')]
p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout)
    print(p.stderr[:8000])
    raise SystemExit('编译失败')
print('COMPILE OK')

arg = sys.argv[1:]
n, m, k, r = (int(arg[0]), int(arg[1]), int(arg[2]), float(arg[3])) if len(arg) >= 4 \
    else (8192, 3200, 7, 9.22)
rng = np.random.default_rng((zlib.crc32(b'seedA') & 0xFFFF) + 17)
gx = ab.cloud(rng, n, 2)
gy = ab.cloud(rng, m, 2)
c = REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f32')
cpath = os.path.join(OUTD, '_c_why.txt')
REF.dump_case(c, cpath)
opath = os.path.join(OUTD, '_o_why.txt')
p = subprocess.run([exe, cpath, opath, str(BN), '0', 'A', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
got = REF.load_out(opath)
exp = REF.golden(c, {'excl': 'attr'})
print('n=%d m=%d k=%d r=%.3f diff=%d rc=%d' % (n, m, k, r, int((got != exp).sum()), p.returncode))
luts = {}
for ln in io.open(lut, encoding='utf-8').read().split('\n'):
    if '\t' in ln:
        a, b = ln.split('\t', 1)
        luts[int(a)] = b
for ln in p.stderr.splitlines():
    if ln.startswith('[WHY] L'):
        mm = re.match(r'\[WHY\] L(\d+)\s+n=(\d+)\s+(.*)', ln)
        if mm:
            print('  L%-5s x%-3s %s' % (mm.group(1), mm.group(2), mm.group(3)))
    else:
        print(ln)
