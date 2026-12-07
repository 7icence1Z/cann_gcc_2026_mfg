# -*- coding: utf-8 -*-
"""lipdrain/differ —— 父包 vs 本包的**逐行**差异清单 + 换行/控制符自检（只用标准库）。

用法：python -X utf8 -B build/lipdrain/differ.py
"""
import difflib
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PAR = 'v2571-yub'
ME = 'v2594-lipdrain'
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def rd(path):
    with io.open(path, 'rb') as f:
        b = f.read()
    return b


def main():
    tot = 0
    for rel in FILES:
        pb = rd(os.path.join(ROOT, 'ops', 'radius', PAR, rel))
        mb = rd(os.path.join(ROOT, 'ops', 'radius', ME, rel))
        tot += len(mb)
        crlf = mb.count(b'\r\n')
        ctl = [c for c in mb if c < 0x20 and c not in (0x0A, 0x0D, 0x09)]
        print('%-32s par=%7d me=%7d d=%+6d  crlf=%d ctrl=%d  md5=%s' % (
            rel, len(pb), len(mb), len(mb) - len(pb), crlf, len(ctl),
            hashlib.md5(mb).hexdigest()))
    print('4-file total = %d   (limit 399360, parent 394711, slack 4649, used %+d)'
          % (tot, tot - 394711))
    print('parent kernel md5 = %s' % hashlib.md5(
        rd(os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel/radius.cpp'))).hexdigest())
    # 逐行差异（只看 kernel）
    a = rd(os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel/radius.cpp')).decode('utf-8').split('\n')
    b = rd(os.path.join(ROOT, 'ops', 'radius', ME, 'op_kernel/radius.cpp')).decode('utf-8').split('\n')
    print('\n--- unified diff: op_kernel/radius.cpp  (par -> me) ---')
    nadd = nrem = 0
    for ln in difflib.unified_diff(a, b, 'v2571-yub', ME, n=2, lineterm=''):
        if ln.startswith('+') and not ln.startswith('+++'):
            nadd += 1
        elif ln.startswith('-') and not ln.startswith('---'):
            nrem += 1
        print(ln)
    print('\nadded=%d removed=%d  (唯一变量：格末闸型 + 预取失配时的存活性闸 + 探针钩子)'
          % (nadd, nrem))


if __name__ == '__main__':
    main()
