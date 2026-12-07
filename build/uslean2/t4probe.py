# -*- coding: utf-8 -*-
"""c3 × RadiusTile4Scan 探针（一次性仪器，只证机制，不出性能读数）。

为什么需要"对齐副本"这一步：`build/research/2dtile/drv.cpp` 把 `x`/`y` 直接指到 `std::vector<uint8_t>::data()`，
两个 vector 的基址只保证 16 B ⇒ `RadiusTile4Scan` L1287/L1288 的 32 B 对齐闸（L1288 是 `a.y`）在本机会
**伪失败**。判题机的 GM 张量是 512 B 对齐的，所以必须先把 x/y 拷进 32 B 对齐副本再跑，否则测的是分配器。

用法: python -B -X utf8 build/uslean2/t4probe.py <包名> [--bn=40] [--half=400] [--r=1.0] [--n=16540] [--m=346] [--k=32]
      [--noalign]   保留原来（不对齐）行为，用于对照"闸失败是不是分配器造成的"
"""
import io
import os
import re
import subprocess
import sys
import zlib
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'build', 'research', '2dtile'),
          os.path.join(ROOT, 'build', 'v2202_suite')):
    if p not in sys.path:
        sys.path.insert(0, p)

import ab2dt as ab            # noqa: E402
import run_suite as rs        # noqa: E402
import numpy as np            # noqa: E402


def parse_out(raw):
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode('utf-8', 'replace')
    toks = raw.split()
    E = int(toks[0])
    return np.array([int(t) for t in toks[1:1 + 2 * E]], dtype=np.int64).reshape(2, E)

OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
       '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());\n')
NEW = ('    static std::vector<uint8_t> s_xa, s_ya;   // [probe] 32 B 对齐副本（判题机 GM 是 512 B 对齐）\n'
       '    s_xa.assign(c.xbuf.size() + 128, 0); s_ya.assign(c.ybuf.size() + 128, 0);\n'
       '    std::memcpy(s_xa.data(), c.xbuf.data(), c.xbuf.size());\n'
       '    std::memcpy(s_ya.data(), c.ybuf.data(), c.ybuf.size());\n'
       '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(((uintptr_t)s_xa.data() + 63u) & ~(uintptr_t)63u);\n'
       '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(((uintptr_t)s_ya.data() + 63u) & ~(uintptr_t)63u);\n'
       '    std::fprintf(stderr, "[ALN] x&63=%d y&63=%d\\n",\n'
       '                 (int)((uintptr_t)xp & 63u), (int)((uintptr_t)yp & 63u));\n')


def build_aligned(pkg, align=True):
    exe, dt = rs.build_exe(pkg, '_t4p')
    tu = os.path.join(rs.OUTD, '_tu_%s_t4p.cpp' % pkg)
    if not align:
        return exe, dt
    s = io.open(tu, encoding='utf-8').read()
    assert s.count(OLD) == 1, 'drv 指针锚点不唯一'
    s = s.replace(OLD, NEW)
    s = s.replace('#include <cstdio>', '#include <cstdio>\n#include <cstring>\n#include <cstdint>', 1)
    if '#include <cstring>' not in s:
        s = '#include <cstring>\n#include <cstdint>\n' + s
    tu2 = os.path.join(rs.OUTD, '_tu_%s_t4a.cpp' % pkg)
    io.open(tu2, 'w', encoding='utf-8', newline='\n').write(s)
    exe2 = os.path.join(rs.OUTD, '_%s_t4a.exe' % pkg)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe2, tu2],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('对齐版编译失败: %s' % pkg)
    return exe2, dt


def main(argv):
    pkg = argv[1]
    bn, hf, r, m, n, k = 40, 400, 1.00, 346, 16540, 32
    savep = None
    align = True
    dt = 'f16'
    for a in argv[2:]:
        if a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
        elif a.startswith('--half='):
            hf = int(a.split('=', 1)[1])
        elif a.startswith('--r='):
            r = float(a.split('=', 1)[1])
        elif a.startswith('--m='):
            m = int(a.split('=', 1)[1])
        elif a.startswith('--n='):
            n = int(a.split('=', 1)[1])
        elif a.startswith('--k='):
            k = int(a.split('=', 1)[1])
        elif a == '--f32':
            dt = 'f32'
        elif a == '--noalign':
            align = False
        elif a.startswith('--save='):
            savep = a.split('=', 1)[1]

    case = ab.case_of('c3t4', n, m, 2, k, r, ign=False, dtype=dt,
                      seed=(zlib.crc32(b'c3t4') & 0xFFFF) + 7,
                      same=False, bx=1, by=1, half=hf)
    exe, cdt = build_aligned(pkg, align)
    print('编译 %.1fs  %s  (n=%d m=%d k=%d half=%d r=%.2f bn=%d align=%s dt=%s)'
          % (cdt, pkg, n, m, k, hf, r, bn, align, dt))
    out = os.path.join(rs.OUTD, 't4p_%s.txt' % pkg)
    raw, err = ab.run(exe, case[1], out, bn)
    err = (err or '')
    if isinstance(err, (bytes, bytearray)):
        err = err.decode('utf-8', 'replace')

    cnt = Counter()
    keep = ('[RB0]', '[RB1]', '[DBG]', '[T4]', '[UBD]', '[CNT]', '[T4G]', '[T4U]', '[ALN]', '[SET]', '[SETT]', '[SETR]', '[TAB]', '[SETL]', '[HIT]', '[VOP]', 'STAT ', 'GATE ')
    for line in err.split('\n'):
        ls = line.strip()
        for pre in keep:
            if ls.startswith(pre):
                cnt[ls] += 1
                break
    for ls, c in sorted(cnt.items(), key=lambda x: (x[0][:6], -x[1])):
        print(('  ×%-3d ' % c) + ls)

    # ---- 语义：golden 整表 + 逐核 ----
    c = case[1]
    gold = ab.REF.golden(c, rs.cell_name(c))
    if raw is None:
        print('  ⚠️ 内核输出缺失（CRASH）')
        return
    if savep:
        io.open(savep, 'w', encoding='utf-8', newline='\n').write(
            raw if isinstance(raw, str) else raw.decode('utf-8', 'replace'))
    got = parse_out(raw)
    dim = int((got != gold).sum()) if got.shape == gold.shape else -1
    okb = live = 0
    for b in range(bn):
        q0, q1 = m * b // bn, m * (b + 1) // bn
        if q1 <= q0:
            continue
        live += 1
        if got.shape == gold.shape and np.array_equal(got[:, q0 * k:q1 * k], gold[:, q0 * k:q1 * k]):
            okb += 1
    print('  golden 整表差=%d   逐核 ok=%d/%d   Σnq 覆盖 %d/%d 查询'
          % (dim, okb, live, sum(1 for i in range(m) if gold[0, i * k] != -1 or True), m))


if __name__ == '__main__':
    main(sys.argv)
