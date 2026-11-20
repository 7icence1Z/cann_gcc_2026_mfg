# -*- coding: utf-8 -*-
"""建 ops/radius/v250-tinycore = v219-wraplocal（H_local 语义）+ **按 shape 门控的单核**。

门控：只在"小 shape"（`m*k <= 400` 且 `m <= 128`）上把块数压到 1，
其余（含用例 1：`m*k = 2400`、`m = 75`）保持 `min(AIV核数, m)`。
⇒ 相对第 24 炮（`v249-localone`，无条件单核 ⇒ 用例 6 超时整炮作废）唯一变量 = 块数门控；
   相对第 23 炮（`v247-onecore`，无条件单核、全局号 row1）唯一变量 = row1 坐标系。
"""
import difflib
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v219-wraplocal'
DST = ROOT / 'ops/radius/v250-tinycore'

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
NEW = """        // 查询是唯一的并行轴 ⇒ 核数不超过查询数；查询为 0 时也要开 1 个核（框架要求 >= 1）
        int32_t block_dim = num_cores_aiv;
        if (m > 0 && m < static_cast<int64_t>(block_dim)) {
            block_dim = static_cast<int32_t>(m);
        }
        if (block_dim < 1) { block_dim = 1; }
        // [v250] 小 shape 单核门控。第 23 炮（v247-onecore）无条件单核读出让用例 2 首次到 0.81875，
        //   但第 24 炮（v249-localone，同样无条件单核）在用例 6 上 TLE 并把整炮抹成 Skipped。
        //   ⇒ 单核只能对**小 shape** 启用：E = m*k <= 400 且 m <= 128（用例 2 的 E2 ∈ {160,320}、M2 ≈ 5–10）。
        //   用例 1 是 m*k = 2400、m = 75 ⇒ 门控为假 ⇒ 与 v218/v219 逐位相同的多核路径 ⇒ 仍 Pass 且不慢。
        const int64_t elems = m * static_cast<int64_t>(k);
        if (m > 0 && m <= 128 && elems <= 400) {
            block_dim = 1;
        }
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
a = (SRC / 'op_host/radius.cpp').read_bytes().decode('utf-8').split('\n')
b = txt.split('\n')
d = [l for l in difflib.unified_diff(a, b, lineterm='') if l[:1] in '+-' and l[:3] not in ('+++', '---')]
print('host diff 行数 =', len(d))
for l in d:
    print('   ', l)
