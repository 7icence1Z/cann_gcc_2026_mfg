# -*- coding: utf-8 -*-
"""建 ops/radius/v247-onecore = v218，唯一变量：block_dim 从 min(AIV核数, m) 改成 1（真机单核对照）。

用途（评审口径）：把"跨核写回/缓存行"这个变量从读数里移走。
kernel / tiling / tiling_key 与 v218 **逐字节相同** ⇒ 门禁 S6 仍应逐元素等于 wrap-attrlocal-global-scan。
"""
import difflib
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v218-wrapscan'
DST = ROOT / 'ops/radius/v247-onecore'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / 'op_host/radius.cpp'
txt = p.read_bytes().decode('utf-8')
assert '\r\n' not in txt

OLD = """        // 查询是唯一的并行轴 ⇒ 核数不超过查询数；查询为 0 时也要开 1 个核（框架要求 >= 1）
        int32_t block_dim = num_cores_aiv;
        if (m > 0 && m < static_cast<int64_t>(block_dim)) {
            block_dim = static_cast<int32_t>(m);
        }
        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);
"""
NEW = """        // [v247] 单核对照：**唯一变量** = 块数。原 v218 用 min(AIV 核数, 查询数)；
        //   本包固定 1 核，把"跨核写回 / 缓存行 / 分核边界"这一整类变量从读数里移走。
        //   语义（扫描窗、起点、剔除、K 截断、槽位布局、workspace=0）逐字节不变。
        //   ⚠️ 只用于定位，不作为最终包（大用例会被单核拖慢）。
        int32_t block_dim = 1;
        (void)num_cores_aiv;
        context->SetBlockDim(block_dim);
"""
assert txt.count(OLD) == 1
txt = txt.replace(OLD, NEW)
assert 'SetBlockDim(1)' not in txt and 'block_dim = 1;' in txt
p.write_bytes(txt.encode('utf-8'))
assert p.read_bytes().count(b'\r\n') == 0


def md5(x):
    return hashlib.md5(Path(x).read_bytes()).hexdigest().upper()


print('host    md5 =', md5(p), p.stat().st_size, 'B')
for f in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    print('%-30s md5 = %s  %d B' % (f, md5(DST / f), (DST / f).stat().st_size))
a = (SRC / 'op_host/radius.cpp').read_bytes().decode('utf-8').split('\n')
b = txt.split('\n')
d = [l for l in difflib.unified_diff(a, b, lineterm='') if l[:1] in '+-' and l[:3] not in ('+++', '---')]
print('host diff 行数 =', len(d))
for l in d:
    print('   ', l)
