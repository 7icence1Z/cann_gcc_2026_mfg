# -*- coding: utf-8 -*-
"""[v2130] 只读扫描：v2122 kernel 里 haloG / kAny / kScal / gST 区域的行数与字节数。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = 'D:/cann_gcc_2026_mfg/'
PKGS = ['v2102-c3-csr-unlock', 'v2122-t32-clean-c3c4c5']


def load(pkg):
    p = ROOT + 'ops/radius/' + pkg + '/op_kernel/radius.cpp'
    src = io.open(p, encoding='utf-8', newline='').read()
    return src, src.split('\n')


def block_end(lines, i0):
    depth = 0
    started = False
    for i in range(i0, len(lines)):
        for ch in lines[i]:
            if ch == '{':
                depth += 1
                started = True
            elif ch == '}':
                depth -= 1
                if started and depth == 0:
                    return i
    return None


def report(pkg):
    src, lines = load(pkg)
    print('==== %s  lines=%d bytes=%d %s' % (pkg, len(lines), len(src.encode('utf-8')), 'CRLF=%d' % src.count('\r\n')))
    # 找所有 `if (useHalo)` / `if (haloG)` 块
    tot = 0
    for i, l in enumerate(lines):
        if re.search(r'if \((useHalo|haloG)', l):
            j = block_end(lines, i)
            n = j - i + 1
            nb = len('\n'.join(lines[i:j + 1]).encode('utf-8'))
            tot += nb
            print('  L%-5d-%-5d lines=%-4d bytes=%-6d  %s' % (i + 1, j + 1, n, nb, l.strip()[:78]))
    print('  halo 块合计 bytes=%d' % tot)
    # kScal / gST / 探针 gST 引用
    for pat in (r'\bkScal\b', r'\bgST\b', r'\buseHalo\b', r'\bhaloG\b', r'\bpSH\b', r'\bhtB\b', r'\bHALO_GP\b',
                r'\bgHO\b', r'\bgHC\b'):
        hits = [i + 1 for i, l in enumerate(lines) if re.search(pat, l)]
        print('  %-8s %d 处: %s' % (pat, len(hits), hits[:24]))


for pk in PKGS:
    report(pk)
