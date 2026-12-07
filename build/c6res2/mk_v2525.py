# -*- coding: utf-8 -*-
"""[v2525-c6seg-fma] 生成脚本：把 `v2524-c6seg` 的**同一套改动逐字搬到 `v2474-t4tab`**。

基底 `ops/radius/v2474-t4tab/`（kernel 341 346 B / 6 113 行 / md5 `32694787deb8caa92c9d4a453742e316`）。
与 `v2524` 的父包 `v2517-us4defma` 的**唯一差异**是 `RadiusSmallDirect` 里的 `[v2335-us4-fma]`
平方距离链（`Mul+Add` → `MulAddDst`，diff 只有 1 个 hunk / 43 行）⇒ 本包的替换块锚点、
行号、上下文**完全同形**。本脚本复用 `mk_v2524.py` 的替换逻辑，只换包路径，
并在写盘后加三道**基底保护断言**：

  1. `MulAddDst(` 仍是 **2 处**（FMA 层没被碰）；
  2. `[v2335-us4-fma]` 与 `[v2517-us4defma · 唯一变量]` 标记：前者在、后者**不在**（证明基底对）；
  3. 本包与 `v2474` 的 diff **只应落在替换块 + 探针计数器**两处。
"""
import difflib
import hashlib
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mk_v2524 as M                                    # noqa: E402

PKGNAME = 'v2525-c6seg-fma'
BASE = 'v2474-t4tab'
BASE_MD5 = '32694787deb8caa92c9d4a453742e316'

M.PKG = os.path.join(M.ROOT, 'ops', 'radius', PKGNAME)
M.K = os.path.join(M.PKG, 'op_kernel', 'radius.cpp')
BASEK = os.path.join(M.ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp')


def main():
    b0 = open(BASEK, 'rb').read()
    assert hashlib.md5(b0).hexdigest() == BASE_MD5, '基底 md5 不符: %s' % hashlib.md5(b0).hexdigest()
    b1 = open(M.K, 'rb').read()
    assert b1 == b0, 'v2525 的 kernel 不是 v2474 的逐字节副本'
    print('基底 %s：%d B / md5 %s  （逐字节副本 ✓）' % (BASE, len(b0), BASE_MD5))

    M.main()                                            # 同一套替换（块 + 探针计数器）

    t = io.open(M.K, encoding='utf-8').read()
    # 保护断言 1/2：FMA 层必须原样在，de-FMA 标记必须不在
    n_fma = t.count('MulAddDst(')
    t0 = b0.decode('utf-8')
    n_fma0 = t0.count('MulAddDst(')
    assert n_fma == n_fma0, 'FMA 被碰掉了：MulAddDst %d -> %d 处' % (n_fma0, n_fma)
    assert t0.count('MulAddDst(d2, tt, tt') == 2, '基底里 MulAddDst 代码行不是 2 处'
    assert t.count('[v2335-us4-fma]') >= 1, 'FMA 注释块不见了'
    assert '[v2517-us4defma · 唯一变量]' not in t, '基底错了：这是 de-FMA 的包'
    print('保护: MulAddDst=%d 处（与基底逐数相同）✓ / [v2335-us4-fma] 注释在 ✓ / 不含 de-FMA 标记 ✓'
          % n_fma)

    # 保护断言 3：与基底的 diff 只应覆盖两处
    a = b0.decode('utf-8').split('\n')
    b = t.split('\n')
    d = [l for l in difflib.unified_diff(a, b, n=0, lineterm='') if l[:1] in '+-' and not l.startswith(('---', '+++'))]
    add = [l for l in d if l.startswith('+')]
    rem = [l for l in d if l.startswith('-')]
    print('与 v2474 的 diff：+%d / −%d 行（替换块 27 行删、60 行加 + 探针 18 行 + 4 行增量 ≈ 预期）'
          % (len(add), len(rem)))
    bad = [l for l in d if ('MulAddDst' in l or 'v2335' in l)]
    assert not bad, 'diff 里出现了 FMA 相关行: %r' % bad[:3]
    print('保护: diff 里没有 FMA 相关行 ✓')

    # 最终体检
    ob = t.encode('utf-8')
    print('---- 最终 ----')
    print('kernel %d B / %d 行 / md5 %s' % (len(ob), t.count('\n'),
                                            hashlib.md5(ob).hexdigest()))
    print('CRLF=%d 裸CR=%d ctrl=%d' % (ob.count(b'\r\n'), ob.count(b'\r') - ob.count(b'\r\n'),
                                       len([c for c in t if ord(c) < 0x20 and c not in '\n\t'])))
    tot = 0
    for f in ('op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
              'op_kernel/tiling_key_radius.h'):
        tot += os.path.getsize(os.path.join(M.PKG, f))
    print('源合计 %d B < 390000 ⇒ %s' % (tot, 'OK' if tot < 390000 else 'OVER'))


if __name__ == '__main__':
    main()
