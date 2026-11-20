# -*- coding: utf-8 -*-
"""`opinv.py` 的可复核版：**剥注释**后按函数统计"真机敏感 API"的调用次数。

为什么需要第二个版本：`opinv.py` 是全文计数，**注释里的 API 名也会被数进去**
（本仓的注释大量引用 `CompareScalar`/`GatherMask`/`Gather` 等名字），
所以"某函数里 `CMPMODE::GT` = 0"这种断言必须**先剥注释**再数，否则会数出假阳性。

用法：
    python -B build/research/2dtile/opinv2.py v342-densenb2048 RadiusGridScan
    python -B build/research/2dtile/opinv2.py v346-gridfp16 RadiusGridScanHalf RadiusGridScan
    python -B build/research/2dtile/opinv2.py v348-densefp16nb2048   # 不给函数名 ⇒ 列全部 `__aicore__ inline` 函数

口径：
  * 只删 `//` 行尾注释；**不删 `/* */`**（本仓 kernel 不用块注释，若将来用了这里要改并写明）。
  * 函数边界 = `__aicore__ inline <type> <name>(` 起到该层大括号配平结束（不是靠 `return true;` 猜）。
  * `CreateVecIndex(ixs` 单独计，因为"索引张量是 int32"这条法则只对该形态成立。
  * `unsigned` 单独计：AICore 里出现 `unsigned` 就是可疑（第 146 炮的教训），`uint32_t` 合法但要看用途。
"""
import io
import os
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
FAMS = ['CreateVecIndex(', 'GatherMask(', 'Gather(', 'CompareScalar(', 'CMPMODE::GT',
        'Muls(', 'Adds(', 'Maxs(', 'Mins(', 'Mul(', 'Add(', 'Cast(', 'DataCopyPad(', 'DataCopy(',
        'Duplicate(', 'SetValue(', 'GetValue(', 'ReinterpretCast']


def strip_comments(text):
    out = []
    for line in text.split('\n'):
        k = line.find('//')
        out.append(line if k < 0 else line[:k])
    return '\n'.join(out)


def find_functions(code):
    """返回 [(name, start_idx, end_idx)]，按 `__aicore__ inline ... name(...)  {` 找，再做大括号配平。"""
    res = []
    for m in re.finditer(r'__aicore__\s+inline\s+[\w:<>&*\s]+?\b(\w+)\s*\(', code):
        name = m.group(1)
        j = code.find('{', m.end())
        if j < 0:
            continue
        depth = 0
        k = j
        while k < len(code):
            c = code[k]
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    break
            k += 1
        res.append((name, m.start(), k + 1))
    return res


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    pkg = argv[1]
    path = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    raw = io.open(path, encoding='utf-8', newline='').read()
    code = strip_comments(raw)
    fns = find_functions(code)
    want = argv[2:]
    print('# %s  %d B  code %d B  (%d functions)' % (pkg, len(raw.encode('utf-8')),
                                                      len(code.encode('utf-8')), len(fns)))
    for name, i, j in fns:
        if want and name not in want:
            continue
        body = code[i:j]
        line0 = code[:i].count('\n') + 1
        line1 = code[:j].count('\n') + 1
        hits = []
        for f in FAMS:
            c = body.count(f)
            if c:
                hits.append('%s=%d' % (f.rstrip('('), c))
        extra = 'CreateVecIndex(ixs,int32)=%d' % body.count('CreateVecIndex(ixs, (int32_t')
        print('  %-22s L%-5d..L%-5d %4d lines | %s %s' % (name, line0, line1,
                                                          body.count('\n') + 1,
                                                          ' '.join(hits), extra))
    # 全文口径的可疑项（剥注释后）
    for tok in ('unsigned ', 'ReinterpretCast', 'CMPMODE::GT', 'CMPMODE::GE', 'CMPMODE::NE'):
        print('  [file] %-16s %d' % (tok.strip(), code.count(tok)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
