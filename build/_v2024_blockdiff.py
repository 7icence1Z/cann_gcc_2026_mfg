# -*- coding: utf-8 -*-
"""块级 md5 对拍：v2014(c6=256.105) vs v2024(本包)，以及 v2014 vs v2022/v2020。

把每个文件的顶层块（函数体 / struct / constexpr 段）切成片段，按"块名 + 块首行"配对，
逐块印 md5。目的：证明本包在 **c6 会执行的整条路径** 上与 v2014 逐字节相同
（= 回退到位、其余一处未动），并把仍然不同的块逐条列出来供人工判可达性。
"""
import difflib
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYWORDS = {'if', 'for', 'while', 'switch', 'return', 'else', 'do', 'case', 'sizeof',
            'static_assert'}
TOP = re.compile(r'^(struct|class|namespace|constexpr|static constexpr|#define)\b')


def read(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')


def blocks(lines):
    """返回 [(name, start, end)]：顶层块 = 顶格定义行到下一处顶格定义行/大括号配平处。"""
    starts = []
    for i, l in enumerate(lines):
        if not l or l[0] in ' \t' or l.lstrip().startswith('//'):
            continue
        s = l.rstrip()
        if s.startswith('template') or s.startswith('#') or s.startswith('//'):
            continue
        m = TOP.match(l)
        if m:
            nm = re.search(r'(?:struct|class|namespace|constexpr|static constexpr|#define)\s+'
                           r'(?:[\w:<>]+\s+)*?(\w+)', s)
            starts.append((i, 'top:' + (nm.group(1) if nm else s[:30])))
            continue
        if s.endswith('(') or s.endswith(',') or s.endswith('{') or s.endswith(')'):
            m = re.search(r'([A-Za-z_]\w*)\s*\(', s)
            if m and m.group(1) not in KEYWORDS:
                starts.append((i, 'fn:' + m.group(1)))
    out = []
    for k, (i, nm) in enumerate(starts):
        j = starts[k + 1][0] - 1 if k + 1 < len(starts) else len(lines) - 1
        out.append((nm, i, j))
    return out


def md5(ls):
    return hashlib.md5('\n'.join(ls).encode('utf-8')).hexdigest()[:10]


def compare(pa, pb, na, nb, verbose_diff=False):
    a, b = read(pa), read(pb)
    ba, bb = blocks(a), blocks(b)
    print('== %s  vs  %s ==' % (na, nb))
    print('   %s: %d 行 / %d 块     %s: %d 行 / %d 块'
          % (na, len(a), len(ba), nb, len(b), len(bb)))
    mb = {}
    for nm, i, j in bb:
        mb.setdefault(nm, []).append((i, j))
    same, diff = [], []
    for nm, i, j in ba:
        cand = mb.get(nm)
        hit = None
        if cand:
            for (k, l) in cand:
                if md5(a[i:j + 1]) == md5(b[k:l + 1]):
                    hit = (k, l)
                    break
        if hit:
            same.append(nm)
        else:
            diff.append((nm, i, j, (cand[0] if cand else None)))
    print('   逐字节相同块（%d）：%s' % (len(same), ', '.join(same)))
    print('   不同块（%d）：' % len(diff))
    for nm, i, j, c in diff:
        print('     %-28s %s L%-5d-%-5d (%d 行)' % (nm, na.split('-')[0], i + 1, j + 1, j - i + 1))
        if verbose_diff:
            if c is None:
                print('        → 新版无同名块')
                continue
            k, l = c
            d = list(difflib.unified_diff(a[i:j + 1], b[k:l + 1], '%s[%s]' % (na, nm),
                                          '%s[%s]' % (nb, nm), n=1, lineterm=''))
            for l2 in d[:60]:
                print('        ' + l2[:150])
            if len(d) > 60:
                print('        ... 省略 %d 行' % (len(d) - 60))
    return 0


def main():
    P = lambda pkg, f='op_kernel/radius.cpp': os.path.join(ROOT, 'ops', 'radius', pkg, f)
    compare(P('v2014-c3q40-il8'), P('v2024-c2direct-clean'), 'v2014-c3q40-il8',
            'v2024-c2direct-clean')
    print()
    compare(P('v2014-c3q40-il8'), P('v2022-c2direct'), 'v2014-c3q40-il8', 'v2022-c2direct')
    for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
        x = io.open(P('v2014-c3q40-il8', rel), 'rb').read()
        y = io.open(P('v2024-c2direct-clean', rel), 'rb').read()
        print('   %-28s v2014 %s  v2024 %s  %s'
              % (rel, hashlib.md5(x).hexdigest()[:10], hashlib.md5(y).hexdigest()[:10],
                 'SAME' if x == y else 'DIFF'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
