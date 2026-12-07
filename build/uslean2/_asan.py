# -*- coding: utf-8 -*-
"""本地 shim 长跑体检：用 UBSan / libstdc++ 调试模式重编 TU，看内核路径有没有 UB。
用法：python -B -X utf8 build/uslean2/_asan.py <pkg> [--san=ub|glibc|asan] [--r=1.0] [--n=1960] [--m=15232]
"""
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (os.path.join(ROOT, 'build', 'v2202_suite'), os.path.join(ROOT, 'build', 'research', '2dtile')):
    if p not in sys.path:
        sys.path.insert(0, p)

import ab2dt as ab            # noqa: E402
import run_suite as rs        # noqa: E402

OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
       '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());\n')
NEW = ('    static std::vector<uint8_t> s_xa, s_ya;\n'
       '    s_xa.assign(c.xbuf.size() + 128, 0); s_ya.assign(c.ybuf.size() + 128, 0);\n'
       '    std::memcpy(s_xa.data(), c.xbuf.data(), c.xbuf.size());\n'
       '    std::memcpy(s_ya.data(), c.ybuf.data(), c.ybuf.size());\n'
       '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(((uintptr_t)s_xa.data() + 63u) & ~(uintptr_t)63u);\n'
       '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(((uintptr_t)s_ya.data() + 63u) & ~(uintptr_t)63u);\n')

FLAGS = {
    'ub': '-fsanitize=undefined -fno-sanitize-recover=all',
    'asan': '-fsanitize=address',
    'glibc': '-D_GLIBCXX_DEBUG -D_GLIBCXX_ASSERTIONS',
}


def main(argv):
    pkg = argv[1]
    san = 'ub'
    n, m, k, hf, r, bn = 1960, 15232, 32, 64, 1.00, 40
    for a in argv[2:]:
        if a.startswith('--san='):
            san = a.split('=', 1)[1]
        elif a.startswith('--n='):
            n = int(a.split('=', 1)[1])
        elif a.startswith('--m='):
            m = int(a.split('=', 1)[1])
        elif a.startswith('--k='):
            k = int(a.split('=', 1)[1])
        elif a.startswith('--half='):
            hf = int(a.split('=', 1)[1])
        elif a.startswith('--r='):
            r = float(a.split('=', 1)[1])
        elif a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])

    exe0, _ = rs.build_exe(pkg, '_t4p')
    tu = os.path.join(rs.OUTD, '_tu_%s_t4p.cpp' % pkg)
    s = io.open(tu, encoding='utf-8').read()
    assert s.count(OLD) == 1, 'drv 指针锚点不唯一'
    s = s.replace(OLD, NEW)
    if '#include <cstring>' not in s:
        s = '#include <cstring>\n#include <cstdint>\n' + s
    tu2 = os.path.join(rs.OUTD, '_tu_%s_t4s.cpp' % pkg)
    io.open(tu2, 'w', encoding='utf-8', newline='\n').write(s)
    exe2 = os.path.join(rs.OUTD, '_%s_t4s.exe' % pkg)
    cmd = [ab.GXX, '-O1', '-g', '-std=c++17', '-w', '-pthread', '-o', exe2, tu2]
    cmd[-4:-4] = FLAGS[san].split()
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败 san=%s' % san)
        print((p.stdout or '')[-3000:])
        print((p.stderr or '')[-3000:])
        return
    case = ab.case_of('c3t4', n, m, 2, k, r, ign=False, dtype='f32',
                      seed=(zlib.crc32(b'c3t4') & 0xFFFF) + 7, same=False, bx=1, by=1, half=hf)
    out = os.path.join(rs.OUTD, 't4s_%s.txt' % pkg)
    raw, err = ab.run(exe2, case[1], out, bn)
    if isinstance(err, (bytes, bytearray)):
        err = err.decode('utf-8', 'replace')
    err = err or ''
    keep = [ln for ln in err.split('\n')
            if any(t in ln for t in ('runtime error', 'ERROR: ', 'SUMMARY', 'assert', 'Assertion',
                                     'terminate', 'Aborted', 'sanitiz', 'what():'))]
    print('--- san=%s 命中 %d 行 ---' % (san, len(keep)))
    for ln in keep[:40]:
        print(ln[:220])
    print('--- stderr 尾部 ---')
    for ln in err.split('\n')[-12:]:
        print(ln[:220])
    if raw is not None:
        got = None
        try:
            toks = raw.split()
            E = int(toks[0])
            import numpy as np
            got = np.array([int(t) for t in toks[1:1 + 2 * E]], dtype=np.int64).reshape(2, E)
        except Exception as e:            # noqa: BLE001
            print('raw 解析失败', e)
        if got is not None:
            print('dump md5ish sum=%d shape=%s' % (int(got.sum()), got.shape))


if __name__ == '__main__':
    main(sys.argv)
