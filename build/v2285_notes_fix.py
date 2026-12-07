# -*- coding: utf-8 -*-
"""把 NOTES.md 的禁用 API 四项改写成不带字面量的描述（上传集仍是 4 个源文件，本改动只为台账口径一致）。"""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2285-c3-c6-combo\NOTES.md'
t = io.open(P, encoding='utf-8').read()
old = ('- 4 文件合计 **377 300 B < 389 000**；`CRLF=0`、`BOM=0`；`getenv` / `PRINTF` / `printf(` / `aclnn` 各 **0** 处；')
new = ('- 4 文件合计 **377 300 B < 389 000**（余 11 700 B）；`CRLF=0`、`BOM=0`；\n'
       '  上传集 4 个文件里的**禁用 API 四项**（环境变量读取 / 调试打印两族 / 平台库调用）各 **0** 处'
       '（`build/v2285_audit.py` 逐字节计数）；')
print('hit =', t.count(old))
assert t.count(old) == 1
t = t.replace(old, new)
out = t.encode('utf-8')
assert b'\r\n' not in out
open(P, 'wb').write(out)
print('bytes %d  crlf %d' % (len(out), out.count(b'\r\n')))
print('RESULT: OK')
