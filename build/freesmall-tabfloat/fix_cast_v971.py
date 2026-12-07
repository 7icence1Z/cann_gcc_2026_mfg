#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""fix_cast_v971.py —— 拆掉 v971-tabfloat 里的地雷：两处 `unsigned -> float` 强转。

背景（判题机原文，sid 6b0677a785ad43bbe0e43891，v980 全 8 格 Compile Error）：
    radius.cpp:1096:68: error: cast between floating and unsigned integer variable
                        is not allowed in aicore function
    radius.cpp:1101:34: error: cast between floating and unsigned integer variable
                        is not allowed in aicore function
`v980` 与 `v971` 是同一份 34 行 delta 的两个落点 ⇒ **同样的两行，同样的编译错误**。
`v971` 至今未发，若原样发出去就是白烧一发。

改法（+9 B × 2 = +18 B）：
    (float)(e * st)      -> (float)(int32_t)(e * st)
    (float)(st * len)    -> (float)(int32_t)(st * len)

只动这两行，别的一个字节不动；写完断言 CRLF=0。
"""
import hashlib
import io
import sys

PKG = 'ops/radius/v971-tabfloat/op_kernel/radius.cpp'
OLD_MD5 = '597BDBB78B8507ECFC74C7C97202615E'
OLD_LEN = 131446

PAIRS = [
    ('for (uint32_t e = 0; e < len; ++e) { ft.SetValue(e, (float)(e * st)); }',
     'for (uint32_t e = 0; e < len; ++e) { ft.SetValue(e, (float)(int32_t)(e * st)); }'),
    ('Adds(ftd, ft, (float)(st * len), (int32_t)cnt);',
     'Adds(ftd, ft, (float)(int32_t)(st * len), (int32_t)cnt);'),
]


def main():
    with open(PKG, 'rb') as f:
        raw = f.read()
    md5 = hashlib.md5(raw).hexdigest().upper()
    print('前: md5=%s bytes=%d lines=%d crlf=%d' %
          (md5, len(raw), raw.count(b'\n'), raw.count(b'\r\n')))
    assert md5 == OLD_MD5, 'md5 不是预期的 %s，中止（可能已被别人改过）' % OLD_MD5
    assert len(raw) == OLD_LEN, 'bytes 不是预期的 %d' % OLD_LEN

    text = raw.decode('utf-8')
    for old, new in PAIRS:
        assert text.count(old) == 1, '待改字符串出现 %d 次（应为 1）: %s' % (text.count(old), old)
        text = text.replace(old, new)

    out = text.encode('utf-8')
    crlf = out.count(b'\r\n')
    assert crlf == 0, 'CRLF=%d' % crlf
    with open(PKG, 'wb') as f:
        f.write(out)
    print('后: md5=%s bytes=%d delta=%+d crlf=%d' %
          (hashlib.md5(out).hexdigest().upper(), len(out), len(out) - len(raw), crlf))
    return 0


if __name__ == '__main__':
    sys.exit(main())
