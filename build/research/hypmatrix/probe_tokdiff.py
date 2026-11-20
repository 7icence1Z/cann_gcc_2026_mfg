# -*- coding: utf-8 -*-
"""临时探针：把 v325 与 v327（去掉 VEC 段）做 token 级对拍，
证明 v327 的标量路径就是 v325 的标量路径（只差注释）。"""
import io
import os
import re
import difflib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
A = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
B = os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'radius.cpp')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tokdiff_v325_v327.txt')

DQ = chr(34)
SQ = chr(39)
NL = chr(10)


def strip_comments(s):
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == DQ or c == SQ:
            q = c
            j = i + 1
            while j < n and s[j] != q:
                if s[j] == chr(92):
                    j += 1
                j += 1
            out.append(s[i:j + 1])
            i = j + 1
        elif c == '/' and i + 1 < n and s[i + 1] == '/':
            while i < n and s[i] != NL:
                i += 1
        elif c == '/' and i + 1 < n and s[i + 1] == '*':
            j = s.find('*/', i + 2)
            i = (j + 2) if j >= 0 else n
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def norm(p, drop_vec=False):
    s = io.open(p, 'r', encoding='utf-8', newline='').read().replace(chr(13), '')
    if drop_vec:
        keep = []
        depth = 0
        for L in s.split(NL):
            t = L.strip()
            if t.startswith('#ifdef RADIUS_HAVE_VEC'):
                depth += 1
                continue
            if depth > 0 and t.startswith('#endif'):
                depth -= 1
                continue
            if depth == 0:
                keep.append(L)
        s = NL.join(keep)
    s = strip_comments(s)
    toks = re.findall(r'[A-Za-z_][A-Za-z_0-9]*|[0-9][0-9A-Fa-fxX.]*|.', s)
    return [t for t in toks if t.strip()]


def main():
    a = norm(A)
    b = norm(B, drop_vec=True)
    d = list(difflib.unified_diff(a, b, 'v325', 'v327_minus_vec', lineterm='', n=8))
    io.open(OUT, 'w', encoding='utf-8', newline=NL).write(NL.join(d))
    print('tokens v325=%d v327_minus_vec=%d diff_lines=%d' % (len(a), len(b), len(d)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
