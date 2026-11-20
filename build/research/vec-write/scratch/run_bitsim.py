#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""驱动 bitsim：证明「UB 暂存 + DMA」与原直写在**字节级**完全一致。

三层对照（同一份 case 生成器）：
  R  = PRISTINE 二进制（core.inc 原样，o0[s]=vi 直写）        ← 真值
  A0 = PATCHED  二进制 MODE 0（宏换成直写）                  ← 证明"打宏"这一步是惰性的
  B  = PATCHED  二进制 MODE 1（宏换成 UB 暂存 + 按 cap 刷卡）  ← 待验证方案
另跑一条"故意违约"的配置（cap=12 槽，非 8 的倍数）验证不变量会拦下来。

用法： python -B run_bitsim.py [--quick]
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

CASES = [
    # N    M    D  K    IGN FP16 R    BX BY PROBE BHEAD SEED BN
    (64,   1,   2, 8,   0,  0,   1.4, 1, 1, 0,    0,    1,   1),
    (64,   4,   2, 8,   0,  0,   1.4, 1, 1, 0,    0,    2,   1),
    (64,   4,   2, 8,   1,  0,   1.4, 1, 1, 0,    0,    3,   3),
    (97,  17,   3, 64,  0,  0,   2.1, 1, 1, 0,    0,    4,   1),
    (97,  17,   3, 64,  1,  0,   2.1, 3, 3, 1,    1,    5,   1),
    (97,  17,   3, 64,  0,  1,   2.1, 3, 3, 0,    0,    6,   3),
    (200, 75,   2, 32,  0,  0,   3.0, 1, 1, 0,    0,    7,   40),
    (200, 75,   2, 32,  0,  1,   3.0, 4, 2, 1,    0,    8,   5),
    (257, 33,   3, 128, 0,  1,   4.0, 1, 1, 0,    0,    9,   7),
    (129, 5,    2, 16,  1,  0,   0.9, 2, 1, 0,    0,    10,  2),
    (129, 5,    2, 16,  0,  1,   0.0, 1, 1, 0,    0,    11,  1),   # r=0：整段 (-1,-1)
    (33,  8,    3, 8,   0,  0,   1.0, 1, 1, 1,    0,    12,  3),   # probe（单批 ⇒ 死路）
]

CAPS = [8, 16, 128, 4096]


def build():
    for extra, out in ([['-DPRISTINE'], 'bitsim_r.exe'], ([], 'bitsim_p.exe')):
        cmd = ['g++', '-O2', '-std=c++17', '-o', out, 'bitsim.cpp'] + extra
        r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
        if r.returncode != 0:
            print('BUILD FAIL', out)
            print(r.stderr[-3000:])
            return False
        print('built', out)
    return True


def run(exe, argv):
    r = subprocess.run([os.path.join(HERE, exe)] + [str(x) for x in argv],
                       cwd=HERE, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, r.stdout, r.stderr


def body(stdout):
    lines = stdout.strip().split('\n')
    return lines[1:]   # 第一行是 E


def main():
    quick = '--quick' in sys.argv
    if not os.path.exists(os.path.join(HERE, 'core_p.inc')):
        print('先跑 python -B mkcore.py')
        return 2
    if not build():
        return 2
    cases = CASES[:6] if quick else CASES
    ncmp = nfail = 0
    tot_scalar = tot_dma = tot_bytes = tot_skip = 0
    for cs in cases:
        (N, M, D, K, IGN, FP16, R, BX, BY, PROBE, BHEAD, SEED, BN) = cs
        # R = 基准
        rc, so, se = run('bitsim_r.exe', [0, 0] + list(cs))
        if rc != 0:
            print('R FAIL', cs, se[-500:])
            return 3
        golden = body(so)
        tag = 'N=%d M=%d D=%d K=%d fp16=%d bx=%d by=%d prb=%d bh=%d bn=%d' % (N, M, D, K, FP16, BX, BY, PROBE, BHEAD, BN)
        # A0：打宏后仍是直写
        rc, so, se = run('bitsim_p.exe', [0, 0] + list(cs))
        ncmp += 1
        if rc != 0 or body(so) != golden:
            print('A0 MISMATCH', tag)
            nfail += 1
        # B：暂存 + DMA，扫多个 cap
        ok = True
        for cap in CAPS:
            for mode in (1, 4):          # 1 = 空槽仍显式下值；4 = 预填 + 空槽不下值
                rc, so, se = run('bitsim_p.exe', [mode, cap] + list(cs))
                ncmp += 1
                if rc != 0:
                    print('B FAIL mode=%d rc=%d cap=%d %s' % (mode, rc, cap, tag), se[-400:])
                    nfail += 1
                    ok = False
                    continue
                if body(so) != golden:
                    bad = sum(1 for a, b in zip(body(so), golden) if a != b)
                    print('B MISMATCH mode=%d cap=%d %s  (%d 个槽不同)' % (mode, cap, tag, bad))
                    nfail += 1
                    ok = False
                for ln in se.split('\n'):
                    if ln.startswith('STAT'):
                        kv = dict(x.split('=') for x in ln.split()[1:])
                        if mode == 1:
                            tot_scalar += int(kv['scalar'])
                            tot_dma += int(kv['dma'])
                            tot_bytes += int(kv['bytes'])
                        else:
                            tot_skip += int(kv['skip'])
        print('%-72s %s' % (tag, 'OK' if ok else 'FAIL'))
    # 故意违约：cap 不是 8 槽倍数 ⇒ 必须 FATAL
    vcase = cases[3]                       # M=17,K=64 ⇒ 1088 槽，足够撑满 cap=12
    bad_rc, _, bad_se = run('bitsim_p.exe', [1, 12] + list(vcase))
    viol = (bad_rc != 0) and ('FATAL' in bad_se)
    print('\n== 违约配置(cap=12 槽，非 8 的倍数)：%s ==' % ('被不变量拦下 OK' if viol else '没拦住 !!!'))
    print('== 比对 %d 次，失败 %d 次 ==' % (ncmp, nfail))
    # 单例 burst 统计（M=17,K=64 ⇒ E=1088 槽 = 8704 B/行）
    for cap in (128, 512, 4096):
        rc, so, se = run('bitsim_p.exe', [4, cap] + list(vcase))
        for ln in se.split('\n'):
            if ln.startswith('STAT'):
                kv = dict(x.split('=') for x in ln.split()[1:])
                print('   单核 e=1088 槽 cap=%-5s 标量写 %-5s 次(预填省下 %-5s) -> DMA %-3s 次，%s 字节，最长 burst %s B'
                      % (cap, kv['scalar'], kv['skip'], kv['dma'], kv['bytes'], kv['burstMax']))
    if tot_dma:
        print('== 汇总：模式1 标量写 %d 次 -> DMA %d 次(%d 字节)；模式4 再多省 %d 个空槽标量写 =='
              % (tot_scalar, tot_dma, tot_bytes, tot_skip))
    return 0 if (nfail == 0 and viol) else 1


if __name__ == '__main__':
    sys.exit(main())
