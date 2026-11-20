# -*- coding: utf-8 -*-
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

p = r'build\_v379_gen.py'
t = io.open(p, encoding='utf-8', newline='').read()
old = """// ⚠️ 目的落点必须是**编译期常量偏移**：运行时 `for (s...)` 的 `s*512` 正是"真机从未跑过"的
//    运行时目的偏移 ⇒ 必须展开成 16 个 case（写成宏则源码只占一份）。`sel` 是字节偏移 4j。"""
new = """// ⚠️ 目的落点必须是**编译期常量偏移**（运行时 `for` 的 `s*512` 就是"真机从未跑过"的运行时
//    目的偏移）⇒ 必须展开 16 个 case；写成宏则源码只占一份。`sel` = 字节偏移 4j。"""
assert t.count(old) == 1
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
