# -*- coding: utf-8 -*-
"""给 build_pkg.py 追加 (P-10)：`RadiusSmallDirect` 里 y 行也是 MTE2 产物且由**标量**读
（`ybF/ybU16.GetValue`）⇒ 光有 `MTE2_V` 不够，必须补一道 `MTE2_S`。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
P = r'build/v1972_us4/build_pkg.py'
t = io.open(P, encoding='utf-8', newline='').read()

ANCHOR = '''# ----------------------------------------------------------------------------- 3. 新的多批直接臂'''
assert t.count(ANCHOR) == 1, t.count(ANCHOR)

P10 = '''# (P-10) y 预取由**标量**读 ⇒ 补一道 MTE2_S（`MTE2_V` 只覆盖向量读）
i_mv = find(dir_blk, lambda s: s.strip() == 'WaitFlag<HardEvent::MTE2_V>(0);', what='P10 MTE2_V wait')
assert dir_blk[i_mv - 1].strip() == 'SetFlag<HardEvent::MTE2_V>(0);', dir_blk[i_mv - 1]
assert dir_blk[i_mv - 2].strip().startswith('// 3. '), dir_blk[i_mv - 2]
dir_blk[i_mv - 2] = ('    // 3. 等待点数据 DMA（x 点 / y 行两笔）→ fp16 解码 → 尾部投毒 → Gather 解交错')
dir_blk[i_mv + 1:i_mv + 1] = [
    '    //   [v1972 · gap-1a] `MTE2_V` 只保证"向量能读"；y 行的取值走的是 `ybF/ybU16.GetValue`',
    '    //   = **标量读** MTE2 产物 ⇒ 必须另有一道 `MTE2_S`（同文件真机先用例：v1942 入口',
    '    //   L2674-2675 的 tiling 标量读；跨包 refs/others/code/op_kernel/pinv_compact.h:24）。',
    '    SetFlag<HardEvent::MTE2_S>(0);',
    '    WaitFlag<HardEvent::MTE2_S>(0);',
]

'''
t = t.replace(ANCHOR, P10 + ANCHOR, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('P-10 inserted before section 3')
