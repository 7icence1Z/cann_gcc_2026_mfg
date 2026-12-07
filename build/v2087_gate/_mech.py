# -*- coding: utf-8 -*-
"""机制证据：把 v2087 的探针 12 从 `nb-1` 换成 `nb>=5 ? 1 : 0`（只统计"铺宽到 5~8"的批数），
生成 debug 内核 + debug 驱动，跑三个代表用例，证明 `nb>4` 真的发生过。

甲：内核探针 `nbx` 只累加 `nb-1` ⇒ Σ>0 也可能是 nb=2..4（父包本来就有）；
乙：本脚本把同一个累加槽换成布尔计数 ⇒ Σ>0 才等价于"批宽 5~8 真的跑到"。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PKG = ROOT / 'ops' / 'radius' / 'v2087-c4c5-o1s2' / 'op_kernel' / 'radius.cpp'
DBG = ROOT / 'build' / 'v2087_gate' / '_dbg'
DBG.mkdir(parents=True, exist_ok=True)

ker = PKG.read_text(encoding='utf-8')
old = 'RadiusProbeHook(12, (int32_t)(nb - 1));'
new = 'RadiusProbeHook(12, (int32_t)((nb >= 5) ? 1 : 0));   // [mech] 只数"批宽 >= 5"的批'
assert old in ker
dbgker = DBG / 'kern_nb5.cpp'
dbgker.write_text(ker.replace(old, new, 1), encoding='utf-8', newline='\n')

gend = ROOT / 'build' / 'v2087_gate' / '_run_matrix.py'
src = gend.read_text(encoding='utf-8')
old2 = "KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')"
new2 = "KERNEL = os.path.join(ROOT, 'build', 'v2087_gate', '_dbg', 'kern_nb5.cpp')"
assert old2 in src, 'driver anchor missing'
out = ROOT / 'build' / 'v2087_gate' / '_run_matrix_mech.py'
out.write_text(src.replace(old2, new2, 1), encoding='utf-8', newline='\n')
print('wrote', dbgker, 'and', out)
