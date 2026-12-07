# -*- coding: utf-8 -*-
"""v1931 诊断脚本：把两个变体包的 op_kernel/radius.cpp 逐行 diff，并把差异归到函数块。

只读。不写任何既有文件。
输出：每个"定义块"（template/struct/constexpr/function）的差异行数 + 具体 hunk 预览。
用法：python -X utf8 -B build/v1931_c3hidden/diff_blocks.py <A包名> <B包名> [--ctx N] [--full]
"""
import sys, os, difflib, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DEF_RE = re.compile(
    r'^(template\s*<|template<|__aicore__\s+inline|struct\s+\w|class\s+\w|constexpr\s|'
    r'#ifdef|#ifndef|#endif|#define|//\s*=+)'
)


def read_lines(pkg, fname='op_kernel/radius.cpp'):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, fname)
    with open(p, 'rb') as f:
        b = f.read()
    crlf = b.count(b'\r\n')
    txt = b.decode('utf-8')
    return txt.split('\n'), crlf, p


def blocks(lines):
    """返回 [(start_idx, end_idx, first_line)] —— 以 DEF_RE 行作为块起点。"""
    starts = [i for i, ln in enumerate(lines) if DEF_RE.match(ln)]
    out = []
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(lines)
        out.append((s, e, lines[s].strip()))
    return out


def owner_of(lines, idx, bl):
    lo, hi = 0, len(bl) - 1
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if bl[mid][0] <= idx:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best is None:
        return '<head>'
    s, e, _ = bl[best]
    # 用块第一行 + 块内第一个含 '(' 的行做标签
    label = lines[s].strip()
    for i in range(s, min(e, s + 4)):
        if '(' in lines[i] and not lines[i].strip().startswith('//'):
            label = lines[i].strip()
            break
    return label[:110]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    pkgA, pkgB = sys.argv[1], sys.argv[2]
    ctx = 3
    full = False
    for i, a in enumerate(sys.argv):
        if a == '--ctx':
            ctx = int(sys.argv[i + 1])
        if a == '--full':
            full = True
    la, crlfa, pa = read_lines(pkgA)
    lb, crlfb, pb = read_lines(pkgB)
    print('A = %s  (%d lines, %d B, \\r\\n=%d)' % (pkgA, len(la), os.path.getsize(pa), crlfa))
    print('B = %s  (%d lines, %d B, \\r\\n=%d)' % (pkgB, len(lb), os.path.getsize(pb), crlfb))
    blA = blocks(la)
    blB = blocks(lb)
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    per = {}
    tot = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        d = max(i2 - i1, j2 - j1)
        tot += d
        key = owner_of(la, i1, blA) if i1 < len(la) else '<tail>'
        per.setdefault(key, [0, 0, 0])
        per[key][0] += d
        per[key][1] += 1
        per[key][2] = max(per[key][2], d)
    print('\n=== 差异按定义块汇总（A 侧行号归属；d=差异行数, hunks=块数, max=单块最大）===')
    for k, v in sorted(per.items(), key=lambda kv: -kv[1][0]):
        print('  d=%5d hunks=%3d max=%4d  %s' % (v[0], v[1], v[2], k))
    print('  ---- 总差异行 %d / A=%d 行 / B=%d 行' % (tot, len(la), len(lb)))
    print('\n=== 逐 hunk（unified，ctx=%d）===' % ctx)
    n = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        n += 1
        if not full and n > 400:
            print('  ... 省略剩余 hunk')
            break
        print('\n--- hunk %d [%s] A L%d-%d -> B L%d-%d | %s' %
              (n, tag, i1 + 1, i2, j1 + 1, j2, owner_of(la, i1, blA) if i1 < len(la) else '<tail>'))
        lo = max(0, i1 - ctx)
        for i in range(lo, i1):
            print('  A%6d| %s' % (i + 1, la[i]))
        for i in range(i1, i2):
            print('  A%6d- %s' % (i + 1, la[i]))
        for j in range(j1, j2):
            print('  B%6d+ %s' % (j + 1, lb[j]))
        hi = min(len(la), i2 + ctx)
        for i in range(i2, hi):
            print('  A%6d| %s' % (i + 1, la[i]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
