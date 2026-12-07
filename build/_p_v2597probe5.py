# -*- coding: utf-8 -*-
# [v2597-c3vec] 探针锚⑤：单落点后 `vecUBw = true;` 少一层缩进（32 -> 28 空格）
import io

p = r'build/v2597_probe.py'
t = io.open(p, encoding='utf-8', newline='').read()
old = "('                                vecUBw = true;',"
assert t.count(old) == 1
t = t.replace(old, "('                            vecUBw = true;',")
old2 = ("     '                                __atomic_fetch_add(&g_v2597_ubrow, 1, __ATOMIC_RELAXED);\\n'\n"
        "     '                                vecUBw = true;'),")
assert t.count(old2) == 1
t = t.replace(old2,
              "     '                            __atomic_fetch_add(&g_v2597_ubrow, 1, __ATOMIC_RELAXED);\\n'\n"
              "     '                            vecUBw = true;'),")
io.open(p, 'w', encoding='utf-8', newline='').write(t)
print('anchor⑤ fixed')
