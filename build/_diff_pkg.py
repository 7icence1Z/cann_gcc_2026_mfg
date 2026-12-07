# -*- coding: utf-8 -*-
"""打印 v879-vecpartial 相对血统包只新增/删除的行（用于人工逐条核守卫）。"""
import difflib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main(pkg, parent='v870-slim-mech'):
    a = (ROOT / 'ops/radius' / parent / 'op_kernel/radius.cpp').read_text(
        encoding='utf-8', errors='replace').split('\n')
    b = (ROOT / 'ops/radius' / pkg / 'op_kernel/radius.cpp').read_text(
        encoding='utf-8', errors='replace').split('\n')
    add = dele = 0
    for line in difflib.unified_diff(a, b, lineterm='', n=2):
        if line.startswith('+++') or line.startswith('---'):
            continue
        if line.startswith('+'):
            add += 1
            print('+ ' + line[1:].rstrip()[:150])
        elif line.startswith('-'):
            dele += 1
            print('- ' + line[1:].rstrip()[:150])
        elif line.startswith('@@'):
            print('\n' + line)
    print(f'\n== 新增 {add} 行 / 删除 {dele} 行 ==')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'v870-slim-mech')
