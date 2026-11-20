# -*- coding: utf-8 -*-
"""[v229] 文本体检：所有本包/本轮产出的文本文件必须 LF-only、无 0x00-0x1F 控制字符。

用法：python build/_v229_07_notes_check.py
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGETS = [
    'ops/radius/v229-pystart/NOTES.md',
    'ops/radius/v229-pystart/op_kernel/radius.cpp',
    'ops/radius/v229-pystart/README.md',
    'ops/radius/v229-pystart/CMakeLists.txt',
    'ops/radius/v229-pystart/op_host/radius.cpp',
    'ops/radius/v229-pystart/op_host/CMakeLists.txt',
    'ops/radius/v229-pystart/op_kernel/CMakeLists.txt',
    'ops/radius/v229-pystart/op_kernel/radius_tiling.h',
    'ops/radius/v229-pystart/op_kernel/tiling_key_radius.h',
    'build/_v229_01_copy.py',
    'build/_v229_01b_fix.py',
    'build/_v229_04_gate.py',
    'build/_v229_05_cell.py',
    'build/_v229_06_md5.py',
    'build/_v229_07_notes_check.py',
    'build/_v229_ab.py',
    'build/_v229_lock.py',
    'build/_v229_04_gate.log',
    'build/_v229_05_cell.log',
    'build/_v229_06_md5.log',
    'build/_v229_ab.log',
]


def main():
    # 底座自带的 CRLF：ops/radius/v218-wrapscan/op_host/CMakeLists.txt 本来就是 CRLF
    # （24 个 CR，md5 8FE847F4…）。本包对它做的是**逐字节复制**，所以这里登记为"继承"，不算本包产出。
    inherited = {
        'ops/radius/v229-pystart/op_host/CMakeLists.txt':
            ('ops/radius/v218-wrapscan/op_host/CMakeLists.txt', 24),
    }
    bad = 0
    for rel in TARGETS:
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            print('MISS %s' % rel)
            bad += 1
            continue
        with open(p, 'rb') as fh:
            data = fh.read()
        n_cr = data.count(b'\r')
        ctrl = [c for c in data if c < 0x20 and c not in (0x0a, 0x09)]
        if rel in inherited:
            src_rel, exp_cr = inherited[rel]
            with open(os.path.join(ROOT, src_rel), 'rb') as fh:
                same = fh.read() == data
            ok = same and n_cr == exp_cr
            print('%-3s %-58s %8d B  CR=%-3d ctrl=%-2d 继承底座 CRLF / 与底座逐字节相同=%s'
                  % ('OK*' if ok else 'BAD', rel, len(data), n_cr, len(ctrl), same))
            if not ok:
                bad += 1
            continue
        mix16 = [c for c in data if 0x7f <= c < 0xa0]
        ok = (n_cr == 0 and not ctrl)
        if not ok:
            bad += 1
        print('%-3s %-58s %8d B  CR=%-3d ctrl=%-2d del=%d'
              % ('OK' if ok else 'BAD', rel, len(data), n_cr, len(ctrl),
                 len(mix16)))
        if ctrl:
            print('     控制字符前 8 个: %r' % (ctrl[:8],))
        # 纯 ASCII 文件的行尾断言（Markdown 允许 UTF-8，这里只查 CR/控制符）
        if rel.endswith('.md'):
            assert b'\r' not in data
    print('RESULT: %s' % ('ALL LF-ONLY（* = 继承底座 CRLF）' if bad == 0
                          else 'FAIL (%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
