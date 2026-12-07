#!/usr/bin/env python3
"""Compare two C++ sources ignoring comments/blank lines.

usage: _codediff.py A.cpp B.cpp [--dump N]
Prints unified-ish diff of comment-stripped, inline-whitespace-normalized lines.
"""
import sys
import difflib


def strip(path):
    out = []
    with open(path, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    # remove /* */ block comments (not present in these files, but be safe)
    while '/*' in text:
        i = text.index('/*')
        j = text.find('*/', i + 2)
        if j < 0:
            break
        text = text[:i] + ' ' * (j + 2 - i) + text[j + 2:]
    lines = text.split('\n')
    for ln in lines:
        # strip line comment: naive but these files have no '//' inside string literals
        k = ln.find('//')
        if k >= 0:
            ln = ln[:k]
        s = ' '.join(ln.split())
        if s:
            out.append(s)
    return out


a = strip(sys.argv[1])
b = strip(sys.argv[2])
print(f"A code lines: {len(a)}  B code lines: {len(b)}")
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    n += 1
    print(f"--- {tag} A[{i1}:{i2}] B[{j1}:{j2}]")
    for line in a[i1:i2]:
        print(f"-  {line}")
    for line in b[j1:j2]:
        print(f"+  {line}")
print(f"opcode blocks: {n}")
