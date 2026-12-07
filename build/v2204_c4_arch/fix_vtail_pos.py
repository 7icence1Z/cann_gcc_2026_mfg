# -*- coding: utf-8 -*-
"""把 KWIN「第二遍向量补尾」块从 GatherMask 循环之后移动到 Cast 循环之后。

原因：`pass2` 的定位锚（`if (tq + 1 < nb) ...\n }`）在文件里出现两次（GatherMask 循环尾 与 Cast 循环尾），
第一处被匹配到 ⇒ 补尾块落在了 `PipeBarrier<PIPE_ALL>()` **之前**：
  (a) `nhv[]` 还没 V→S 可见；(b) 紧接着的 Cast 循环会把补尾结果覆盖掉。两个都是硬的语义错。
本脚本只搬位置，内容一字不改。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
K = os.path.join(ROOT, 'ops', 'radius', 'v2204-c4-kwin', 'op_kernel', 'radius.cpp')
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

t = io.open(K, encoding='utf-8', newline='').read()

M0 = '                        // ===== [v2204 · KWIN] 第二遍'
m0 = t.index(M0)
E0 = '                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S'
e0 = t.index(E0, m0)
blk = t[m0:e0]
assert blk.count('GatherMask(d5') == 1 and blk.rstrip().endswith('}'), blk[-80:]
t = t[:m0] + t[e0:]

DEST = ('                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
        '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
        '                        }\n'
        '                    } else {\n')
assert t.count(DEST) == 1, t.count(DEST)
t = t.replace(DEST, DEST[:-len('                    } else {\n')] + blk + '                    } else {\n')
print('搬移 %d B' % len(blk.encode('utf-8')))

b = t.encode('utf-8')
assert b.count(b'\r') == 0
with io.open(K, 'wb') as f:
    f.write(b)
print('写出 %d B  CRLF=0  md5=%s' % (len(b), hashlib.md5(b).hexdigest()))
tot = sum(os.path.getsize(os.path.join(ROOT, 'ops', 'radius', 'v2204-c4-kwin', r)) for r in FILES4)
print('4 文件合计 %d B / 390000 ⇒ 余 %d' % (tot, 390000 - tot))
