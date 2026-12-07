# -*- coding: utf-8 -*-
"""把 .gitignore 末尾追加的两条改成 LF，并补一条沙箱运行时产物。"""
p = '.gitignore'
b = open(p, 'rb').read()
# 去掉刚才 Add-Content 引入的 CR
b = b.replace(b'build/research/2dtile/_case*.txt\r\n', b'build/research/2dtile/_case*.txt\n')
extra = b'handoff/ours/04_sandbox/work/_out/\n'
if extra not in b:
    if not b.endswith(b'\n'):
        b += b'\n'
    b += extra
open(p, 'wb').write(b)
print('tail:', open(p, 'rb').read()[-160:])
