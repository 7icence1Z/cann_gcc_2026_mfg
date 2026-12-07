# -*- coding: utf-8 -*-
"""[v2309-c4arm-clock] 从 v2307 建"臂入口时钟探针"包：两段有界标量忙等，输出中性。

父 = `ops/radius/v2307-c4c6-combo/`（T102 判题 8/8 Pass，sid `6b10dfa485ad43bbe0e4d5a4`，c4 417.491 µs）。
唯一变量 = 两条**只花时间、不改输出**的标量忙等：
  A：`RadiusFlatIdx2` 过完全部入口门、拿到 `gO0` 之后 ⇒ 证"臂到底进没进"（≈35~40 µs）
  B：40 核投票全过、真返回 true 之前 ⇒ 证"臂是否真的跑成了"（≈120~130 µs）
防 DCE：`acc == 0x5DEECE66DULL && a.r < 0.0f` —— `a.r > 0` 已被 L5614 门过 ⇒ 运行时恒假 ⇒ 永不写 GM。

判读：基线 c4 ≈ 417 µs（噪 ±5）
  417–425 不动      ⇒ 臂一次都没进 ⇒ 查 host `USE_CSR` / `SMALL_US` / `Process` 的 `off == 0`
  ≈ 455（+38）      ⇒ 进了但**任一核 over ⇒ 投票回退**（`nqS>QCAP` 或 `trunc && nh<kk`）
  ≈ 580（+163）     ⇒ 进了、投票也过了 ⇒ 成本模型错（臂不比父路径快），停这个方向

用法：python -B build\\clock_mk.py
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2307-c4c6-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2309-c4arm-clock')
if os.path.isdir(DST):
    raise SystemExit('exists: ' + DST)
shutil.copytree(SRC, DST)

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()

ANC_A = '    gO0.SetGlobalBuffer(a.o0); gO1.SetGlobalBuffer(a.o1);\n'
assert s.count(ANC_A) == 1, s.count(ANC_A)
BLK_A = (
    '    // [v2309 PROBE-A] 臂入口时钟：走完全部入口门即执行，输出中性（≈35~40 µs / 次进入）\n'
    '    {\n'
    '        uint64_t acc = 1ULL;\n'
    '        for (int32_t t = 0; t < 12000; ++t) { acc = acc * 6364136223846793005ULL + (uint64_t)t; }\n'
    '        if (acc == 0x5DEECE66DULL && a.r < 0.0f) { u.raw.SetValue((uint32_t)0, (float)-777777.0f); }\n'
    '    }\n'
)

ANC_B = '    if (all) { return false; }\n    return true;\n}\n'
assert s.count(ANC_B) == 1, s.count(ANC_B)
BLK_B = (
    '    if (all) { return false; }\n'
    '    // [v2309 PROBE-B] 臂成功时钟：投票全过、真返回 true 前执行（≈120~130 µs）\n'
    '    {\n'
    '        uint64_t acc = 3ULL;\n'
    '        for (int32_t t = 0; t < 40000; ++t) { acc = acc * 6364136223846793005ULL + (uint64_t)t; }\n'
    '        if (acc == 0x5DEECE66DULL && a.r < 0.0f) { u.raw.SetValue((uint32_t)0, (float)-888888.0f); }\n'
    '    }\n'
    '    return true;\n}\n'
)

s = s.replace(ANC_A, ANC_A + BLK_A).replace(ANC_B, BLK_B)
assert s.count('PROBE-A') == 1 and s.count('PROBE-B') == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)

tot = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    tot += os.path.getsize(os.path.join(DST, rel))
print('kernel = %d B' % os.path.getsize(P))
print('4 files total = %d B  (red 390000 / soft 386000 / target 383000)' % tot)
