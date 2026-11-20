# -*- coding: utf-8 -*-
"""备选（**只在第 147 炮又炸时才跑**）：把 `CMPMODE::GT` 四处换成零先例风险的等价形态。

`CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u)`   ← 语义：选出 `d2 > 0.5` 的位置
  ⇒  `Muls(d2, d2, -1.0f, 64u); PipeBarrier<PIPE_V>(); CompareScalar(mk8, d2, -0.5f, CMPMODE::LE, 64u);`
等价性：探针里 `d2 ∈ {0.0, 1.0}` ⇒ 1.0→-1.0 满足 `-1.0 ≤ -0.5`（选中）；0.0→-0.0 不满足（不选）⇒ 掩码逐位相同。
背书：`Muls(float,float标量)` 与 `CMPMODE::LE` 都有真机先例（v344 L1360 / 全仓多处）。
注意：`Muls` 之后必须 `PipeBarrier<PIPE_V>()` 再 `CompareScalar`（相邻 UB 读写纪律）。
"""
import hashlib
import io
import sys

P = 'ops/radius/v347-densefp16/op_kernel/radius.cpp'
OLD = ('    CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);\n')
NEW = ('    // [146-备选] GT 零先例 ⇒ 换成 Muls + LE（两者都有真机背书）；d2 ∈ {0,1} ⇒ 掩码逐位相同\n'
       '    Muls(d2, d2, -1.0f, 64u);\n'
       '    PipeBarrier<PIPE_V>();\n'
       '    CompareScalar(mk8, d2, -0.5f, CMPMODE::LE, 64u);\n')


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    n = s.count(OLD)
    print('GT 锚点 %d 处（期望 4）' % n)
    if n != 4:
        return 1
    s = s.replace(OLD, NEW).replace('\r\n', '\n')
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = s.encode('utf-8')
    print('after md5 %s  %d B  crlf %d  GT 残留 %d  Muls(-1) %d'
          % (hashlib.md5(b).hexdigest().upper(), len(b), s.count('\r\n'),
             s.count('CMPMODE::GT'), s.count('Muls(d2, d2, -1.0f')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
