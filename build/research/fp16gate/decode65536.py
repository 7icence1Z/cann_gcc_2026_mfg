# -*- coding: utf-8 -*-
# =====================================================================
# [fp16gate] 译码穷举：把**本包 CORE 段里的 `RadiusHalf2Float`**（不是复制品）编进一个
# 小程序，对全部 65536 个 half 位型逐个比 numpy 的 float16->float32（位级相同）。
#
# 为什么必须用包里的函数：本发的 fp16 路径把 y 坐标译码走的就是它（RadiusVecGateScanHalf
# 里的 RadiusHalf2Float），门的余量证明也以"Cast 是精确扩张"为前提 ⇒ 这个前提必须对**这份代码**成立。
#
# 用法：python -B build/research/fp16gate/decode65536.py
# =====================================================================
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

import importlib.util


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')
GXX = r'C:\mingw64\bin\g++.exe'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp')

MAIN = r'''
#include <cstdio>
int main() {
    for (unsigned i = 0; i < 65536u; ++i) {
        const uint16_t h = (uint16_t)i;
        const float f = RadiusHalf2Float(h);
        unsigned u;
        // 逐位打印（NaN 也照位打印，避免打印层归一化）
        __builtin_memcpy(&u, &f, 4);
        printf("%08X\n", u);
    }
    return 0;
}
'''


def main():
    core = SIM.extract_core(PKG)
    with io.open(os.path.join(HERE, 'shim_fp16.h'), 'r', encoding='utf-8') as f:
        shim = f.read()
    tu = os.path.join(HERE, '_tu_decode.cpp')
    parts = ['// 自动生成，勿手改（build/research/fp16gate/decode65536.py）',
             SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', core, MAIN]
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_decode.exe')
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    q = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if q.returncode != 0:
        raise SystemExit('运行失败: %r' % (q.stderr or ''))
    got = np.array([int(t, 16) for t in q.stdout.split()], dtype=np.uint64)
    if got.size != 65536:
        raise SystemExit('输出个数 %d != 65536' % got.size)

    h = np.arange(65536, dtype=np.uint16)
    want = h.view(np.float16).astype(np.float32).view(np.uint32).astype(np.uint64)
    # 次正规/NaN/Inf 全部按位比较；唯一允许的差异是 NaN 的尾数位（硬件可能归一化）
    want_nan = ((want >> 23) & 0xFF) == 0xFF
    want_nan = want_nan & (((want >> 16) & 0x7F) != 0)
    got_nan = ((got >> 23) & 0xFF) == 0xFF
    got_nan = got_nan & (((got >> 16) & 0x7F) != 0)
    bad = (got != want) & ~(want_nan & got_nan)
    nbad = int(np.count_nonzero(bad))

    lines = []
    lines.append('=' * 78)
    lines.append('[fp16gate] RadiusHalf2Float 穷举：全部 65536 个 half 位型 vs numpy')
    lines.append('=' * 78)
    lines.append('  源: ops/radius/v328-vecgate-fp16/op_kernel/radius.cpp 的 CORE 段')
    lines.append('  NaN 归一化豁免: %d 个位型（两侧都是 NaN，尾数位允许不同）'
                 % int(np.count_nonzero(want_nan & got_nan)))
    lines.append('  位级不一致: %d / 65536' % nbad)
    if nbad:
        idx = np.nonzero(bad)[0][:10]
        for i in idx:
            lines.append('   0x%04X: got %08X want %08X' % (i, got[i], want[i]))
    lines.append('  次正规（exp==0 且 mant!=0）位型 %d 个，其中不一致 %d 个'
                 % (int(np.count_nonzero(((h >> 10) & 0x1F) == 0) ) - 2,
                    int(np.count_nonzero(bad & (((h >> 10) & 0x1F) == 0)))))
    lines.append('')
    lines.append('RESULT: %s' % ('PASS 译码逐位相同' if nbad == 0 else 'FAIL'))
    txt = '\n'.join(lines)
    print(txt)
    with io.open(os.path.join(HERE, 'decode65536_report.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    return 0 if nbad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
