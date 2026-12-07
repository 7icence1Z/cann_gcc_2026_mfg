# -*- coding: utf-8 -*-
"""[v2600 临时探针包] 在 48-AIV 的 910B2 上模拟判题 910B4 的 40 核拓扑。

只改 host 第 179 行：`block_dim = num_cores_aiv` -> `min(num_cores_aiv, 40)`。
后续 wide_axis/cap/bstar 全部沿用原逻辑 ⇒ wide 格 blockDim=40、非 wide 格仍 20（与判题一致）。
不传 `num_cores_aiv` 的其它用途（USE_CSR 门仍是 ==40 ⇒ devlab 上仍关 CSR），
故本探针回答的是「RunRange 里 cells vs Tile4Scan 在 40 核下的相对差」，不是 CSR 抢占后行为。
"""
import io
import os
import shutil
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = HERE

OLD = '        int32_t block_dim = num_cores_aiv;'
NEW = ('        int32_t block_dim = num_cores_aiv;\n'
       '        if (block_dim > 40) { block_dim = 40; }   // [v2600 ab40 probe] 判题 910B4 = 40 AIV')


def build(srcpkg, dst):
    d = os.path.join(OUT, dst)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    for sub in ('op_kernel', 'op_host'):
        shutil.copytree(os.path.join(ROOT, 'ops', 'radius', srcpkg, sub), os.path.join(d, sub))
    hp = os.path.join(d, 'op_host', 'radius.cpp')
    t = io.open(hp, encoding='utf-8', newline='').read()
    assert t.count(OLD) == 1, (dst, t.count(OLD))
    io.open(hp, 'w', encoding='utf-8', newline='\n').write(t.replace(OLD, NEW))
    for p in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
              'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        b = io.open(os.path.join(d, p), 'rb').read()
        print('%-6s %-28s %7d B  md5 %s  crlf %d' % (
            dst, p, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))


build('v2571-yub', 'base40')
build('v2600-c6cells', 'cand40')
