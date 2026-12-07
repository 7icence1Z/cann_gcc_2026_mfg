# -*- coding: utf-8 -*-
"""单发诊断：同一 fixture 在 v2265 / v2267 上各跑一次，打印**全部** STAT/SORT 读数 + 输出差异统计。"""
import importlib.util
import io
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, SUITE)
spec = importlib.util.spec_from_file_location('rsdiag', os.path.join(SUITE, 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab


def one(pkg, tag, name, n, m, d, k, r, dt, ign, bn):
    exe, _ = rs.build_exe(pkg, tag)
    c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(ROOT, 'build', 'v2267_soa', '_ab', '%s_%s_b%d.txt' % (pkg, name, bn))
    raw, err = ab.run(exe, c, out, bn)
    kv = rs.parse_all(err)
    print('%-22s %s  %s' % (pkg, 'CRASH' if raw is None else 'ok',
                            ' '.join('%s=%s' % (a, b) for a, b in sorted(kv.items()))))
    if raw is None:
        print('---- stderr tail ----')
        print((err or '(empty)')[-2500:])
    return out


def diff2(pa, pb):
    a = io.open(pa, 'rb').read()
    b = io.open(pb, 'rb').read()
    print('bytes %d vs %d' % (len(a), len(b)))
    if len(a) != len(b):
        print('LEN DIFF')
        return
    bad = [i for i in range(0, len(a), 8) if a[i:i + 8] != b[i:i + 8]]
    print('differing int64 slots: %d / %d' % (len(bad), len(a) // 8))
    for i in bad[:12]:
        print('  slot %-8d A=%-22d B=%d' % (i // 8,
                                            struct.unpack('<q', a[i:i + 8])[0],
                                            struct.unpack('<q', b[i:i + 8])[0]))


def main():
    oa = one('v2265-c5-postS-ign', '_dA', 'diag-c4', 24576, 25600, 2, 64, 6.0, 'f32', 0, 40)
    ob = one('v2267-c4-soa', '_dB', 'diag-c4', 24576, 25600, 2, 64, 6.0, 'f32', 0, 40)
    diff2(oa, ob)


if __name__ == '__main__':
    main()
