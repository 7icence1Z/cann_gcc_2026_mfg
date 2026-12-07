# -*- coding: utf-8 -*-
"""`RadiusRunRange` 入口（入口①）的兑现探针：本地 harness 默认把 40 核全塞进
`RadiusGlobalCSR`（DRVFIX 最后一补丁）⇒ 入口① 一次都跑不到（`入口R/C = 0/40`）。

这里**只跳过 DRVFIX 的最后一条**（40 线程 CSR 模型），其余补丁照打 ⇒ 驱动恢复
`for (bid) RadiusRunRange(a)` 的顺序形态 ⇒ 入口① 才是唯一通路。
真机上 c6 若因 `k%8!=0` 走接缝路 / 或 `USE_CSR` 门不收，就是这条通路。

用法：python -B build\v2290_rrprobe.py
"""
import importlib.util
import os
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('ap', os.path.join(ROOT, 'build', 'v2290_armprobe.py'))
ap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ap)
rs, ab = ap.rs, ap.ab

PKG = 'v2290-c6xst-cap4k'
CASES = [
    ('rr-k12-n8k-m512', 8192, 512, 12, 6.0, 0),
    ('rr-k10-n8k-m4k', 8192, 4096, 10, 6.0, 0),
    ('rr-k30-n6k-m4k', 6000, 4096, 30, 2.0, 1),
    ('rr-bignq-m16k', 4096, 16384, 8, 1.0, 0),
]


def main():
    saved = list(rs.DRVFIX)
    rs.DRVFIX = saved[:-1]          # 只去掉"40 线程全走 CSR"那一条
    try:
        exe = ap.build_exe(PKG, [(ap.A_CSR90, ap.N_CSR90), (ap.A_RR, ap.N_RR), (ap.A_XST, ap.N_XST)])
    finally:
        rs.DRVFIX = saved
    print('编译 OK（顺序 RunRange 驱动）')
    print('%-20s %-5s %-7s %-7s %-6s %-4s %-4s %-6s %s' % (
        'case', 'gold', '进臂', 'Σnq', '入口R/C', 'nb', '桶', 'span', '备注'))
    bad = 0
    for name, n, m, k, r, ign in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, 'rr_%s.txt' % name)
        raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
        if raw is None:
            print('%-20s CRASH %s' % (name, (err or '')[-120:]))
            bad += 1
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        arms = [tuple(t) for t in ap.RE_ARM.findall(err or '')]
        xst = [tuple(int(x) for x in t) for t in ap.RE_XST.findall(err or '')]
        nh = sum(1 for t in arms if t[2] == '1')
        sumnq = sum(int(t[4]) - int(t[3]) for t in arms if t[2] == '1')
        sR = sum(1 for t in arms if t[0] == 'R')
        sC = sum(1 for t in arms if t[0] == 'C')
        nb = max([t[1] for t in xst], default=-1)
        span = (sum(t[4] for t in xst) / float(len(xst))) if xst else -1.0
        if not ok:
            bad += 1
        print('%-20s %-5s %-7d %-7d %-6s %-4d %-4d %-6.0f %s' % (
            name, 'OK' if ok else 'DIFF', nh, sumnq, '%d/%d' % (sR, sC), nb, len(xst), span,
            '' if ok else (det or msg)[:60]))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


sys.exit(main())
