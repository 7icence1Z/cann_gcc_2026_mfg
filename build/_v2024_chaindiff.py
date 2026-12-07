# -*- coding: utf-8 -*-
"""逐跳函数级差分：v2014 -> v2015 -> v2016 -> v2018 -> v2019 -> v2020 -> v2022 -> v2024。

目的（Task 1 收口）：c6 的判题读数只有两个 —— v2014 = 256.105 µs、v2020 = 287.036 µs
（`build/shotlog.tsv` L452/L454；v2015/v2017/v2018/v2019 从未发炮，v2016 本身 RE）。
所以"c6 +30.9 µs 是 v2016 fasttail 造成的"必须证明：**这 6 跳里除了 `RadiusUbDirect`，
没有任何 c6 会执行的代码被改过**。本脚本把每跳的差异按"所在函数"归并，并单独列出
顶层大块（函数 / 结构体 / constexpr 布局）与 host / tiling_key / tiling.h 的 md5。
"""
import difflib
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAIN = ['v2014-c3q40-il8', 'v2015-d3-gmask', 'v2016-c6-fasttail', 'v2018-fix-d3mask',
         'v2019-c2logn-us4clean', 'v2020-csr-fast', 'v2022-c2direct', 'v2024-c2direct-clean']

FUNC = re.compile(r'^(?:template\s*<[^>]*>\s*)?(?:__aicore__\s+)?(?:inline\s+)?'
                  r'(?:[\w:<>,\s\*&]+?)\b(\w+)\s*\(')
TOP = re.compile(r'^(?:struct|class|namespace|constexpr|static constexpr|ASCENDC_TPL|#define)')


def read(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')


KEYWORDS = {'if', 'for', 'while', 'switch', 'return', 'else', 'do', 'case', 'sizeof',
            'static_assert', 'if_constexpr'}


def owners(lines):
    """每行归属的最近"顶层名字"。只认**顶格**定义行（缩进 0），避免把 `for`/`if` 当函数名。"""
    own = ['<prologue>'] * len(lines)
    cur = '<prologue>'
    tmpl = None
    for i, l in enumerate(lines):
        own[i] = cur
        if not l or l[0] in ' \t':
            continue
        s = l.rstrip()
        if s.startswith('//'):
            continue
        if s.startswith('template'):
            tmpl = s
            continue
        m2 = TOP.match(l)
        if m2 and not s.startswith('static_assert'):
            nm = re.search(r'(?:struct|class|namespace|constexpr|static constexpr|#define)\s+'
                           r'(?:[\w:<>]+\s+)*?(\w+)', s)
            cur = 'top:' + (nm.group(1) if nm else s[:40])
            tmpl = None
            continue
        if s.endswith('{') or s.endswith(',') or s.endswith(')'):
            m = re.search(r'([A-Za-z_]\w*)\s*\(', s)
            if m and m.group(1) not in KEYWORDS:
                cur = 'fn:' + m.group(1) + ('  [tmpl]' if tmpl else '')
                tmpl = None
    return own


def hunk_report(pa, pb, la, lb):
    sa = owners(la)
    sb = owners(lb)
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    agg = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        # 归属：取改动块前后两侧所属名字（父包侧优先）
        names = set()
        for i in range(max(0, i1 - 1), min(len(la), max(i1, i2 - 1) + 1)):
            names.add(sa[i])
        for j in range(max(0, j1 - 1), min(len(lb), max(j1, j2 - 1) + 1)):
            names.add(sb[j])
        for nm in names:
            d = agg.setdefault(nm, [0, 0])
            d[0] += (i2 - i1)
            d[1] += (j2 - j1)
    return agg


def main():
    out = []
    print('=== 文件级 md5 ===')
    for pkg in CHAIN:
        p = os.path.join(ROOT, 'ops', 'radius', pkg)
        row = [pkg]
        for rel in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                    'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
            fp = os.path.join(p, rel)
            b = io.open(fp, 'rb').read() if os.path.isfile(fp) else b''
            row.append('%s:%s' % (rel.split('/')[-1][:12], hashlib.md5(b).hexdigest()[:8]))
        print('  ' + '  '.join(row))

    for a, b in zip(CHAIN, CHAIN[1:]):
        pa = os.path.join(ROOT, 'ops', 'radius', a, 'op_kernel', 'radius.cpp')
        pb = os.path.join(ROOT, 'ops', 'radius', b, 'op_kernel', 'radius.cpp')
        la, lb = read(pa), read(pb)
        agg = hunk_report(pa, pb, la, lb)
        print('\n=== %s -> %s   %d -> %d 行 ===' % (a, b, len(la), len(lb)))
        tot = 0
        for nm, (dl, dr) in sorted(agg.items(), key=lambda kv: -(kv[1][0] + kv[1][1])):
            tot += dl + dr
            print('   %-34s -%-5d +%-5d' % (nm[:34], dl, dr))
        print('   合计改动行 %d' % tot)
    return 0


if __name__ == '__main__':
    sys.exit(main())
