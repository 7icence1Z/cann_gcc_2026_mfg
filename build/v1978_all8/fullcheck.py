# -*- coding: utf-8 -*-
"""整文件语法门（v1978 私有，非常设门禁）。

为什么必须另建：`_suite_vec/_suite_cells/_suite_seg/v1032_pc` 全部只编译
`[CORE-BEGIN]..[CORE-END]` 之间的原文 ⇒ `KernelRadius` 类、`SetTiling`、
`Process()`、`__global__ radius()` 入口**一次都没进过编译器**。
v980（unsigned↔float）与 v1975 血统的入口拼错都是这一处盲点。

本脚本把**整文件**塞进一个 TU（宿主侧 PRELUDE/HELPER/HALF_REF + shim 桩），
跑 `g++ -fsyntax-only`。它只证明"名字/类型用的对"，不证明真机语义。

用法: python -B build/v1978_all8/fullcheck.py [包名]
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1978-all8-clean'
GXX = r'C:\mingw64\bin\g++.exe'

spec = importlib.util.spec_from_file_location(
    'rh', os.path.join(ROOT, 'tools', 'radius_hostsim.py'))
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
INC = os.path.join(HERE, 'inc')
OUT = os.path.join(HERE, '_tu_full.cpp')
# 本地 shim 的**已知缺口**，只为让语法门能继续往下走；每一条都必须在 NOTES.md 留痕。
#   ① `HardEvent::MTE2_S`：shim 的 `enum class HardEvent` 没有这一项（真机有；
#      同平台真机先例 refs/others/code/op_kernel/pinv_compact.h:24 就是 MTE2_S）⇒
#      在**编译副本**里换成同族的 MTE2_V（行数/字节数不变 ⇒ 报错行号仍与源文件对齐）。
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
         # ★ 必须与门禁同一组开关：CORE 里那段 `#if defined(FPGATE_LAND)`
         #   的 shim 补丁（`Cast(int64<-int32)` / `Cast(int32<-float)`）只在这时存在。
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
