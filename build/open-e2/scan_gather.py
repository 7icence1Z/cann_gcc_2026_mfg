# -*- coding: utf-8 -*-
"""扫全仓所有 Gather( 调用点，按实参个数聚类，回答"有没有 5 参以上/带 srcRepStride 的重载"。
只读。运行：python -B build\\open-e2\\scan_gather.py
"""
import os, re, sys

ROOTS = ['ops', 'refs', 'docs', 'handoff', 'data', 'tools', 'build']
EXTS = ('.cpp', '.h', '.hpp', '.md', '.cc', '.cxx')
SKIP_DIR = ('.git',)

def split_args(s):
    out, depth, cur = [], 0, []
    for ch in s:
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(''.join(cur).strip()); cur = []
        else:
            cur.append(ch)
    if ''.join(cur).strip():
        out.append(''.join(cur).strip())
    return out

def calls(text):
    for m in re.finditer(r'(?<![A-Za-z0-9_])Gather\s*\(', text):
        i = m.end() - 1
        depth = 0
        for j in range(i, min(len(text), i + 4000)):
            c = text[j]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    yield j, text[i + 1:j]
                    break

rows = []
for root in ROOTS:
    if not os.path.isdir(root):
        continue
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIR]
        for fn in fns:
            if not fn.endswith(EXTS):
                continue
            p = os.path.join(dp, fn)
            if os.path.getsize(p) > 3_000_000:
                continue
            try:
                t = open(p, encoding='utf-8', errors='replace').read()
            except OSError:
                continue
            if 'Gather(' not in t:
                continue
            for off, argstr in calls(t):
                line = t.count('\n', 0, off) + 1
                args = split_args(argstr)
                # 去掉纯注释里的伪调用
                ln = t.splitlines()[line - 1]
                rows.append((len(args), p.replace('\\', '/'), line, ln.strip()[:150], [a[:40] for a in args]))

rows.sort()
print("== 全仓 Gather( 调用点：%d 处 ==" % len(rows))
from collections import Counter
print("实参个数分布:", dict(sorted(Counter(r[0] for r in rows).items())))

seen = set()
print("\n== 按实参个数列（每个文件给第一条样本）==")
for n, p, line, src, args in rows:
    key = (n, p)
    if key in seen:
        continue
    seen.add(key)
    print("\n[%d 参] %s:%d" % (n, p, line))
    print("   src : %s" % src)
    for k, a in enumerate(args):
        print("   arg%d: %s" % (k + 1, a))

print("\n== 5 参以上的全部出现位置 ==")
big = [r for r in rows if r[0] >= 5]
if not big:
    print("  （无）")
for n, p, line, src, args in big:
    print("  [%d] %s:%d  %s" % (n, p, line, src))
