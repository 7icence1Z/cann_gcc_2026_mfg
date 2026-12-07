# -*- coding: utf-8 -*-
"""mut.py —— 变异自证：把**只有本包门开到**的 spOK 压实支里的 `cnt` 削 1。

用法：
  python -X utf8 -B build/c6lanes/mut.py check      # 报 anchor 计数
  python -X utf8 -B build/c6lanes/mut.py apply      # 写变异体
  python -X utf8 -B build/c6lanes/mut.py restore    # 复原并断言 md5 == 子包指纹
"""
import hashlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2586-c6lanes', 'op_kernel', 'radius.cpp')

MUT_MD5 = '58a0e21d723abd93a867009786a71f6b'
OLD = '                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;'
NEW = ('                            const int32_t cnt = (nhx <= 0) ? (int32_t)0\n'
       '                                               : ((nhx < (int32_t)kk) ? (nhx - 1) : (int32_t)kk);  // MUT1')


def rd():
    with io.open(PKG, encoding='utf-8', newline='') as f:
        return f.read()


def wr(t):
    assert t.count('\r') == 0
    with io.open(PKG, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    b = open(PKG, 'rb').read()
    print('bytes=%d lines=%d md5=%s' % (len(b), b.count(b'\n'), hashlib.md5(b).hexdigest()))
    return hashlib.md5(b).hexdigest()


def main(argv):
    mode = argv[1] if len(argv) > 1 else 'check'
    t = rd()
    if mode == 'check':
        print('anchor OLD count=%d  NEW count=%d' % (t.count(OLD), t.count(NEW)))
        return 0
    if mode == 'apply':
        assert t.count(OLD) == 1, t.count(OLD)
        wr(t.replace(OLD, NEW))
        return 0
    assert t.count(NEW) == 1, t.count(NEW)
    md = wr(t.replace(NEW, OLD))
    assert md == MUT_MD5, ('restore mismatch', md)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
