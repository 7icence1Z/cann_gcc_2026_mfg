# -*- coding: utf-8 -*-
"""v2292 高压探针：直接在 kernel 里打包 [over, stg, mxRes, mxPool, mxQ] 进投票旗子，
读出**每个核真正看到的**容量占用与回退位置。不改冻结文件：patch -> build -> run -> 原样还原(md5 校验)。

stg: 0=正常, 1=P2 点池溢, 2=P5 子格池溢, 3=P3 查询块自溢(应不可达)
旗子编码 p = over*1e13 + stg*1e12 + mxRes*1e8 + mxPool*1e4 + mxQ  (int64，非零即"有人回退")

用法： python -B build/flat_hpprobe.py
"""
import hashlib
import io
import os
import sys
import zlib

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2292-flat-idx-4k'
P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_hpp')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS
import ab2dt as ab

RS.OUTD = ISO

N, M, K = 24576, 24576, 64
RATIOS = [0.01, 0.02, 0.05, 0.10, 0.15]
for _a in sys.argv[1:]:
    if _a.startswith('--n='):
        N = int(_a[4:])
    elif _a.startswith('--m='):
        M = int(_a[4:])
    elif _a.startswith('--r='):
        RATIOS = [float(x) for x in _a[4:].split(',')]

PATCH = [
    ('    bool over = false;',
     '    bool over = false;\n    int32_t mxRes = 0, mxPool = 0, mxQ = 0, stg = 0;'),
    ('        if (nRes + got + 8 > RCAP) { over = true; continue; }',
     '        if (nRes + got + 8 > RCAP) { over = true; stg = 1; continue; }'),
    ('    // ---------- P3: 查询归组到本核矩形',
     '    mxRes = nRes;\n    // ---------- P3: 查询归组到本核矩形'),
    ('        if (poolOver) { over = true; continue; }',
     '        if (nPool > mxPool) { mxPool = nPool; }\n'
     '        if (poolOver) { over = true; stg = 2; continue; }'),
    ('                if (nPool + gc8 > PP) { poolOver = true; break; }',
     '                if (nPool + gc8 > PP) { if (nPool + gc8 > mxPool) { mxPool = nPool + gc8; }'
     ' poolOver = true; break; }'),
    ('        if (over) { break; }',
     '        if (nqc > mxQ) { mxQ = nqc; }\n        if (over) { break; }'),
    ('    sv.SetValue((uint32_t)160, over ? (int64_t)1 : (int64_t)0);',
     '    sv.SetValue((uint32_t)160, (int64_t)over * 10000000000000LL'
     ' + (int64_t)stg * 1000000000000LL + (int64_t)mxRes * 100000000LL'
     ' + (int64_t)mxPool * 10000LL + (int64_t)mxQ);'),
    ('    if (all) { return false; }',
     '    (void)all;'),
    # 探针必需：原码在投票后把 o0[0..160) 复原 ⇒ 旗子被抹掉、dump 读不到。
    #   探针把这段复原换成空屏障（输出前 160 个 token 会被旗子覆盖，diff 因此只看 [160,)）。
    ('    if (bidI == 0) { DataCopy(gO0, sv, 160); }',
     '    PipeBarrier<PIPE_ALL>();'),
]


def main():
    orig = io.open(P, encoding='utf-8', newline='').read()
    md5 = hashlib.md5(orig.encode('utf-8')).hexdigest()
    print('orig md5', md5)
    exe = None
    try:
        pat = orig
        for old, new in PATCH:
            c = pat.count(old)
            assert c == 1, 'anchor %r hit %d' % (old[:60], c)
            pat = pat.replace(old, new, 1)
        assert '\r' not in pat
        io.open(P, 'w', encoding='utf-8', newline='\n').write(pat)
        exe, cdt = RS.build_exe(PKG, '_hpp')
        print('probe build %s %.2fs' % (os.path.basename(exe), cdt))
        print('p = over*1e13 + stg*1e12 + mxRes*1e8 + mxPool*1e4 + mxQ'
              '   (RCAP 4088 / PP 1024 / QCAP 1024)')
        print('-' * 112)
        print('%-8s %-6s %-26s %-26s %-9s %s' % (
            'r', 'ovr', 'mxRes max/mean', 'mxPool max/mean', 'mxQ max', 'stg 分布 / diff'))
        for ratio in RATIOS:
            r = float(np.float32(ratio * 400.0))
            c = ab.case_of('csr-c4-n24k', N, M, 2, K, r, ign=False, dtype='f32',
                           seed=(zlib.crc32(b'csr-c4-n24k') & 0xFFFF) + 7,
                           same=False, bx=1, by=1, half=400)[1]
            out = os.path.join(ISO, 'p_%g.txt' % r)
            raw, err = ab.run(exe, c, out, 40)
            if raw is None:
                print('%-8g CRASH %s' % (r, (err or '')[-200:]))
                continue
            parts = raw.split()[1:]
            packs = [int(parts[bid * 4]) for bid in range(40)]
            over = [p // 10 ** 13 for p in packs]
            stg = [(p // 10 ** 12) % 10 for p in packs]
            mr = [(p // 10 ** 8) % 10 ** 4 for p in packs]
            mp = [(p // 10 ** 4) % 10 ** 4 for p in packs]
            mq = [p % 10 ** 4 for p in packs]
            v = np.array([int(t) for t in parts], dtype=np.int64)
            g = ab.REF.golden(c, RS.cell_name(c)).reshape(-1)
            nd = int(np.count_nonzero(v[160:] != g[160:])) if v.size == g.size else -1
            hist = {}
            for s in stg:
                hist[s] = hist.get(s, 0) + 1
            print('%-8g %-6d %4d / %4.0f   %-12s %4d / %4.0f   %-12s %4d      %s  diff=%d' % (
                r, sum(over), max(mr), float(np.mean(mr)),
                'OVR' if max(mr) > 4088 else 'ok',
                max(mp), float(np.mean(mp)), 'OVR' if max(mp) > 1024 else 'ok',
                max(mq), str(sorted(hist.items())), nd))
    finally:
        io.open(P, 'w', encoding='utf-8', newline='\n').write(orig)
        b = io.open(P, 'rb').read()
        print('restored %d B md5 %s  %s' % (
            len(b), hashlib.md5(b).hexdigest(),
            'IDENTICAL' if hashlib.md5(b).hexdigest() == md5 else 'MISMATCH!!'))


if __name__ == '__main__':
    main()
