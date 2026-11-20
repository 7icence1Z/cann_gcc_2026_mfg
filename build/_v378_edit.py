# -*- coding: utf-8 -*-
"""v378-x0cut2 的源码改法：① UB 四段改成两种 DD 都占 ② 张量长度改 NB ③ 插 DD==2 快路。

用法： python -B build\_v378_edit.py
幂等：重复执行会因 assert 计数不符而失败（不会写坏文件）。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\ops\radius\v378-x0cut2\op_kernel\radius.cpp'

t = io.open(P, encoding='utf-8', newline='').read()

# ---------- ① UB 布局：四段从「只 DD==3 占」改成「两种 DD 都占」 ----------
old_c = """    //   DD == 2 时四段长度都是 0 \u21d2 ubEnd 与 v373 逐字节相同（c3/c4/c6 的 UB 布局一寸不动）。
    //   算账（DD == 3）：四个 NB*4 = 32768 B \u21d2 ubEnd 104768+32768 = 137536 B = 70.0% of 196608。
    const uint32_t oPC0 = cur; cur = ((cur + (uint32_t)(DD == 3 ? (NB * 4) : 0) + 63u) & ~63u);
    const uint32_t oPC1 = cur; cur = ((cur + (uint32_t)(DD == 3 ? (NB * 4) : 0) + 63u) & ~63u);
    const uint32_t oPC2 = cur; cur = ((cur + (uint32_t)(DD == 3 ? (NB * 4) : 0) + 63u) & ~63u);
    const uint32_t oPOF = cur; cur = ((cur + (uint32_t)(DD == 3 ? (NB * 4) : 0) + 63u) & ~63u);"""

new_c = """    //   [v378 \u00b7 本炮改动其一] DD == 2 也走同一条快路 \u21d2 四段改成**两种 DD 都占**
    //   （DD == 2 时 pc2 空占 8 KB，仅为两种实例化共用同一组偏移、少一处出错面）。
    //   算账（与 \u00a73 的复算逐字对得上）：
    //     DD == 3：与 v377 逐字节相同（四个 NB*4 = 32768）\u21d2 ubEnd 137536 B = 70.0% of 196608；
    //     DD == 2：由 0 变 NB*4 \u21d2 fp16 82368+32768 = 115136 B = 58.6%，
    //              fp32 74176+32768 = 106944 B = 54.4%。
    const uint32_t oPC0 = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oPC1 = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oPC2 = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oPOF = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);"""

assert t.count(old_c) == 1, ('UB 布局块匹配 %d 次' % t.count(old_c))
t = t.replace(old_c, new_c)

# ---------- ② 四个张量的声明长度 ----------
old_d = """    LocalTensor<float>    pc0 (TPosition::VECCALC, oPC0, (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<float>    pc1 (TPosition::VECCALC, oPC1, (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<float>    pc2 (TPosition::VECCALC, oPC2, (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<uint32_t> pof (TPosition::VECCALC, oPOF, (uint32_t)(DD == 3 ? NB : 1));"""

new_d = """    LocalTensor<float>    pc0 (TPosition::VECCALC, oPC0, (uint32_t)(NB));
    LocalTensor<float>    pc1 (TPosition::VECCALC, oPC1, (uint32_t)(NB));
    LocalTensor<float>    pc2 (TPosition::VECCALC, oPC2, (uint32_t)(NB));
    LocalTensor<uint32_t> pof (TPosition::VECCALC, oPOF, (uint32_t)(NB));"""

assert t.count(old_d) == 1, ('张量声明块匹配 %d 次' % t.count(old_d))
t = t.replace(old_d, new_d)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('①② 完成；文件 %d 字符' % len(t))
