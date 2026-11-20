# -*- coding: utf-8 -*-
"""静态等价核验：v379-slim 相对 v373-ntab，**probe 语义链**是否逐字相同。

要回答 lead 的问题「它删的东西里有没有 probe 相关」。方法：把两侧的
  (a) `RadiusGridScan` 全文、(b) `RadiusGridScan<DD` 调用点那一行（probe 实参就在这行）、
  (c) 空槽写端、(d) `args_.probe` 下发、(e) `v313` 三区探针开关
各自抽出来做逐字比对 + 哈希。
"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'


def load(pkg):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    return io.open(p, encoding='utf-8', errors='replace').read().split('\n')


def grab(L, sp, ep):
    i = None
    for k in range(len(L)):
        if re.search(sp, L[k]):
            i = k
            break
    if i is None:
        return None
    for k in range(i + 1, len(L)):
        if re.search(ep, L[k]):
            return L[i:k]
    return L[i:]


def norm(txt):
    return [l.strip() for l in txt if l.strip() and not l.strip().startswith('//')]


def h(txt):
    return hashlib.md5('\n'.join(norm(txt)).encode('utf-8')).hexdigest().upper()[:12]


def main():
    A = load('v373-ntab')
    B = load('v379-slim')
    print('%-36s %12s %12s %s' % ('region', 'v373', 'v379', 'verdict'))

    regs = [
        ('RadiusGridScan 全文', r'^\s*(template|__aicore__).*RadiusGridScan',
         r'^// =====|^template .*RadiusVecGate|^// \[v332\]'),
        ('空槽填充 (-1,-1) 写端', r'RadiusPut\(o0, o1, slot \+ c', r'^\s*\}\s*$'),
        ('a.probe 赋值（host 下发）', r'args_\.probe\s*=', r';'),
        ('v313 三区探针开关', r'const bool v313', r';'),
    ]
    for lab, sp, ep in regs:
        ta, tb = grab(A, sp, ep), grab(B, sp, ep)
        if ta is None or tb is None:
            print('%-36s %12s %12s  MISSING' % (lab, ta is not None, tb is not None))
            continue
        same = norm(ta) == norm(tb)
        print('%-36s %12s %12s  %s' % (lab, h(ta), h(tb), 'IDENTICAL' if same else '*** DIFF ***'))

    # 调用点：逐字比对含 `RadiusGridScan<DD` 的那一行（两包各一行，probe 实参在这行）
    la = [l.strip() for l in A if 'RadiusGridScan<DD' in l]
    lb = [l.strip() for l in B if 'RadiusGridScan<DD' in l]
    print('%-36s %12s %12s  %s'
          % ('调用点行（a.probe 实参在这行）', h(la), h(lb), 'IDENTICAL' if la == lb else '*** DIFF ***'))
    for l in la:
        print('     v373: %s' % l[:130])
    for l in lb:
        print('     v379: %s' % l[:130])

    print('\n---- probe 相关行（全部 / 非注释代码）----')
    for nm, L in (('v373-ntab', A), ('v379-slim', B)):
        hits = [l for l in L if 'probe' in l]
        code = [l for l in hits if not l.strip().startswith('//')]
        print('%-12s 全部 %2d 行，非注释代码 %2d 行' % (nm, len(hits), len(code)))
        for l in code:
            print('     %s' % l.strip()[:120])

    # GridScan 剃掉 #if NRC_GM_PLANE 块之后是否逐字相同
    ta = grab(A, r'^\s*(template|__aicore__).*RadiusGridScan',
              r'^// =====|^template .*RadiusVecGate|^// \[v332\]')
    tb = grab(B, r'^\s*(template|__aicore__).*RadiusGridScan',
              r'^// =====|^template .*RadiusVecGate|^// \[v332\]')
    out, skip = [], 0
    for l in ta:
        s = l.strip()
        if s.startswith('#if NRC_GM_PLANE'):
            skip = 1
            continue
        if skip and s.startswith('#endif'):
            skip = 0
            continue
        if skip:
            continue
        out.append(l)
    na, nb = norm(out), norm(tb)
    d = sum(1 for k in range(max(len(na), len(nb)))
            if (na[k] if k < len(na) else '<none>') != (nb[k] if k < len(nb) else '<none>'))
    print('\nGridScan 剃掉 `#if NRC_GM_PLANE` 块后：A %d 行 / B %d 行，差异 %d 行'
          % (len(na), len(nb), d))


main()
