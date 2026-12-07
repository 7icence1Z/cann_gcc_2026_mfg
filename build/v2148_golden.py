# -*- coding: utf-8 -*-
"""[v2148] 独立标量 golden：复刻 `build/v2117_probe.py` 的 xorshift64 输入，朴素全量扫，
与解剖列落盘的 `o0/o1` 逐槽对拍。

为什么必须自己写 golden：本机的 `v2136_verify` 驱动在「大 m·k + 40 核 CSR」上崩溃
（父包同崩，属既有缺陷），因此**判题形状上从没有过一次真 golden 对拍**。这里用
Python 独立实现（不复用任何算子代码），把 `B == P` 升级成 `B == P == Golden`。

用法：
    python -X utf8 -B build/v2148_golden.py                       # 默认 c4-judge
    python -X utf8 -B build/v2148_golden.py n=20480 m=22272 d=2 k=32 r=0.126 ign=1
"""
import io
import os
import struct
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTD = os.path.join(ROOT, 'build', 'v2148_anatomy_out')

MASK64 = (1 << 64) - 1


class Rng(object):
    """与 `v2117_probe.py` 逐字同构：xorshift64 + `(uint32)(seed>>11)`。"""

    def __init__(self, seed):
        self.s = seed & MASK64

    def next_u(self):
        s = self.s
        s ^= (s << 13) & MASK64
        s ^= s >> 7
        s ^= (s << 17) & MASK64
        self.s = s & MASK64
        return (self.s >> 11) & 0xFFFFFFFF

    def next_f(self):
        # float((int32)(NextU() & 16777215)) / 16777216.0f  ⇒ lo + (hi-lo)*u，lo=-1, hi=1
        u = np.float32(self.next_u() & 16777215) / np.float32(16777216.0)
        return np.float32(-1.0) + np.float32(2.0) * u


def build_inputs(n, m, d, k, ign, same):
    rng = Rng(20261113 + (n * 131 + m * 7 + k * 3 + d * 11 + ign * 2 + same))
    fx = np.empty((n, d), dtype=np.float32)
    for i in range(n):
        for c in range(d):
            fx[i, c] = rng.next_f()
    fy = np.empty((m, d), dtype=np.float32)
    for i in range(m):
        for c in range(d):
            fy[i, c] = fx[(i % n), c] if same else rng.next_f()
    return fx, fy


def golden(fx, fy, n, m, d, k, r, ign, same, blk=256):
    """朴素全量扫：按 j 递增、`dist2 <= r^2`、`ignSame` 跳 `j == i`、取前 k 个。"""
    r2 = np.float32(r) * np.float32(r)
    o0 = np.empty((m, k), dtype=np.int64)
    o1 = np.full((m, k), -1, dtype=np.int64)
    for b0 in range(0, m, blk):
        b1 = min(m, b0 + blk)
        q = fy[b0:b1]                                     # (B, d)
        acc = np.zeros((b1 - b0, n), dtype=np.float32)
        for c in range(d):
            dx = fx[:, c][None, :] - q[:, c][:, None]      # (B, n) float32
            acc = acc + dx * dx                            # 与算子同序：逐维乘加
        hit = acc <= r2
        o0[b0:b1] = np.arange(b0, b1, dtype=np.int64)[:, None]
        for ii in range(b1 - b0):
            j = b0 + ii
            if ign and 0 <= j < n:
                hit[ii, j] = False
            idx = np.nonzero(hit[ii])[0]
            idx = idx[:k]
            o1[b0 + ii, :idx.size] = idx
    return o0, o1


def load_dump(path, m, k):
    raw = open(path, 'rb').read()
    v = np.frombuffer(raw, dtype=np.int64)
    assert v.size == 2 * m * k, (v.size, 2 * m * k)
    return v[:m * k].reshape(m, k), v[m * k:].reshape(m, k)


def main():
    p = dict(n=20480, m=22272, d=2, k=32, r=0.126, ign=1, same=0)
    for a in sys.argv[1:]:
        if '=' in a:
            kk, vv = a.split('=', 1)
            p[kk] = (float(vv) if kk == 'r' else int(vv))
    n, m, d, k = p['n'], p['m'], p['d'], p['k']
    r, ign, same = p['r'], p['ign'], p['same']
    print('== v2148 独立标量 golden ==')
    print('   夹具 n=%d m=%d d=%d k=%d r=%.4f ign=%d same=%d' % (n, m, d, k, r, ign, same))
    fx, fy = build_inputs(n, m, d, k, ign, same)
    print('   输入已复刻（xorshift64，seed=%d）'
          % (20261113 + (n * 131 + m * 7 + k * 3 + d * 11 + ign * 2 + same)))
    g0, g1 = golden(fx, fy, n, m, d, k, r, ign, same)
    print('   golden 完成：填满行 %d/%d（期望：判题密度下几乎所有查询都满 k 槽）'
          % (int((g1 >= 0).all(axis=1).sum()), m))

    tag = 'c4-judge' if (n, m, d, k) == (20480, 22272, 2, 32) else None
    paths = {}
    for t in ('v2148', 'v2136'):
        cand = [os.path.join(OUTD, 'dump_tag=%s_%s.bin' % (t, tag)),
                os.path.join(OUTD, 'dump_%s_%s.bin' % (t, tag))]
        for c in cand:
            if os.path.exists(c):
                paths[t] = c
                break
    if not paths:
        print('   [WARN] 找不到落盘 dump ⇒ 只报 golden，不做对拍')
        print('RESULT golden-only')
        return 0
    for t, path in sorted(paths.items()):
        o0, o1 = load_dump(path, m, k)
        bad0 = int((o0 != g0).sum())
        bad1 = int((o1 != g1).sum())
        print('   %-6s %s' % (t, os.path.basename(path)))
        print('          o0(查询号) 失配 %d / %d ；o1(命中号) 失配 %d / %d'
              % (bad0, o0.size, bad1, o1.size))
        if bad1:
            w = np.argwhere(o1 != g1)
            print('          首 5 处 (row,slot,kernel,golden): %s'
                  % [(int(a), int(b), int(o1[a, b]), int(g1[a, b])) for a, b in w[:5]])
        print('          ⇒ %s' % ('与 golden 逐字节一致' if (bad0 == 0 and bad1 == 0)
                                  else '**不一致**'))
    if len(paths) == 2:
        a = open(paths['v2148'], 'rb').read()
        b = open(paths['v2136'], 'rb').read()
        print('   v2148 vs v2136 dump 逐字节相同：%s' % (a == b))
    print('RESULT %s' % ('PASS' if all(
        int((load_dump(pth, m, k)[0] != g0).sum()) == 0 and
        int((load_dump(pth, m, k)[1] != g1).sum()) == 0
        for pth in paths.values()) else 'FAIL'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
