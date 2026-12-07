# -*- coding: utf-8 -*-
"""把 NOTES.md 里那批 v940 旧行号锚点换成本包（插入代码后）的真实行号。

旧锚点全部来自 v940-c2vec 的行号（我在 v1606 里前插了约 160 行 ⇒ 全部下移）。
每个新值都由 grep/read 在本包 op_kernel/radius.cpp 上重新核对过。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'ops/radius/v1606-halff16/NOTES.md'
SUBS = [
    ('（`RadiusHitKeep` 直接调本文件 L128 的 `RadiusDist2`）',
     '（`RadiusHitKeep` 直接调本文件 L129 的 `RadiusDist2`）'),
    ('### 3.3 `RadiusHalf2Float`（L1141–1143）只解 y，`x` 走整块 `Cast`（L1189）—— 两者**不许混**',
     '### 3.3 `RadiusHalf2Float`（L105）只解 y，`x` 走整块 `Cast`（L1288）—— 两者**不许混**'),
    ('只是把解码出的 half **位型**（取反号位）写进 `hqy`；`x` 的整块 `Cast` 被**整段删掉**（L1271 的 `DataCopy` 之后不再 `Cast`），',
     '只是把解码出的 half **位型**（取反号位）写进 `hqy`（L1214–1216 解出 fp32、L1222–1224 另存 half 位型）；'
     '`x` 的整块 `Cast` 被**整段删掉**（L1271 的 `DataCopy` 之后不再 `Cast`，对比 fp32/fp16 回退臂的 L1288），'),
    ('| `nseg` | L1338 | `al >> 5`（分段压实的分段数，本包**不改**代码，只是共享同一个 `al`） |',
     '| `nseg` | L1484 | `al >> 5`（分段压实的分段数，本包**不改**代码，只是共享同一个 `al`） |'),
    ('（L949–950，只有 `k<64 ∧ D=2 ∧ !fp16` 才 512）',
     '（L980，只有 `k<64 ∧ D=2 ∧ !fp16` 才 512）'),
    ('单价来源：`rho = 0.156 cyc/(查询,点)`（`radius.cpp` L1811 注释，由 c4/c5 真机基线反解）',
     '单价来源：`rho = 0.156 cyc/(查询,点)`（本文件 L1982 `armWorth` 里的那个 `0.156f`，由 c4/c5 真机基线反解）'),
    ('* **`c5` 不在本包**：c5 走 cells 臂（`RadiusQueryCells`），它自己的 `Cast` 在 L1468，',
     '* **`c5` 不在本包**：c5 走 cells 臂（`RadiusQueryCells`，定义 L1856、入口 L1985），它自己的整块 `Cast` 在 L1635，'),
    ('* `RadiusVecGateScanHalf`（L1859）是 fp16 的**回退臂**（`RadiusGridScan` 返回 `false` 时才走），',
     '* `RadiusVecGateScanHalf`（定义 L677、调用 L2026）是 fp16 的**回退臂**（`RadiusGridScan` 返回 `false` 时才走），'),
    ('`RadiusRunRange` 的路由（L1798–1867 逐字未改）',
     '`RadiusRunRange` 的路由（L1950–2035 逐字未改：fp32 门 L2007/L2009、fp16 门 L2024/L2026、cells 门 L1985）'),
    ('| `RadiusGridScan`（L972）|',  # 占位：本项不存在则跳过
     '| `RadiusGridScan`（L972）|'),
]
t = io.open(P, encoding='utf-8', newline='').read()
n = 0
for a, b in SUBS:
    if a == b:
        continue
    if a not in t:
        print('MISS: %s' % a[:70])
        continue
    t = t.replace(a, b)
    n += 1
# 补一条：把 §1 表格里对 `RadiusGridScan` 的定义行也标出来（若尚未出现）
if '（定义 L972）' not in t:
    t = t.replace('`RadiusGridScan<DD, FP16>` 在 `FP16 == true` 时',
                  '`RadiusGridScan<DD, FP16>`（定义 L972）在 `FP16 == true` 时', 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('replaced %d/%d' % (n, len(SUBS)))
print('CRLF =', t.count('\r\n'), ' len =', len(t.encode('utf-8')))
