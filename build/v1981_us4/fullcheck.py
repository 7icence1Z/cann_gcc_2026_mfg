# -*- coding: utf-8 -*-
"""整文件语法门（v1981 私有，非常设门禁）。

与 `build/v1978_all8/fullcheck.py` **同源同开关**，只把包名默认值与输出目录挪到本目录，
`inc/` 直接复用 `build/v1978_all8/inc`（只补平台名字、不补语义）。

为什么必须另建：`_suite_vec/_suite_cells/_suite_seg/v1032_pc` 全部只编译
`[CORE-BEGIN]..[CORE-END]` 之间的原文 ⇒ `KernelRadius` 类、`SetTiling`、
`Process()`、`__global__ radius()` 入口**一次都没进过编译器**（v980 的盲点）。

用法: python -B build/v1981_us4/fullcheck.py [包名]
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1981-us4-pipesplit'
GXX = r'C:\mingw64\bin\g++.exe'

spec = importlib.util.spec_from_file_location(
    'rh', os.path.join(ROOT, 'tools', 'radius_hostsim.py'))
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
INC = os.path.join(ROOT, 'build', 'v1978_all8', 'inc')
OUT = os.path.join(HERE, '_tu_full.cpp')
# 本地 shim 的已知缺口（与 v1978_all8/fullcheck.py 同一处、同一理由，行数/字节数不变）：
#   `HardEvent::MTE2_S` 在 shim 的 enum 里不存在（真机有；先例 pinv_compact.h:24）。
SHIM_FIX = [('HardEvent::MTE2_S', 'HardEvent::MTE2_V')]

with io.open(KERNEL, encoding='utf-8', newline='') as f:
    KSRC = f.read()
for a, b in SHIM_FIX:
    n = KSRC.count(a)
    if n:
        print('   [shim 缺口] %s -> %s  ×%d' % (a, b, n))
    KSRC = KSRC.replace(a, b)
KPATCH = os.path.join(HERE, '_kernel_full.cpp')
with io.open(KPATCH, 'w', encoding='utf-8', newline='\n') as f:
    f.write(KSRC)

with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'),
             encoding='utf-8') as f:
    SHIM = f.read()

parts = [rh.PRELUDE, rh.HELPER, rh.HALF_REF,
         # ★ 必须与门禁同一组开关：CORE 里 `#if defined(FPGATE_LAND)` 的 shim 补丁只在这时存在。
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         SHIM,
         'using namespace AscendC;\n',
         '#define RADIUS_HAVE_VEC 1\n',
         '#include "%s"\n' % KPATCH.replace('\\', '/')]
with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))

cmd = [GXX, '-fsyntax-only', '-std=c++17', '-w',
       '-I', INC,
       '-I', os.path.join(ROOT, 'tools'),
       '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
       '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel'),
       OUT]
print('== 整文件语法门：%s' % PKG)
p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                   errors='replace')
errs = [l for l in (p.stdout + p.stderr).split('\n') if 'error:' in l]
for l in errs[:12]:
    print('   ' + l.strip())
print('RESULT: %s   (%d 个 error)' % ('PASS' if not errs else 'FAIL', len(errs)))
sys.exit(0 if not errs else 1)
