# -*- coding: utf-8 -*-
"""Retarget the copied v2084 gate script onto v2087-c4c5-o1s2 (idempotent)."""
import pathlib

p = pathlib.Path('build/v2087_gate/gate_v2087_csr.py')
t = p.read_text(encoding='utf-8')
reps = [
    ('"""34-case 40-thread gate for ops/radius/v2084-c4c5-batch.',
     '"""34-case 40-thread gate for ops/radius/v2087-c4c5-o1s2.'),
    ('PKG = "v2084-c4c5-batch"', 'PKG = "v2087-c4c5-o1s2"'),
    ('OUT = ROOT / "build" / "v2084_gate"', 'OUT = ROOT / "build" / "v2087_gate"'),
    ("m.OUTD = \"os.path.join(ROOT, 'build', 'v2084_gate', '_out')\"",
     "m.OUTD = \"os.path.join(ROOT, 'build', 'v2087_gate', '_out')\""),
    ('build/v2084_gate/gate_v2084_csr.py', 'build/v2087_gate/gate_v2087_csr.py'),
    ('   * 探针 12 = 每批 `nb - 1` 的累加 ⇒ **批化触发次数**',
     '   * 探针 12 = 每批 `nb - 1` 的累加 ⇒ **铺宽量**（Σ(nb-1)；>0 才算 Stage-5 查询铺进 lane 真跑）'),
    ('# [v2084] 值累加 = 本包每批省掉的 drain 数',
     '# [v2087] 值累加 = 本包 (nb-1) 之和 = 查询铺宽量'),
    ('本包相对 v2072 只有两处改动（见包内 NOTES.md §2 变更 1/2），门禁在 v2072 的',
     '本包相对 v2072 只有一处改动（见包内 NOTES.md §2），门禁在 v2072 的'),
]
for a, b in reps:
    if a in t:
        t = t.replace(a, b, 1)
p.write_text(t, encoding='utf-8', newline='\n')
print('patched bytes', len(t.encode('utf-8')))
