# -*- coding: utf-8 -*-
# [v2605] 把 v2597-c3vec 的「c3 命中行整行向量写回」代码块搬到 v2596-us4fast 的 kernel 上。
#   为什么用这种搬法：两个包同父（v2571-yub），v2596 已含 P1+P2、v2597 已含 c3vec。
#   以 v2596 为底，只把 v2597 的**代码** hunk 打过去；纯注释 hunk 一律跳过（v2596 的注释更瘦，
#   跳过它们等于顺手保住「4 文件 < 386 000 B」的红线）。
import difflib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
A = os.path.join(ROOT, 'ops', 'radius', 'v2596-us4fast', 'op_kernel', 'radius.cpp')
B = os.path.join(ROOT, 'ops', 'radius', 'v2597-c3vec', 'op_kernel', 'radius.cpp')

# 已人工核过：这些 hunk 带真实代码（编号 = SequenceMatcher 顺序，0 起）
APPLY = {1, 3, 5, 9, 11, 13, 17, 19, 21, 23, 25, 27, 29, 31, 33, 35, 37}
# 这些 hunk 是 **v2596 自己的 P1/P2**（v2597 里没有）：必须保留 v2596 一侧，不许被 v2597 覆盖。
#   57  = P2（`PipeBarrier<PIPE_ALL>` → `SetFlag/WaitFlag<S_V>`）
#   209/211/213/217/219/221 = P1（删旧薄路径、加预判表快路、w3 取元字）
KEEP_2596 = {57, 209, 211, 213, 217, 219, 221}


def isc(s):
    t = s.strip()
    return (t.startswith('//')) or (t == '')


def main():
    a = io.open(A, newline='').read().split('\n')
    b = io.open(B, newline='').read().split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = []
    applied = []
    skipped_code = []
    kept = []
    for n, (tag, i1, i2, j1, j2) in enumerate(sm.get_opcodes()):
        if tag == 'equal':
            out.extend(a[i1:i2])
            continue
        codedel = [x for x in a[i1:i2] if not isc(x)]
        codeins = [x for x in b[j1:j2] if not isc(x)]
        if n in KEEP_2596:
            out.extend(a[i1:i2])
            kept.append((n, tag, i1 + 1, i2, len(codedel), len(codeins)))
            continue
        if n in APPLY:
            out.extend(b[j1:j2])
            applied.append((n, tag, i1 + 1, i2, j1 + 1, j2, len(codedel), len(codeins)))
        else:
            if codedel or codeins:
                skipped_code.append((n, tag, i1 + 1, i2, len(codedel), len(codeins)))
            out.extend(a[i1:i2])
    for r in kept:
        print('KEEP(v2596) n=%d %s a[%d:%d] codedel=%d codeins=%d' % r)
    if skipped_code:
        print('FATAL: 跳过了带代码的 hunk: %r' % (skipped_code,))
        return 2
    txt = '\n'.join(out)
    dst = os.path.join(ROOT, 'ops', 'radius', 'v2605-us4-break5', 'op_kernel', 'radius.cpp')
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('applied hunks: %d' % len(applied))
    for r in applied:
        print('   n=%d %s a[%d:%d] b[%d:%d] codedel=%d codeins=%d' % r)
    print('wrote %s  bytes=%d  lines=%d  CR=%d' % (dst, os.path.getsize(dst), len(out), txt.count('\r')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
