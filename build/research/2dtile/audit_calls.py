# -*- coding: utf-8 -*-
"""列出 kernel 里所有向量 API 调用点 + 函数内的 LocalTensor 声明（审 dtype 用）。"""
import io
import re
import sys

API = ('CreateVecIndex', 'GatherMask', 'Gather', 'Adds', 'Muls', 'Add', 'Sub', 'Mul',
       'Duplicate', 'CompareScalar', 'Cast', 'ReinterpretCast', 'DataCopy', 'ReduceMax',
       'WholeReduceMax', 'Mins', 'Maxs')


def dump(path, fn):
    t = io.open(path, encoding='utf-8', newline='').read()
    i = t.index('__aicore__ inline bool %s(' % fn)
    j = t.index('\n    return true;\n}', i)
    body = t[i:j].split('\n')
    base = t[:i].count('\n') + 1
    print('=' * 100)
    print('%s :: %s  (L%d..L%d)' % (path, fn, base, base + len(body) - 1))
    print('-' * 100)
    for k, ln in enumerate(body):
        s = ln.strip()
        if not s:
            continue
        hit = [a for a in API if re.search(r'(?<![A-Za-z_])%s\s*[<(]' % a, s)]
        decl = 'LocalTensor<' in s or 'ReinterpretCast' in s
        if hit or decl:
            print('%5d| %s' % (base + k, s[:150]))


if __name__ == '__main__':
    dump(sys.argv[1], sys.argv[2])
