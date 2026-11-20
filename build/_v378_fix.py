# -*- coding: utf-8 -*-
"""修 v378：插入 DD==2 臂时锚点把 DD==3 臂的收尾 `continue;` 一起吃掉了，补回去。

修复前（错）：
                if (cw > 0u) {
                    ...
                }          <- 直接关掉 if (DD == 3)，缺 continue;
修复后（对）：
                if (cw > 0u) {
                    ...
                }
                continue;  // 本查询在本块内的活干完了（cw == 0 时本来就零命中）
                }

用法： python -B build\_v378_fix.py
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\ops\radius\v378-x0cut2\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()

# DD==3 臂的尾部（无 continue;）必须是唯一的；DD==2 臂的同形尾部带 continue;
old = (
    '                        qct.SetValue((uint32_t)q, (uint32_t)cntq);\n'
    '                        if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }\n'
    '                    }\n'
    '                }\n'
)
new = (
    '                        qct.SetValue((uint32_t)q, (uint32_t)cntq);\n'
    '                        if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }\n'
    '                    }\n'
    '                    continue;   // \u672c\u67e5\u8be2\u5728\u672c\u5757\u5185\u7684\u6d3b\u5e72\u5b8c\u4e86'
    '\uff08cw == 0 \u65f6\u672c\u6765\u5c31\u96f6\u547d\u4e2d\uff09\n'
    '                }\n'
)
assert t.count(old) == 1, '\u951a\u70b9\u5339\u914d %d \u6b21\uff08\u5e94\u4e3a 1\uff09' % t.count(old)
t = t.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('\u5df2\u8865\u56de DD==3 \u81c2\u7684 continue;\uff1b\u6587\u4ef6 %d \u5b57\u7b26' % len(t))
