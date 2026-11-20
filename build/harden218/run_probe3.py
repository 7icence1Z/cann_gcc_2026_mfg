#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""run_probe3.py —— fp16 专项（只写 build/harden218/）。

Q1  `RadiusHalf2Float`（v218 kernel:67-87）**全 65536 个位型**逐位对标 numpy float16
    ⇒ 把"fp16 解码"这条风险从"看了看像对"变成"穷举证明"。
Q2  fp16 端到端：把 ±inf / NaN / 次正规 / 最大正规 塞进 x、y，跑整个 kernel，
    与参考对比（考察 `d2 <= r2` 在 inf/NaN 下的行为）。
"""
import io
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np
import radius_ref as R
import h218

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

LOG = []


def say(s):
    print(s)
    LOG.append(s)


DECODE_DRIVER = r'''
int main() {
    for (uint32_t h = 0; h < 65536u; ++h) {
        const float f = RadiusHalf2Float((uint16_t)h);
        uint32_t u; memcpy(&u, &f, 4);
        printf("%08x\n", u);
    }
    return 0;
}
'''


def probe_decode():
    core = h218.extract_core(os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan',
                                          'op_kernel', 'radius.cpp'))
    src = os.path.join(HERE, 'p3_decode.cpp')
    exe = os.path.join(HERE, 'p3_decode.exe')
    with io.open(src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(h218.PRELUDE + core + DECODE_DRIVER)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, src],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        say('compile failed: ' + (p.stderr or '')[:2000])
        return
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    got = [int(t, 16) for t in r.stdout.split()]
    h = np.arange(65536, dtype=np.uint16)
    ref = h.view(np.float16).astype(np.float32).view(np.uint32)
    got = np.asarray(got, dtype=np.uint32)
    hf = h.view(np.float16)
    nan_mask = np.isnan(hf.astype(np.float32))
    exact = got == ref
    bad_non_nan = int(np.count_nonzero(~exact & ~nan_mask))
    nan_ok = bool(np.all(np.isnan(np.array([0], dtype=np.float32))))  # 占位
    gotf = got.view(np.float32)
    nan_got_ok = int(np.count_nonzero(nan_mask & np.isnan(gotf)))
    nan_total = int(np.count_nonzero(nan_mask))
    say('## Q1  RadiusHalf2Float 全 65536 位型逐位对比 numpy float16')
    say('   非 NaN 位型中不一致个数        = %d / %d' % (bad_non_nan, 65536 - nan_total))
    say('   NaN 位型(2046 个)中解码也是 NaN = %d / %d' % (nan_got_ok, nan_total))
    if bad_non_nan:
        idx = np.flatnonzero(~exact & ~nan_mask)[:10]
        say('   前 10 个不一致: ' + ', '.join(
            '0x%04x: got 0x%08x want 0x%08x' % (int(h[i]), int(got[i]), int(ref[i]))
            for i in idx))
    # 次正规 & 边界点名
    for name, bits in (('+0', 0x0000), ('-0', 0x8000), ('最小次正规', 0x0001),
                       ('最大次正规', 0x03FF), ('最小正规', 0x0400),
                       ('1.0', 0x3C00), ('65504(最大正规)', 0x7BFF), ('+inf', 0x7C00)):
        i = bits
        say('   %-16s 0x%04x -> 0x%08x (%.10g)' % (name, i, int(got[i]),
                                                 float(np.array([got[i]], np.uint32).view(np.float32)[0])))
    say('')


def probe_e2e():
    say('## Q2  fp16 端到端：inf / NaN / 次正规 混入 x、y')
    exe, _ = h218.build(os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan',
                                     'op_kernel', 'radius.cpp'), tag='p3_v218')
    n, m = 8, 4
    # 必须用**f16 可精确表示**的值（dump_case 会拒收有损 f16 用例）：
    # 5.960464477539063e-08 = 0x0001（最小次正规），65504 = 0x7BFF（最大正规）
    sub = float(np.float16(5.960464477539063e-08).astype(np.float32))
    vals = np.array([
        [0.0, 0.0], [1.0, 1.0], [np.inf, 0.0], [-np.inf, 0.0],
        [np.nan, 0.0], [sub, sub], [65504.0, 0.0], [-0.0, 0.0],
    ], dtype=np.float32).reshape(n, 2)
    y = np.array([[0.0, 0.0], [np.inf, 0.0], [65504.0, 0.0], [1.0, 1.0]], np.float32)
    for r, k in ((1.0, 8), (3e38, 8), (0.5, 8)):
        case = R.CASE(x=vals, y=y, r=r, k=k,
                      ptr_x=np.array([0, n], np.int64), ptr_y=np.array([0, m], np.int64),
                      ignore_same=False, dtype='f16')
        tag = 'Q2-f16-r%.0e' % r
        p = os.path.join(HERE, 'cases', tag + '.txt')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        try:
            R.dump_case(case, p)
        except Exception as e:
            say('   %s: dump_case 拒绝该用例（%s）' % (tag, e))
            continue
        op = os.path.join(HERE, 'cases', tag + '.out.txt')
        pr = h218.run(exe, p, op, bn=1)
        if pr.returncode != 0:
            say('   %s: rc=%d %s' % (tag, pr.returncode, (pr.stderr or '')[-300:]))
            continue
        got = R.load_out(op)
        want = R.golden(case, 'wrap-attrlocal-global-scan')
        bad = int(np.count_nonzero(got != want))
        say('   %-16s r=%-8.3g 差异元素=%-4d got row1=%s' % (tag, r, bad, got[1].tolist()))
        say('   %-16s                want row1=%s' % ('', want[1].tolist()))
    say('')


def main():
    probe_decode()
    probe_e2e()
    dst = os.path.join(HERE, 'PROBE3LOG.md')
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    print('wrote', dst)


if __name__ == '__main__':
    main()
