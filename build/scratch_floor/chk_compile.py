# -*- coding: utf-8 -*-
"""v572 内核的本机 g++ 语法/类型检查（只编不跑）。

只提供签名（shim_compile.h），不对语义负责；目的是在交付前抓拼写、参数个数、
类型不匹配、未声明成员这类"必然编不过"的错误。两个 dtype 各编一遍。
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v572-scratch-floor')
HERE = os.path.join(ROOT, 'build', 'scratch_floor')
GXX = r'C:\mingw64\bin\g++.exe'

PRELUDE = '''
// ==== 编译检查 TU（build/scratch_floor/chk_compile.py 生成，勿手改）====
#include <cstdint>
#include "shim_compile.h"
using namespace AscendC;

#define REGISTER_TILING_DEFAULT(T) static_assert(sizeof(T) > 0u, "tiling")
#define GET_TILING_DATA_WITH_STRUCT(T, var, tiling) \\
    T var {};                                       \\
    (void)(tiling)
'''


def strip_includes(src):
    out = []
    for line in src.split('\n'):
        t = line.strip()
        if t.startswith('#include') and ('kernel_operator.h' in t or 'radius_tiling.h' in t
                                        or 'tiling_key_radius.h' in t):
            continue
        out.append(line)
    return '\n'.join(out)


def main():
    kernel = strip_includes(io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'),
                                   encoding='utf-8', newline='').read())
    tiling = strip_includes(io.open(os.path.join(PKG, 'op_kernel', 'radius_tiling.h'),
                                    encoding='utf-8', newline='').read())
    tu = '\n'.join([
        PRELUDE,
        tiling,
        kernel,
        '// 两个 dtype 各实例化一次',
        'template __global__ void radius<float>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);' if False else
        'template void radius<float>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);',
        'template void radius<half>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);',
        '',
    ])
    path = os.path.join(HERE, '_chk_tu.cpp')
    io.open(path, 'w', encoding='utf-8', newline='\n').write(tu)
    obj = os.path.join(HERE, '_chk_tu.o')
    p = subprocess.run([GXX, '-c', '-O0', '-std=c++17', '-w', '-ffp-contract=off',
                        '-I' + HERE, '-o', obj, path],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    msg = ((p.stdout or '') + (p.stderr or '')).strip()
    print('=== v572-scratch-floor compile rc=%d  tu=%d B' % (p.returncode, len(tu)))
    if p.returncode != 0:
        print(msg[:6000])
    errs = [l for l in msg.split('\n') if 'error' in l.lower()]
    print('   errors = %d' % len(errs))
    for l in errs[:20]:
        print('   ', l[:200])
    return 0 if p.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
