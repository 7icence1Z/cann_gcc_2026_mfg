# -*- coding: utf-8 -*-
"""把 v331 的 radius.cpp 复位到"插入 fp16 臂之前"的干净状态（标记法，不靠固定行号）。

当前文件里有两份 fp16 函数（splice 第一版无前导空行 + 第二版带空行）和一份分派段：
  ① 删 [k0, k0+185)        第一版的函数段（头注释 + 4 行 HDR + 180 行函数体）
  ② 删 [k0+185, k0+185+186) 第二版的函数段（前导空行 + 头注释 + 4 行 HDR + 180 行）
  ③ 删 [i_b-9, i_b)         分派段（注释 + if + call + return + }），i_b = 第二个 `#endif  // RADIUS_HAVE_VEC`
再用已知 md5 / 字节 / 行数三条断言核对。
用法：python -B build/research/2dtile/reset331.py [--write]
"""
import hashlib
import io
import sys

DST = 'ops/radius/v331-2dtile-fp32/op_kernel/radius.cpp'
WANT_MD5 = 'C8A0D177D1C9A7B2B9F583639722AF0C'
WANT_B = 62813
WANT_LINES = 1079
HDR_FN = '// ===== [v328] fp16 版向量门控扫描 ====='
ENDIF = '#endif  // RADIUS_HAVE_VEC'

lines = io.open(DST, encoding='utf-8').read().split('\n')
k0s = [i for i, l in enumerate(lines) if l == HDR_FN]
endifs = [i for i, l in enumerate(lines) if l == ENDIF]
print('total lines      = %d' % len(lines))
print('fp16 header idx  = %s' % k0s)
print('endif idx        = %s' % endifs)
assert len(k0s) == 2 and len(endifs) == 2, (k0s, endifs)
k0 = k0s[0]
assert k0s[1] == k0 + 186, (k0s[1], k0)          # 第二段就在第一段之后
assert lines[k0 + 185] == '', repr(lines[k0 + 185])
assert lines[k0 + 184] == '}', repr(lines[k0 + 184])
assert lines[k0 - 1] == '}', repr(lines[k0 - 1])
i_b = endifs[1]
assert lines[i_b - 1] == '    }', repr(lines[i_b - 1])

drop = set(range(k0, k0 + 185 + 186)) | set(range(i_b - 9, i_b))
new = '\n'.join(l for i, l in enumerate(lines) if i not in drop)
b = new.encode('utf-8')
md5 = hashlib.md5(b).hexdigest().upper()
ok = (md5 == WANT_MD5 and len(b) == WANT_B and new.count('\n') + 1 == WANT_LINES)
print('result           = %d lines, %d B, md5=%s' % (new.count('\n') + 1, len(b), md5))
print('want             = %d lines, %d B, md5=%s' % (WANT_LINES, WANT_B, WANT_MD5))
print('VERDICT:', 'PRISTINE' if ok else 'MISMATCH')
if ok and '--write' in sys.argv:
    io.open(DST, 'w', encoding='utf-8', newline='\n').write(new)
    print('written back')
sys.exit(0 if ok else 1)
