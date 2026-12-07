# -*- coding: utf-8 -*-
"""v2322 = v2320-c3stream-sega + 【c4 单比特探针】强制 `spOK = false`（只限 fp32-D=2 档）。

为什么要这个：真机 `DD==2` 的 `RadiusSortCalib` 只有 256 腿能过（`spNmax=256`），而 c4 在 `Gs=32`
时 `al64` 恰好 192~256（贴顶）⇒ 本地 `run_suite` 的 `spOK=0` 是 fixture `m` 太小（qn<2）的假象，
真机上 c4 很可能**已经在走整池排序快路**。此包把这条快路关掉，一个读数就能定性：

- c4 变慢 ⇒ 快路在跑且赚钱 ⇒ 下一炮去"稳住 al64 <= 256"（合并 3 条 run 的 8 对齐 padding）；
- c4 不变/变快 ⇒ 快路对 c4（k=64, al64=256）是负担 ⇒ 转去砍逐查询向量链。

`spOK=false` 走的是**既有 fallback 路径**（其它格本来就有格走它）⇒ 语义由构造保证。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2320-c3stream-sega')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2322-c4-nosp')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
k = rd(KP)

OLD = """                spOK = spCal && (al64 <= spNmax);
            }"""
NEW = """                spOK = spCal && (al64 <= spNmax);
            }
            // ===== [v2322 · 唯一变量] c4 单比特探针：关掉整池排序快路，只走既有逐查询 fallback =====
            //   真机 `DD==2` 的 `RadiusSortCalib` 只有 256 腿（`spNmax=256`），c4 在 `Gs=32` 时
            //   `al64 = 192~256` 贴顶 ⇒ 快路是否在跑目前**只有本地假象**（本地 fixture `m` 太小 ⇒ `qn<2`）。
            //   本行让 c4 强制走 fallback：变慢 ⇒ 快路在赚；不变/变快 ⇒ 快路是负担。
            if ((DD == 2) && !FP16 && !kW && !haloG) { spOK = false; }"""
assert k.count(OLD) == 1, k.count(OLD)
k = k.replace(OLD, NEW, 1)
wr(KP, k)

k = rd(KP)
assert 'v2322' in k and k.count('spOK = false;') == 1, k.count('spOK = false;')
assert k.count('RadiusC3Stream') == 2 and 'RadiusFlatIdx2' not in k
total = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    bb = open(os.path.join(DST, rel), 'rb').read()
    total += len(bb)
    print('%-26s %7d B  crlf=%d' % (rel, len(bb), bb.count(b'\r\n')))
print('4 files total = %d B' % total)
assert total < 386000, total
print('OK')
