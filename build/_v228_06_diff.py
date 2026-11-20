# -*- coding: utf-8 -*-
"""[v228] 差异最小化取证：numstat + unified=0 全文 + 8 文件 md5 表。

    只读（git diff --no-index 不写仓库），产出：
      build/_v228_06_numstat.log
      build/_v228_06_diff_u0.txt
      build/_v228_07_md5.log
"""
import hashlib
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'ops/radius/v218-wrapscan'
VDIR = 'ops/radius/v228-ycand'
FILES = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def git(*args):
    p = subprocess.run(['git', '--no-pager'] + list(args), cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p


def main():
    buf = []
    p = git('diff', '--no-index', '--numstat',
            BASE + '/op_kernel/radius.cpp', VDIR + '/op_kernel/radius.cpp')
    num = (p.stdout or '').strip()
    buf.append('$ git --no-pager diff --no-index --numstat %s/op_kernel/radius.cpp '
               '%s/op_kernel/radius.cpp' % (BASE, VDIR))
    buf.append(num)
    buf.append('(numstat 三列 = 新增行 / 删除行 / 路径；git diff --no-index 有差异时 exit=1，正常)')
    buf.append('git exit = %d' % p.returncode)
    if p.stderr.strip():
        buf.append('[stderr] ' + p.stderr.strip())
    a, d = (num.split('\t')[:2] if num else ('-', '-'))
    buf.append('新增 %s 行，删除 %s 行，净 +%d 行'
               % (a, d, (int(a) if a.isdigit() else 0) - (int(d) if d.isdigit() else 0)))
    text = '\n'.join(buf) + '\n'
    io.open(os.path.join(ROOT, 'build', '_v228_06_numstat.log'), 'w',
            encoding='utf-8', newline='\n').write(text)
    print(text, end='')

    p = git('diff', '--no-index', '--unified=0',
            BASE + '/op_kernel/radius.cpp', VDIR + '/op_kernel/radius.cpp')
    u0 = p.stdout or ''
    head = ('$ git --no-pager diff --no-index --unified=0 %s/op_kernel/radius.cpp '
            '%s/op_kernel/radius.cpp\n' % (BASE, VDIR))
    body = head + u0 + '\n[git exit] %d（有差异 ⇒ 1）\n' % p.returncode
    hunks = [ln for ln in u0.splitlines() if ln.startswith('@@')]
    body += '\n[hunk 数] %d\n' % len(hunks)
    for h in hunks:
        body += '  ' + h + '\n'
    assert '\r' not in body
    io.open(os.path.join(ROOT, 'build', '_v228_06_diff_u0.txt'), 'w',
            encoding='utf-8', newline='\n').write(body)
    print('WROTE build/_v228_06_diff_u0.txt  hunks=%d' % len(hunks))

    rows = ['rel\tmd5_v218\tmd5_v228\tbytes_v218\tbytes_v228\tsame']
    all_same = True
    for rel in FILES:
        b = os.path.join(ROOT, BASE, rel)
        v = os.path.join(ROOT, VDIR, rel)
        mb, mv = md5(b), md5(v)
        nb, nv = os.path.getsize(b), os.path.getsize(v)
        same = (mb == mv and nb == nv)
        all_same = all_same and same
        rows.append('%s\t%s\t%s\t%d\t%d\t%s' % (rel, mb, mv, nb, nv, same))
    rows.append('')
    rows.append('全部 8 个上传文件里，只有 op_kernel/radius.cpp 变化：%s'
                % ('是' if not all_same else '否（一个都没变？！）'))
    rows.append('8 文件合计字节：v218 = %d，v228 = %d（编译面 < 390 KB）'
                % (sum(os.path.getsize(os.path.join(ROOT, BASE, r)) for r in FILES),
                   sum(os.path.getsize(os.path.join(ROOT, VDIR, r)) for r in FILES)))
    rows.append('NOTES.md（不在上传集）：v218 = %d B；v228 = %d B'
                % (os.path.getsize(os.path.join(ROOT, BASE, 'NOTES.md')),
                   os.path.getsize(os.path.join(ROOT, VDIR, 'NOTES.md'))
                   if os.path.exists(os.path.join(ROOT, VDIR, 'NOTES.md')) else -1))
    text = '\n'.join(rows) + '\n'
    io.open(os.path.join(ROOT, 'build', '_v228_07_md5.log'), 'w',
            encoding='utf-8', newline='\n').write(text)
    print(text, end='')


if __name__ == '__main__':
    main()
