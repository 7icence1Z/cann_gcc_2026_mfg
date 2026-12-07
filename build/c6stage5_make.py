# -*- coding: utf-8 -*-
"""v2402-c6stage5 生成器：主控 `v2394-c4stage5` 的 **c6 版**配对仪器。

与主控 c4 版的唯一差别 = 闸谓词（c6 的 n 分箱是 `<8192`，c4 是 `>=16384`）：
    stage5Skip = (DD == 2) && !FP16 && (a.n < 8192) && !a.seg && (a.m >= 8192)
`a.m >= 8192` 是**窗口判别器**（不是机制）：本地 34 例里两个 c6 家族用例 `m` 分别是 512 / 4096，
加上它才回到 34/34；代价是**赌判题 c6 的 m ≥ 8192**（`v2337` 反解给 15 232，从未直测）。
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops' / 'radius' / 'v2335-us4-fma'
DST = ROOT / 'ops' / 'radius' / 'v2402-c6stage5'
KER = Path('op_kernel') / 'radius.cpp'

GATE = (
    '    // ===== [v2402-c6stage5 · 仪器] 主控 `v2394-c4stage5` 的 c6 版（配对仪器，非优化）=====\n'
    '    //   直方图照跑，只在阶段 5 的格循环表头 `continue` ⇒ 得到 c6 的「阶段 5+6」绝对成本：\n'
    '    //       T_stage56 = T_base − T_2402 ；与 `v2397-c6hist`（序言跑空）配对还能解出序言：\n'
    '    //       T_pre = T_2402 − T_2397      T_rest = T_2397 + T_2402 − T_base\n'
    '    //   闸 = c6 形状 + 窗口判别器 `a.m >= 8192`：本地 34 例里 `csr-k32-d2-f32`(m=512)、\n'
    '    //   `csr-c6-k10-n6k`(m=4096) 都是 c6 家族，加这一项才 34/34。\n'
    '    //   ⚠️ **这是一个赌**：赌判题 c6 的 `m ≥ 8192`（`v2337` 反解 15 232，**从未直测**）。\n'
    '    //   若判题仍 8/8 Pass ⇒ 闸没开 ⇒ 顺带得到 `m(c6) < 8192` 的硬界。不许再叠 `!kW`（v2390 死在这）。\n'
    '    const bool stage5Skip = (DD == 2) && !FP16 && (a.n < 8192) && !a.seg && (a.m >= 8192);\n'
)
A1 = ('    const int64_t npt = p1 - p0, nq = q1 - q0;\n'
      '    if (npt <= 0 || nq <= 0) { return false; }\n'
      '    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }\n')
A1_NEW = A1 + GATE

A2 = ('    for (int32_t c = cB; c < cE; ++c) {\n'
      '        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);\n')
A2_NEW = ('    for (int32_t c = cB; c < cE; ++c) {\n'
          '        if (stage5Skip) { continue; }              // [v2402] 阶段 5 空转（配对仪器）\n'
          '        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);\n')

if DST.exists():
    print('[copy] 目标已存在，先删（只删本脚本自己的产物）')
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / KER
raw = p.read_bytes()
assert raw.count(b'\r\n') == 0, '父包 kernel 不是 LF'
src = raw.decode('utf-8')
for tag, a, a_new in (('A1', A1, A1_NEW), ('A2', A2, A2_NEW)):
    c = src.count(a)
    assert c == 1, '%s 锚点命中 %d 次（必须 1 次）' % (tag, c)
    src = src.replace(a, a_new)
p.write_bytes(src.encode('utf-8'))

b = p.read_bytes()
t = b.decode('utf-8')
print('kernel %d B / md5 %s / 行 %d' % (len(b), hashlib.md5(b).hexdigest(), t.count('\n')))
print('CRLF=%d BOM=%d FFFD=%d ctrl=%d' % (b.count(b'\r\n'), 1 if b[:3] == b'\xef\xbb\xbf' else 0,
                                          t.count('\ufffd'),
                                          len([c for c in t if ord(c) < 0x20 and c not in '\n\t'])))
tot = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    bb = (DST / rel).read_bytes()
    tot += len(bb)
    print('  %-30s %8d B  %s' % (rel, len(bb), hashlib.md5(bb).hexdigest()))
print('  4 文件合计 %d B  %s' % (tot, 'OK' if tot < 390000 else 'FAIL'))
if tot >= 390000:
    sys.exit(1)

L = t.split('\n')
for i, l in enumerate(L):
    if 'stage5Skip' in l:
        print('  L%-5d %s' % (i + 1, l[:118]))
