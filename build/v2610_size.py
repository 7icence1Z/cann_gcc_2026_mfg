# -*- coding: utf-8 -*-
# [v2610-us4-launch] 四文件字节预算整形（`build/v2605/shrink.py` 的同构版本，只换包名/归档路径）。
#   只删**整行 `//` 注释**（语法上恒安全），不碰任何代码行。
#   受保护不删：① 本仓机制标签行 `[v2xxx]`；② 段标题 `// ===== ...`。
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2610-us4-launch')
FILES = [
    os.path.join(PKG, 'op_kernel', 'radius.cpp'),
    os.path.join(PKG, 'op_host', 'radius.cpp'),
    os.path.join(PKG, 'op_kernel', 'radius_tiling.h'),
    os.path.join(PKG, 'op_kernel', 'tiling_key_radius.h'),
]
LIMIT = 386000
TARGET = 384400      # 留 ~1.6 KB 余量（与 v2605 同口径）
PROT = re.compile(r'\[v2[0-9]{3}')


def is_comment(s):
    return s.strip().startswith('//')


def head7(s):
    t = s.strip()
    return t.startswith('//') and '=====' in t


def main():
    data = []
    total = 0
    for p in FILES:
        if not os.path.exists(p):
            print('MISSING %s' % p)
            return 2
        txt = io.open(p, encoding='utf-8', newline='').read()
        if '\r' in txt:
            print('FATAL: %s 含 CR' % p)
            return 2
        data.append([p, txt.split('\n')])
        total += os.path.getsize(p)
    print('TOTAL = %d   need to cut >= %d  (target %d)' % (total, total - LIMIT + 1, TARGET))
    need = total - TARGET
    if need <= 0:
        print('already under target')
        return 0

    cand = []
    for fi, (p, lines) in enumerate(data):
        for li, s in enumerate(lines):
            if not is_comment(s) or PROT.search(s) or head7(s):
                continue
            cand.append((len(s.encode('utf-8')) + 1, fi, li, s))
    cand.sort(key=lambda t: -t[0])
    cut, picked = 0, []
    for n, fi, li, s in cand:
        if cut >= need:
            break
        picked.append((fi, li, s, n))
        cut += n
    print('候选 %d 行，选删 %d 行，回收 %d B' % (len(cand), len(picked), cut))

    drop = {}
    for fi, li, s, n in picked:
        drop.setdefault(fi, set()).add(li)
    arch = []
    for fi, (p, lines) in enumerate(data):
        if fi not in drop:
            continue
        arch.append('===== %s =====' % os.path.relpath(p, ROOT))
        keep = []
        for li, s in enumerate(lines):
            if li in drop[fi]:
                arch.append('%6d| %s' % (li + 1, s))
            else:
                keep.append(s)
        data[fi][1] = keep

    out = os.path.join(ROOT, 'build', 'v2610', 'trimmed_comments.txt')
    if not os.path.isdir(os.path.dirname(out)):
        os.makedirs(os.path.dirname(out))
    io.open(out, 'w', encoding='utf-8', newline='\n').write('\n'.join(arch) + '\n')

    for fi, (p, lines) in enumerate(data):
        if fi not in drop:
            continue
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines))
    tot = 0
    for p, lines in data:
        tot += len('\n'.join(lines).encode('utf-8'))
    print('NEW TOTAL = %d   (< %d: %s)' % (tot, LIMIT, 'OK' if tot < LIMIT else 'FAIL'))
    for p, lines in data:
        raw = open(p, 'rb').read()
        print('  %-20s %8d  CRLF=%d  BOM=%s' % (os.path.basename(p), len(raw),
                                                raw.count(b'\r\n'), raw[:3] == b'\xef\xbb\xbf'))
    return 0 if tot < LIMIT else 1


if __name__ == '__main__':
    sys.exit(main())
