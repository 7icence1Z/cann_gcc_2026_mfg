# -*- coding: utf-8 -*-
"""证明"注释修复"这一改动**只动注释**：把两份源的注释全部剥掉后逐字节比较。"""
import io
import re
import hashlib

A = 'build/v1943_bd8/_kernel_before_commentfix.cpp'
B = 'ops/radius/v1943-us4-bd8/op_kernel/radius.cpp'


def strip(src):
    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':                      # 字符串字面量原样保留
            j = i + 1
            while j < n:
                if src[j] == '\\':
                    j += 2
                    continue
                if src[j] == '"':
                    break
                j += 1
            out.append(src[i:j + 1])
            i = j + 1
        elif c == '/' and i + 1 < n and src[i + 1] == '/':
            while i < n and src[i] != '\n':
                i += 1
        elif c == '/' and i + 1 < n and src[i + 1] == '*':
            j = src.find('*/', i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    txt = ''.join(out)
    txt = re.sub(r'[ \t]+', ' ', txt)
    return '\n'.join(l.strip() for l in txt.split('\n') if l.strip())


a = io.open(A, encoding='utf-8', newline='').read()
b = io.open(B, encoding='utf-8', newline='').read()
sa, sb = strip(a), strip(b)
print('raw   md5: %s  vs %s' % (hashlib.md5(a.encode()).hexdigest().upper(),
                                hashlib.md5(b.encode()).hexdigest().upper()))
print('code  md5: %s  vs %s' % (hashlib.md5(sa.encode()).hexdigest().upper(),
                                hashlib.md5(sb.encode()).hexdigest().upper()))
print('CODE IDENTICAL:', sa == sb, ' len', len(sa), len(sb))
