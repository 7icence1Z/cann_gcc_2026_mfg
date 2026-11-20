# -*- coding: utf-8 -*-
"""建 ops/radius/v249-localone = v219-wraplocal + **blockDim 固定 1**（唯一相对 v219 的改动）。

相对第 23 炮（`v247-onecore` = `v218` + 单核，用例 2 读 `0.81875`）只差**一件事**：
`row1` 从全局号 `j` 换成批内局部号 `j - xb`（`wrap-attrlocal-local-scan` 这一格）。

为什么下一个打这个：`0.81875 ⇒ 2p = F + r/E ≈ 1.6375`，`F ≤ 1` ⇒ `r/E ≥ 0.625`
⇒ "批 0 的槽全对、批 ≥1 的槽一个不对"这一种结构就足以解释读数（`f₀ ≈ 0.625`）。
而"批 ≥1 只错在 `row1` 坐标系"正是 `H_local` 的闭式预测 `p = (1 + f₀)/2` ⇒ 换成局部号应读 **`1.0`**。
"""
import difflib
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v219-wraplocal'
DST = ROOT / 'ops/radius/v249-localone'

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
NEW = """        // [v249] 单核：与第 23 炮（v247-onecore）同口径。评审要求"只改核数做真机对照"，
        //   本包把核数固定在 1，于是与 v247 的差别**只剩 row1 坐标系这一条语义**。
        int32_t block_dim = 1;
        (void)num_cores_aiv;
        context->SetBlockDim(block_dim);
"""
assert txt.count(OLD) == 1
txt = txt.replace(OLD, NEW)
p.write_bytes(txt.encode('utf-8'))
assert p.read_bytes().count(b'\r\n') == 0


def md5(x):
    return hashlib.md5(Path(x).read_bytes()).hexdigest().upper()


print('host   md5 =', md5(p), p.stat().st_size, 'B')
for f in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    print('%-30s md5 = %s  %d B' % (f, md5(DST / f), (DST / f).stat().st_size))
# 与 v247 的 kernel 差异应当 = "全局号 → 局部号" 那一组（4+1 处 emit + 5 处剔除）
a = (ROOT / 'ops/radius/v247-onecore/op_kernel/radius.cpp').read_bytes().decode('utf-8').split('\n')
b = (DST / 'op_kernel/radius.cpp').read_bytes().decode('utf-8').split('\n')
d = [l for l in difflib.unified_diff(a, b, lineterm='') if l[:1] in '+-' and l[:3] not in ('+++', '---')]
print('相对 v247 的 kernel diff 行数 =', len(d))
for l in d:
    print('   ', l)
