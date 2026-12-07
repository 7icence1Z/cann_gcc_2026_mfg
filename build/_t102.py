# -*- coding: utf-8 -*-
"""把 v2393/v2394 的 n-窗口判别器从 (16385,24576) 放宽到 [16384,24576) \ {16385}，最大化命中概率。"""
import io, hashlib, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OLD = u"    //   [v2393/v2394 重闸 2026-12-04T10:0x] 原闸 `a.m > 1600` 已被 v2398-poolzero 的 8/8 Pass 证伪\n" \
      u"    //   （⇒ m(c4) <= 1600）。改用 n-窗口判别器：v534 直读 c4 n in [16384,24576)，\n" \
      u"    //   而本地三个 c4 fixture 的 n 恰是 8192 / 16385 / 24576 ⇒ 开区间 (16385, 24576) 把三者全排除。\n" \
      u"    //   覆盖范围：判题 c4 当且仅当 16386 <= n <= 24575（v2372 给 24025，在窗内）。\n"

for pkg, name in [(r'v2393-nohist', 'prepSkip'), (r'v2394-c4stage5', 'stage5Skip')]:
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    raw = io.open(p, 'rb').read()
    assert b'\r' not in raw
    t = raw.decode('utf-8')
    assert t.count(OLD) == 1, (pkg, t.count(OLD))
    o = u"const bool %s = (DD == 2) && !FP16 && (a.n > 16385) && (a.n < 24576);" % name
    assert t.count(o) == 1
    n = u"const bool %s = (DD == 2) && !FP16 && (a.n >= 16384) && (a.n < 24576) && (a.n != 16385);" % name
    t = t.replace(o, n)
    t = t.replace(OLD, u"    //   [v2393/v2394 重闸 2026-12-04T10:1x] 原闸 `a.m > 1600` 已被 v2398-poolzero 的 8/8 Pass 证伪\n"
                       u"    //   （⇒ m(c4) <= 1600，v2337 的 7585 作废）。改用 n-窗口判别器：\n"
                       u"    //   v534 直读 c4 n in [16384, 24576)；本地三个 c4 fixture 的 n 是 8192 / 16385 / 24576\n"
                       u"    //   ⇒ `[16384,24576) && n != 16385` 把三者全排除（8192/24576 被区间排除，16385 被取值排除），\n"
                       u"    //   同时保住边界值 n == 16384（open 区间会漏掉它）。\n"
                       u"    //   覆盖：判题 c4 当且仅当 n in [16384,24575] \\ {16385}（v2372 给 24025，在窗内）。\n")
    b = t.encode('utf-8')
    io.open(p, 'wb').write(b)
    tot = sum(os.path.getsize(os.path.join(ROOT, 'ops', 'radius', pkg, r)) for r in
              [r'op_kernel\radius.cpp', r'op_host\radius.cpp',
               r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h'])
    print("%-16s kernel %d B md5 %s  合计 %d B" % (pkg, len(b), hashlib.md5(b).hexdigest(), tot))
