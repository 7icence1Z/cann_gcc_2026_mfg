# -*- coding: utf-8 -*-
"""v2324 = `v2202-c5-cidfold`（历史最高 39.13 分，5859 行瘦底座）+ 两处已判题兑现的改动。

为什么换到底座（lead 100 发普查）：
  `v2202` 的 c1/c7/c8 = 6.890 / 7.057 / 6.817，而 `v2265`（6134 行，重 275 行）是 7.04/7.2x/7.29；
  `v2265` 只在 c4/c6 略好（415/180.7 vs 421.2/191.5）—— 按 score 斜率折算，
  **薄底座的 +0.6 均分远大于 c4/c6 的 ~0.05** ⇒ T105 应压在 `v2202` 薄底座上。

本包只叠两件**单独判题兑现过**的事：
  1) `segA = false`                                    —— c2 7.243 -> 6.713（T88/T89 双发）
  2) `RadiusC3Stream<2,true>`（逐字节搬自 v2264）        —— c3 66.040 -> 61.458（T93，sid 6b1070d985ad43bbe081bd6c）
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2202-c5-cidfold')
DONOR = os.path.join(ROOT, 'ops', 'radius', 'v2264-c3-stream')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2324-cidfold-stream')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
k = rd(KP)

dk = rd(os.path.join(DONOR, 'op_kernel', 'radius.cpp')).split('\n')
SHIM = '#ifdef RADIUS_CPU_SHIM'
st = None
for j, l in enumerate(dk):
    if l.startswith('// [v2264 · 唯一变量]'):
        st = j - 1
        break
assert st is not None
e = None
for j, l in enumerate(dk):
    if l == SHIM:
        q = j - 1
        while dk[q].strip() == '' or dk[q].lstrip().startswith('//'):
            q -= 1
        assert dk[q] == '}', repr(dk[q])
        e = q
        break
assert e is not None
ARM = '\n'.join(dk[st:e + 1])
assert 'struct RadiusC3UB' in ARM and 'bool RadiusC3Stream(' in ARM

assert k.count(SHIM) == 1
k = k.replace(SHIM, ARM + '\n\n' + SHIM, 1)

FP16CSR = 'if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }'
assert k.count(FP16CSR) == 1
i = k.find(FP16CSR)
ls = k.rfind('\n', 0, i) + 1
k = k[:ls] + k[ls:i] + 'if (RadiusC3Stream<2, true>(args_)) { return; }\n' + k[ls:]

OLD_SEGA = ('const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) '
            '&& (kk < 64) && (!gate322);')
assert k.count(OLD_SEGA) == 1
k = k.replace(OLD_SEGA,
              'const bool segA = false; (void)gate322;   // [v2324] c2 历史最好：关 segA（T88/T89 双发 c2 -0.53 us）')
wr(KP, k)

k = rd(KP)
assert ARM in k, '臂不是逐字节'
assert k.count('RadiusC3Stream') == 2, k.count('RadiusC3Stream')
assert 'const bool segA = false;' in k
assert '[CORE-BEGIN]' in k and '[CORE-END]' in k
total = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    bb = open(os.path.join(DST, rel), 'rb').read()
    total += len(bb)
    print('%-26s %7d B  crlf=%d bom=%d' % (rel, len(bb), bb.count(b'\r\n'), 1 if bb[:3] == b'\xef\xbb\xbf' else 0))
print('4 files total = %d B' % total)
assert total < 386000, total
print('OK')
