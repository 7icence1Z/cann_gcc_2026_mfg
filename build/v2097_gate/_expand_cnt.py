# -*- coding: utf-8 -*-
"""把 v2097 的 5 个 `RadiusCsrCntWrite` 调用点展开成 `if (cCntUB) ... else pCN[...]`。

  必须展开而不是抽成函数：前缀单元测试 TU（`build/v2071_gate/step_unit`）把
  `RadiusGlobalCSR` 之前的全部源码原样编译，而那个 TU **没有 `__gm__` 定义** ⇒
  任何在 `__gm__ float*` 形参里出现的自由函数都会在门禁 [0/3] 编译失败（v2097 首跑实况）。
"""
import io
import re
import sys

P = 'ops/radius/v2097-csr-batch-s5-fuse-o0/op_kernel/radius.cpp'

with io.open(P, encoding='utf-8', newline='') as f:
    t = f.read()

pat = re.compile(r'( *)RadiusCsrCntWrite<DD>\(u, cCntUB, pCN, qi, q0, (\w+)\);\n')
hits = pat.findall(t)
assert len(hits) == 5, len(hits)


def sub(m):
    ind, val = m.group(1), m.group(2)
    return ('%sif (cCntUB) { RadiusCsrCntPut<DD>(u, (int32_t)(qi - q0), %s); }\n'
            '%selse { pCN[(uint32_t)qi] = (float)(int32_t)%s; }\n' % (ind, val, ind, val))


t2 = pat.sub(sub, t)
assert 'RadiusCsrCntWrite' not in t2
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2)
print('expanded %d call sites' % len(hits))
