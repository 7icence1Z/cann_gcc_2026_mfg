# -*- coding: utf-8 -*-
"""一次性补丁（v1972 建包脚本）：
 ① `RadiusSmallDirectSeg` 里 px/py 改成 GM 寄存器缓存后，**仍**需要 MTE2→S（y 行的 `GetValue`）
    ⇒ 保留一道，但把注释改准（原文写"y/px/py"已过时）。
 ② `RadiusSmallDirect` 的 y 预取同样引入"标量读 MTE2 产物"，原来只有 MTE2_V ⇒ 补一道 MTE2_S。
 ③ 本地桩的 `HardEvent` 枚举缺 `MTE2_S` ⇒ test_v1972.py 用 `-DMTE2_S=MTE2_V` 过 token（见该脚本头注释）。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
P = r'build/v1972_us4/build_pkg.py'
t = io.open(P, encoding='utf-8', newline='').read()

OLD_SEG = (
    '    // 3. 等 MTE2（x / y / px / py 一起）→ fp16 解码 → 尾部投毒 → 首次 Gather\n'
    '    SetFlag<HardEvent::MTE2_V>(0);\n'
    '    WaitFlag<HardEvent::MTE2_V>(0);\n'
    '    //   [v1972] 上面那次 `MTE2_V` 只保证"V 能读"，**不覆盖标量读** ⇒ y/px/py 的 `GetValue`\n'
    '    //   需要自己的 `MTE2_S`（同平台真机先例：refs/others/code/op_kernel/pinv_compact.h:24）。\n'
    '    SetFlag<HardEvent::MTE2_S>(0);\n'
    '    WaitFlag<HardEvent::MTE2_S>(0);\n')
NEW_SEG = (
    '    // 3. 等 MTE2（x 点 / y 行两笔）→ fp16 解码 → 尾部投毒 → 首次 Gather\n'
    '    SetFlag<HardEvent::MTE2_V>(0);\n'
    '    WaitFlag<HardEvent::MTE2_V>(0);\n'
    '    //   [v1972] `MTE2_V` 只保证"V 能读"；下面的 `ybU16/ybF.GetValue` 是**标量读** MTE2 产物\n'
    '    //   ⇒ 必须另有一道 `MTE2_S`（同文件真机先用例：v1942 入口 L2674-2675 的 tiling 读；\n'
    '    //   跨包先例 refs/others/code/op_kernel/pinv_compact.h:24）。本地桩 `HardEvent` 枚举缺\n'
    '    //   这个名字 ⇒ test_v1972.py 用 `-DMTE2_S=MTE2_V` 让 token 通过（桩里两者都只是计数器）。\n'
    '    SetFlag<HardEvent::MTE2_S>(0);\n'
    '    WaitFlag<HardEvent::MTE2_S>(0);\n')
assert t.count(OLD_SEG) == 1, ('seg block', t.count(OLD_SEG))
t = t.replace(OLD_SEG, NEW_SEG)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('OK seg comment refreshed;  now find Direct MTE2_V pair to add MTE2_S')

# 把 Direct 的那一处列出来，交由下一步 rep1 处理（这里是预览，不改）
for i, ln in enumerate(t.split('\n')):
    if 'MTE2_V' in ln or 'MTE2_S' in ln:
        print('  L%d: %s' % (i + 1, ln.strip()[:110]))
