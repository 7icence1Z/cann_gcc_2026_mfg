# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

old = """w('  OK   [S3] 相对 v328-vecgate-fp16 变化 1 个文件: op_kernel/radius.cpp')
w('  OK   [S6] 实现语义 = wrap-attr-global-scan-beyondclamp')
w('  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attr-global-scan-beyondclamp')
w('            ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准')"""

new = """w('  OK   [S3] 相对 v328-vecgate-fp16 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"')
w('  OK   [S6] 实现语义 = wrap-attr-global-scan-beyondclamp')
w('  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attr-global-scan-beyondclamp ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准')"""

print('old', s.count(old))
if s.count(old) != 1:
    raise SystemExit('MISS old')
s = s.replace(old, new)

old2 = "w('> S4 的 64/519 是**基线就有**的字面参考分歧（v328 同值），不是本发引入的。')"
new2 = ("w('> S3 列出的第 2 个文件是 `NOTES.md`（说明文档，不参与上传；上传面仍是 4 个源文件），')\n"
        "w('> `op_kernel/radius.cpp` 是唯一被改的源文件，其余 7 个逐字节相同（md5 见 §2.0）。')\n"
        "w('> S2 的 104071 B 是那 8 个文件的合计（不含 `NOTES.md`）；4 文件编译面 102398 B = 100.0 KB。')\n"
        "w('> S4 的 64/519 是**基线就有**的字面参考分歧（v328 同值），不是本发引入的。')")
print('old2', s.count(old2))
if s.count(old2) != 1:
    raise SystemExit('MISS old2')
s = s.replace(old2, new2)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
