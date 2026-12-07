# -*- coding: utf-8 -*-
"""把 `build/v1981_us4/_newsmall.cpp` 拼接进 v1981 包（唯一改动点 = `RadiusSmallDirect`）。

血统：`ops/radius/v1978-all8-clean/op_kernel/radius.cpp`（**只读**，不写回父包）。
替换区间：`// ===== [v1791` 起，到函数后的 `#endif  // RADIUS_HAVE_VEC` 之前。
其余三个上传文件与父包逐字节相同（脚本只写 op_kernel/radius.cpp）。

用法: python -B build/v1981_us4/splice.py
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v1978-all8-clean')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1981-us4-pipesplit')

START = '// ===== [v1791'
END = '\n#endif  // RADIUS_HAVE_VEC'

with io.open(os.path.join(PARENT, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='') as f:
    src = f.read()
with io.open(os.path.join(HERE, '_newsmall.cpp'), encoding='utf-8', newline='') as f:
    new = f.read()

assert '\r' not in src and '\r' not in new, 'CORE 源里出现 CR'
assert new.endswith('\n')

i = src.index(START)
j = src.index(END, i)
old = src[i:j]
print('替换区间: offset %d..%d  (%d B -> %d B)' % (i, j, len(old), len(new)))
assert 'RadiusSmallDirect' in old and old.count('__aicore__ inline bool RadiusSmallDirect') == 1
assert 'RadiusCellExactFast' not in old

out = src[:i] + new + src[j:]
dst = os.path.join(PKG, 'op_kernel', 'radius.cpp')
with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)

b = out.encode('utf-8')
print('写出: %s  %d B  md5 %s' % (dst, len(b), hashlib.md5(b).hexdigest().upper()))
print('父包: %d B  md5 %s' % (len(src.encode('utf-8')),
                             hashlib.md5(src.encode('utf-8')).hexdigest().upper()))

# 卫生体检（AGENTS §4 第 7 条 / §7 第 1b 条）
assert out.count('\r') == 0, '出现 CR'
assert '(float)' not in new, '新块里出现 float 强转（AICore 禁 unsigned↔float，§4 第 7 条）'
assert '(unsigned)' not in new, '新块里出现 unsigned 强转'
for bad in ('PRINTF', 'getenv'):
    assert bad not in out, bad
for name in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    a = io.open(os.path.join(PARENT, name), encoding='utf-8', newline='').read()
    c = io.open(os.path.join(PKG, name), encoding='utf-8', newline='').read()
    assert a == c, '非唯一变量：%s 与父包不同' % name
print('卫生: CR=0 / 无 PRINTF|getenv / 其余三个上传文件与父包逐字节相同  OK')
