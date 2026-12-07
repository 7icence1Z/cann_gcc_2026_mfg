# -*- coding: utf-8 -*-
"""v2322-c4-nosp：v2320-c3stream-sega 整目录复制 + **一行** spOK 强制关闭（1-bit 诊断炮）。

唯一变量：`RadiusGlobalCSR` 里 `spOK = spCal && (al64 <= spNmax);` 之后插
    if (DD == 2 && !FP16 && !kW && !haloG) { spOK = false; }
= 只对 c4 这一档（D=2 / fp32 / k%8==0 / 无 halo）关掉整池排序快路，走包里**现成的** !spOK 兜底；
c3/c5/c6 与其它格一字不动（它们的 `DD/FP16/kW/haloG` 组合进不了这个门）。
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2320-c3stream-sega')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2322-c4-nosp')
NT = os.path.join(ROOT, 'build', 'v2322_NOTES.md')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(K, encoding='utf-8', newline='').read()

anchor = '                spOK = spCal && (al64 <= spNmax);\n'
assert s.count(anchor) == 1, 'anchor %d' % s.count(anchor)

ins = (
    '                // ===== [v2322] 1-bit 诊断（唯一变量）：把 c4 档的**整池排序快路**强制关掉 =====\n'
    '                //   门 = `(DD==2) && !FP16 && !kW && !haloG`（用户指定原文；与本包 L4330 的 `c4f` 同式）。\n'
    '                //   `kW = ((a.k & 7) != 0)`（k 不是 8 的倍数）⇒ 本门命中的是"DD=2 / fp32 / k%8==0 / 非 halo"。\n'
    '                //   ⚠️ 因此本门**不止 c4**：c3 被 `!FP16` 挡住、c5 被 `DD==2` 挡住，但 **c6（D=2/fp32/k%8==0）\n'
    '                //   若也进 `RadiusGlobalCSR<2,false>` 就会一起关**。要严格只打 c4，把门尾加 `&& a.k >= 64` 即可\n'
    '                //   （c4 的 K>=64、c6 的 K<64，见 AGENTS.md §0.3 形状普查）——本包**没有**加，按用户原文发。\n'
    '                //   关掉后走包里**现成**的 !spOK 兜底（qsArm / 逐查询标量路），语义不变 ⇒ 34/34 PASS 是硬门。\n'
    '                //   判据（预登记）：c4 变慢 >= 5% ⇒ 真机 spOK 在跑且赚钱；持平/变快 ⇒ 排序快路对 c4 是负担。\n'
    '                if (DD == 2 && !FP16 && !kW && !haloG) { spOK = false; }\n'
)
s = s.replace(anchor, anchor + ins)

with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)

if os.path.exists(NT):
    shutil.copyfile(NT, os.path.join(DST, 'NOTES.md'))

print('pkg   :', DST)
print('kernel: %d B  crlf=%d  bom=%s' % (len(s.encode('utf-8')), s.count('\r\n'),
                                          s.startswith('\ufeff')))
print('gate  :', s.count('if (DD == 2 && !FP16 && !kW && !haloG) { spOK = false; }'),
      ' 段数 :', s.count('spOK = false;'))
tot = 0
for fn in ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
           'op_kernel/tiling_key_radius.h']:
    b = io.open(os.path.join(DST, fn), encoding='utf-8', newline='').read()
    n = len(b.encode('utf-8'))
    tot += n
    print('%-32s %7d B crlf=%d bom=%s' % (fn, n, b.count('\r\n'), b.startswith('\ufeff')))
wt = io.open(os.path.join(DST, 'op_host', 'radius.cpp'), encoding='utf-8', newline='').read()
print('workspace=0 :', 'currentWorkspace[0] = 0;' in wt)
print('4 上传文件 = %d   cap 386000 -> headroom %d' % (tot, 386000 - tot))
