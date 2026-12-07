# -*- coding: utf-8 -*-
"""prune664: 造 v664-erasenote —— 只删注释与空行（不碰任何代码 token）。

用法: python -B build\prune664_make.py
"""
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v648-finegate')
DST = os.path.join(ROOT, 'ops', 'radius', 'v664-erasenote')

# tools/radius_hostsim.py L43-44 按这两行逐字切片；删掉它本地门禁直接失效
KEEP_MARKS = ('[CORE-BEGIN]', '[CORE-END]')


def strip_line_comment(line):
    """删掉本行的 // 注释（字符串/字符字面量内的 // 保留）。返回 (新行, 删掉的字符数)。"""
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == '/' and i + 1 < n and line[i + 1] == '/':
            return line[:i], n - i
        if c == '"' or c == "'":
            q = c
            i += 1
            while i < n:
                if line[i] == '\\':
                    i += 2
                    continue
                if line[i] == q:
                    i += 1
                    break
                i += 1
            continue
        i += 1
    return line, 0


def pass1(text):
    out = []
    removed = 0
    for l in text.split('\n'):
        if any(m in l for m in KEEP_MARKS):
            out.append(l)                      # 标记行整行原样保留
            continue
        nl, r = strip_line_comment(l)
        removed += r
        out.append(nl.rstrip())
    return '\n'.join(out), removed


def pass2(text):
    lines = text.split('\n')
    keep = [l for l in lines if l.strip() != '' or any(m in l for m in KEEP_MARKS)]
    return '\n'.join(keep) + ('\n' if text.endswith('\n') else ''), len(lines) - len(keep)


def token_stream(text):
    t, _ = pass1(text)
    return ''.join(ch for ch in t if not ch.isspace())


def main():
    src = os.path.join(BASE, 'op_kernel', 'radius.cpp')
    raw = open(src, 'rb').read()
    text = raw.decode('utf-8')
    if '\r\n' in text:
        sys.exit('baseline has CRLF?!')
    t1, nocomment = pass1(text)
    if '/*' in t1:
        # 全文件唯一的 `/*` 在 L707 的 `//` 注释里（`ops/radius/*`）；如果剥完还有，说明真有块注释
        sys.exit('block comment survived pass1 -- 本脚本不处理')
    t2, ndrop = pass2(t1)

    a = token_stream(text)
    b = token_stream(t2)
    print('token stream identical:', a == b, len(a), len(b))
    if a != b:
        for k in range(min(len(a), len(b))):
            if a[k] != b[k]:
                print('divergence at', k)
                print(repr(a[k - 80:k + 80]))
                print(repr(b[k - 80:k + 80]))
                break
        sys.exit('TOKEN STREAM DIFFERS -- abort')

    print('baseline bytes %d -> %d (delta %d)' % (
        len(raw), len(t2.encode('utf-8')), len(t2.encode('utf-8')) - len(raw)))
    print('baseline lines %d -> %d' % (text.count('\n'), t2.count('\n')))
    print('comment chars removed %d, empty lines dropped %d' % (nocomment, ndrop))

    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    out = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with open(out, 'wb') as f:
        f.write(t2.encode('utf-8'))
    os.remove(os.path.join(DST, 'NOTES.md'))
    print('wrote', out)


main()
