# -*- coding: utf-8 -*-
# v1830-c6bin2 真 bug 修复：`idc` 必须是**字节偏移 4·(st+i)**，原来 `id1` 装的是元素号 i、
#   标量只加了 4·st ⇒ `idc[i] = 4·st + i`（单 chunk 时就是 0,1,2,…）。
#   ⇒ 物化 `Gather` 拿它当字节偏移，落到 Ax[i/4]；查询 `vo>>2` 又把它当点号 ⇒ 全错。
#   修法：把 id1 换成 id4 = 4i（同一条 `Adds<int32_t>` 倍长，标量 L*4），零额外 UB。
import io
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'
BAK = ROOT + r'\build\_bak_radius.cpp'

s = io.open(BAK, encoding='utf-8', newline='').read()
n0 = len(s)

REPL = [
    ('    const uint32_t oID1 = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));',
     '    const uint32_t oID4 = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));'),
    ('    LocalTensor<int32_t>  id1 (TPosition::VECCALC, oID1, (uint32_t)QCH);',
     '    LocalTensor<int32_t>  id4 (TPosition::VECCALC, oID4, (uint32_t)QCH);'),
    ('    // ---- 恒等表：id1 = 元素号 0,1,2,… / id8 = 字节偏移 0,8,16,…（只用 `Adds<int32_t>` 倍长）----',
     '    // ---- 恒等表：id4 = 点号平面里的**字节偏移 4·i** / id8 = 交错平面里的字节偏移 8·i ----\n'
     '    //   （只用 `Adds<int32_t>` 倍长：int32 `Muls` 在真机是 RE，见 AGENTS §0.5 第 1 条）'),
    ('    id1.SetValue(0u, (int32_t)0);', '    id4.SetValue(0u, (int32_t)0);'),
    ('        Adds(id1[L], id1, (int32_t)L,       (int32_t)L);',
     '        Adds(id4[L], id4, (int32_t)(L * 4), (int32_t)L);'),
    ('            GatherMask(sel, id1, mkq.ReinterpretCast<uint32_t>(), true, (uint32_t)al,',
     '            GatherMask(sel, id4, mkq.ReinterpretCast<uint32_t>(), true, (uint32_t)al,'),
    ('        Adds(idc, id1, (int32_t)(st * 4), (uint32_t)QCH);    // 本 chunk 的绝对字节偏移 4·(st+i)',
     '        Adds(idc, id4, (int32_t)(st * 4), (uint32_t)QCH);    // idc[i] = 4·(st+i)（真·字节偏移）'),
]
for old, new in REPL:
    c = s.count(old)
    assert c == 1, 'anchor*%d: %r' % (c, old[:70])
    s = s.replace(old, new, 1)

assert 'id1' not in s and 'oID1' not in s, 'id1 残留'
io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('fixed: id4 = 4i  (%d -> %d B)' % (n0, len(s)))
