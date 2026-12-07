# -*- coding: utf-8 -*-
"""v2415_md5：新包的 4 文件体积/md5 + 与血统包的逐行改动清单（唯一变量的机器可核证据）。

用法：python -X utf8 -B build/v2415_md5.py [包名] [血统包名]
只读：不写任何包内文件。
"""
import difflib
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2415-armclass'
PAR = sys.argv[2] if len(sys.argv) > 2 else 'v2335-us4-fma'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius_tiling.h']

tot_new = tot_par = 0


def md5(b):
    return hashlib.md5(b).hexdigest()


for rel in FILES:
    pn = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
    pp = os.path.join(ROOT, 'ops', 'radius', PAR, rel)
    bn = open(pn, 'rb').read()
    bp = open(pp, 'rb').read()
    tn = io.open(pn, encoding='utf-8', newline='').read()
    tp = io.open(pp, encoding='utf-8', newline='').read()
    tot_new += len(bn)
    tot_par += len(bp)
    print('%-30s %8d B (父 %8d, %+d)  md5=%s' % (rel, len(bn), len(bp), len(bn) - len(bp), md5(bn)))
    print('%-30s lines %5d -> %5d   CRLF=%d  BOM=%s' %
          ('', tn.count('\n'), tp.count('\n'), bn.count(b'\r\n'), bn[:3] == b'\xef\xbb\xbf'))
    if bn == bp:
        print('    (逐字节相同)')
        continue
    # 用 SequenceMatcher 只列"真正改了哪几行"，不打印全文
    sn = tn.split('\n')
    sp = tp.split('\n')
    sm = difflib.SequenceMatcher(None, sp, sn, autojunk=False)
    hunks = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        hunks += 1
        print('    [%s] 父 L%d-%d (%d 行) -> 新 L%d-%d (%d 行)' %
              (tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
        for k in range(j1, min(j2, j1 + 3)):
            s = sn[k]
            print('      + %s' % (s[:150] + ('…' if len(s) > 150 else '')))
        if j2 - j1 > 3:
            # 长注释块的尾部也报一行，便于定位
            print('      + …（共 %d 行新增/替换）… + %s' % (j2 - j1, sn[j2 - 1][:100]))
    print('    hunks=%d' % hunks)

print('')
print('四文件合计：新 %d B / 父 %d B (%+d B)，红线 390 KB = %d B ⇒ 余量 %d B' %
      (tot_new, tot_par, tot_new - tot_par, 390 * 1024, 390 * 1024 - tot_new))
