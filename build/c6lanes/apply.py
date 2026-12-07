# -*- coding: utf-8 -*-
"""apply.py —— 唯一变量：`RadiusGlobalCSR` 阶段 5 的整池排序门 `real >= 64` -> `real >= 16`。

用法：python -X utf8 -B build/c6lanes/apply.py [apply|restore]
不改任何既有包；只写 ops/radius/v2586-c6lanes/op_kernel/radius.cpp。
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2586-c6lanes', 'op_kernel', 'radius.cpp')

OLD = ('            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) '
       '&& (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));')
NEW = ('            // [v2586-c6lanes] 池长门 64 -> 16（唯一变量）：判题 c6 档 al64 == 64、每格 qn ~ 14、\n'
       '            //   实测 real 均值 34~50（min 7~16）⇒ 恒被 64 拒 ⇒ 逐查询 O(nhx*kk) 标量插入排序。\n'
       '            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 16) '
       '&& (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));')

def parent_md5():
    p = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub', 'op_kernel', 'radius.cpp')
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def show(tag):
    b = open(PKG, 'rb').read()
    t = b.decode('utf-8')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n']
    print('%s bytes=%d lines=%d md5=%s CRLF=%d CR=%d ufffd=%d ctrl=%d brace=%d'
          % (tag, len(b), t.count('\n'), hashlib.md5(b).hexdigest(), b.count(b'\r\n'),
             b.count(b'\r'), t.count('\ufffd'), len(ctrl),
             t.count('{') - t.count('}')))
    return hashlib.md5(b).hexdigest()


def main(argv):
    mode = argv[1] if len(argv) > 1 else 'apply'
    with io.open(PKG, encoding='utf-8', newline='') as f:
        t = f.read()
    if mode == 'apply':
        assert t.count(OLD) == 1, t.count(OLD)
        assert t.count('real >= 16') == 0
        t = t.replace(OLD, NEW)
    else:
        assert t.count(NEW) == 1, t.count(NEW)
        t = t.replace(NEW, OLD)
    assert t.count('\r') == 0
    with io.open(PKG, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    md = show(mode)
    if mode == 'restore':
        assert md == parent_md5(), ('restore md5 != parent', md, parent_md5())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
