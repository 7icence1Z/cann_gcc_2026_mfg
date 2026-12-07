import io

p = 'ops/radius/v2145-c5-break/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
old = '| 变了的文件 | **仅** `op_kernel/radius.cpp`（314 012 → 315 307 B，md5 `f1c4236d…` → 见下） |'
new = ('| 变了的文件 | **仅** `op_kernel/radius.cpp`：314 012 → **315 307** B，'
       'md5 `f1c4236dce5f6642…` → **`4842e4926845ac6c2c2f68b46aa63c4a`** |')
assert old in t
t = t.replace(old, new, 1)
old2 = '| CRLF | 四文件全部 **0**；无 BOM；无控制字符 |'
new2 = ('| CRLF | 四文件全部 **0**；无 BOM；无控制字符 |\n'
        '| 本包新增 | `NOTES.md`（本文件，17 008 B）；工具 `build/v2145_lane.py`（逐 region×op lane 账本）、'
        '`build/v2145_verify.py`（本包门禁，含 `bn=40` 判题拓扑矩阵与变异体见火） |')
assert old2 in t
t = t.replace(old2, new2, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok bytes', len(t.encode('utf-8')))
