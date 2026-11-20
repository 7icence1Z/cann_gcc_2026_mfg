# -*- coding: utf-8 -*-
"""建包 ops/radius/v221-wrapsorted —— 从 v218-wrapscan 完整复制，只改 op_kernel/radius.cpp。

唯一变量：一个查询按扫描序（环绕序）收满 K 个命中后，写槽位之前把这 K 个按 j 升序重排
（截断先于排序）。其余一个字节都不动。

所有写文件走 io.open(..., 'w', encoding='utf-8', newline='\n')，写完断言行内无 CR、
无控制字符。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v221-wrapsorted')

KERNEL_REL = 'op_kernel/radius.cpp'
OTHERS = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]

WANT_SRC_MD5 = 'b2b1d4f8aa337bfdfd45e0f6627f824a'
WANT_SRC_BYTES = 15040
WANT_SRC_LINES = 335

ANCHOR = 'radius_done:\n    // C6: \u672a\u547d\u4e2d\u69fd\u4f4d\u5fc5\u987b\u662f (-1, -1)\n'

BLOCK = '''radius_done:
    // [v221] S4 / scanidx: \u9009\u533a\u4e0d\u52a8\uff08\u4ecd\u662f\u626b\u63cf\u5e8f\u524d K\uff0c\u622a\u65ad\u5148\u4e8e\u6392\u5e8f\uff09\uff0c
    //   \u4f46\u8fd9 K \u4e2a\u547d\u4e2d\u5199\u5165\u69fd\u4f4d\u524d\u6309 j \u5347\u5e8f\u91cd\u6392\uff08\u5c31\u5730\u63d2\u5165\u6392\u5e8f\uff0c\u4e0d\u5f15\u5165\u5934\u6587\u4ef6 / \u4e0d\u52a8\u6001\u5206\u914d\uff09\u3002
    //   o0[slot..slot+cnt) \u6052\u4e3a i\uff0c\u6240\u4ee5\u53ea\u9700\u642c o1\uff1b\u4e24\u884c\u7684\u5bf9\u8c03\u5e8f\u4e0e\u53ea\u6392 o1 \u7b49\u4ef7\u3002
    for (int64_t a = 1; a < cnt; ++a) {
        const int64_t key = o1[slot + a];
        int64_t p = a - 1;
        for (; p >= 0 && o1[slot + p] > key; --p) {
            o1[slot + p + 1] = o1[slot + p];
        }
        o1[slot + p + 1] = key;
    }
    // C6: \u672a\u547d\u4e2d\u69fd\u4f4d\u5fc5\u987b\u662f (-1, -1)
'''


def md5_bytes(path):
    data = open(path, 'rb').read()
    return hashlib.md5(data).hexdigest(), data


def check_clean(text, path):
    assert '\r\n' not in text, '%s: CRLF' % path
    ctrl = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, '%s: control chars %r' % (path, ctrl[:8])


def main():
    src_k = os.path.join(SRC, KERNEL_REL)
    h, data = md5_bytes(src_k)
    print('v218 kernel md5=%s bytes=%d' % (h, len(data)))
    assert h == WANT_SRC_MD5, 'v218 kernel md5 changed: %s' % h
    assert len(data) == WANT_SRC_BYTES, 'v218 kernel bytes changed: %d' % len(data)
    assert b'\r\n' not in data, 'v218 kernel has CRLF'
    text = data.decode('utf-8')
    nlines = text.count('\n') + 1 if not text.endswith('\n') else text.count('\n')
    print('v218 kernel lines=%d (splitlines=%d)' % (nlines, len(text.splitlines())))
    assert nlines == WANT_SRC_LINES, 'v218 kernel line count changed: %d' % nlines
    assert text.count(ANCHOR) == 1, 'anchor not unique: %d' % text.count(ANCHOR)

    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(DST, 'op_host'), exist_ok=True)

    new_text = text.replace(ANCHOR, BLOCK)
    dst_k = os.path.join(DST, KERNEL_REL)
    with io.open(dst_k, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_text)
    check_clean(new_text, dst_k)

    for rel in OTHERS:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        shutil.copyfile(s, d)
        hs, ds = md5_bytes(s)
        hd, dd = md5_bytes(d)
        assert hs == hd, '%s copy mismatch' % rel
        # 复制件必须与 v218 逐字节相同 ⇒ 不强制 LF（v218 的 op_host/CMakeLists.txt
        # 本身就是 CRLF 24 处，pack_gate 也没拦；改它反而会破坏"逐字节相同"）。
        print('copy OK %-36s md5=%s bytes=%d crlf=%d'
              % (rel, hd, len(dd), dd.count(b'\r\n')))

    hn, dn = md5_bytes(dst_k)
    print('')
    print('v221 kernel md5=%s bytes=%d' % (hn, len(dn)))
    print('v221 kernel lines(splitlines)=%d  trailing-nl=%s'
          % (len(new_text.splitlines()), new_text.endswith('\n')))
    print('delta bytes=%+d' % (len(dn) - len(data)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
