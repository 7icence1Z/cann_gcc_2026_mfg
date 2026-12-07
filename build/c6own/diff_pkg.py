# -*- coding: utf-8 -*-
"""逐字 diff：父包 vs 本包，只该有两处改动（§1 内核 / §2 宿主）。

不做 git（本会话禁），用 difflib 直接比字节解出的文本。输出统一 diff，供 NOTES/报告引用。
"""
import difflib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PAIRS = [
    ('op_kernel/radius.cpp', '§1 容量闸唯一真源'),
    ('op_host/radius.cpp', '§2 钳位 20 → 8'),
]


def main():
    total = 0
    for rel, tag in PAIRS:
        a = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma', rel.replace('/', os.sep))
        b = os.path.join(ROOT, 'ops', 'radius', 'v2457-bd8', rel.replace('/', os.sep))
        ta = io.open(a, encoding='utf-8').read().split('\n')
        tb = io.open(b, encoding='utf-8').read().split('\n')
        d = list(difflib.unified_diff(ta, tb, fromfile='v2335/' + rel, tofile='v2457/' + rel,
                                      n=2, lineterm=''))
        add = sum(1 for x in d if x.startswith('+') and not x.startswith('+++'))
        rem = sum(1 for x in d if x.startswith('-') and not x.startswith('---'))
        total += add + rem
        print('=' * 108)
        print('## %s   %s   +%d/-%d 行' % (rel, tag, add, rem))
        print('=' * 108)
        for x in d:
            print(x)
        print()
    print('-' * 108)
    print('两文件合计改动 %d 行（新增+删除）' % total)
    # 另外两个文件必须逐字节相同
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = open(os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma', rel.replace('/', os.sep)), 'rb').read()
        b = open(os.path.join(ROOT, 'ops', 'radius', 'v2457-bd8', rel.replace('/', os.sep)), 'rb').read()
        print('%-40s 逐字节相同: %s' % (rel, 'YES' if a == b else '!! NO'))
    # 内核禁 API
    k = io.open(os.path.join(ROOT, 'ops', 'radius', 'v2457-bd8', 'op_kernel', 'radius.cpp'),
                encoding='utf-8').read()
    for tok in ('PRINTF', 'getenv'):
        print('kernel 里 %-8s : %d  %s' % (tok, k.count(tok), 'OK' if k.count(tok) == 0 else '!! 违禁'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
