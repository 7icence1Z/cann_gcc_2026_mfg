# -*- coding: utf-8 -*-
"""[v229] 建包：ops/radius/v218-wrapscan -> ops/radius/v229-pystart

唯一改动：环绕起点 `xb = a.px[b]`  ->  `xb = a.py[b]`（含参照的钳位口径）。
其余 7 个上传文件 + 整包结构**二进制复制**（逐字节不变）。
所有本脚本写出的文件都是 LF-only、无 0x00-0x1F 控制字符（除 \\n / \\t）。

用法：python build/_v229_01_copy.py
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v229-pystart')

FILES = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]

OLD = '                xb = a.px[b];\n'
NEW = ('                // [v229] \u73af\u7ed5\u8d77\u70b9\uff1aptr_x[b] -> ptr_y[b]'
       '\uff08\u552f\u4e00\u53d8\u91cf\uff1b\u94b3\u4f4d\u53e3\u5f84\u7167\u62c4\u53c2\u7167 golden \u7684 xf/s0\uff09\n'
       '                const int64_t xf = a.py[b];\n'
       '                xb = (xf > a.n) ? a.n : xf;   // \u53c2\u7167: if xf > n: xf = n\n'
       '                if (xb < 0) { xb = 0; }       // \u53c2\u7167: s0 = max(0, min(xf, n))\n')


def md5(b):
    return hashlib.md5(b).hexdigest()


def check_bytes(name, data):
    assert b'\r\n' not in data, '%s 含 CRLF' % name
    assert b'\r' not in data, '%s 含裸 CR' % name
    ctrl = [c for c in data if c < 0x20 and c not in (0x0a, 0x09)]
    assert not ctrl, '%s 含控制字符 %r' % (name, ctrl[:8])


def main():
    if os.path.isdir(DST):
        raise SystemExit('已存在，拒绝覆盖: %s' % DST)
    for f in FILES:
        s = os.path.join(SRC, f)
        d = os.path.join(DST, f)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with open(s, 'rb') as fh:
            raw = fh.read()
        with open(d, 'wb') as fh:
            fh.write(raw)
        assert md5(raw) == md5(open(d, 'rb').read())
        print('copy  %-32s %8d B  md5=%s' % (f, len(raw), md5(raw).upper()))

    kp = os.path.join(DST, 'op_kernel/radius.cpp')
    with open(kp, 'rb') as fh:
        data = fh.read()
    text = data.decode('utf-8')
    assert text.count(OLD) == 1, '锚点出现 %d 次' % text.count(OLD)
    text = text.replace(OLD, NEW)
    out = text.encode('utf-8')
    check_bytes('op_kernel/radius.cpp', out)
    with open(kp, 'wb') as fh:
        fh.write(out)
    n_old, n_new = data.count(b'\n'), out.count(b'\n')
    print('patch %-32s %8d B -> %8d B   lines %d -> %d   md5=%s'
          % ('op_kernel/radius.cpp', len(data), len(out), n_old,
             out.count(b'\n'), md5(out).upper()))

    # NOTES.md 由 build/_v229_notes.py 生成（这里只放占位，保证 S3 能列出）
    notes = ('# v229-pystart\n\n'
             'NOTES \u751f\u6210\u4e2d\u3002\n')
    nb = notes.encode('utf-8')
    check_bytes('NOTES.md', nb)
    with open(os.path.join(DST, 'NOTES.md'), 'wb') as fh:
        fh.write(nb)
    print('NEW   %-32s %8d B' % ('NOTES.md', len(nb)))
    print('OK  包已建: %s' % os.path.relpath(DST, ROOT))


if __name__ == '__main__':
    main()
