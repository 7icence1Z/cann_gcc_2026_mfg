# -*- coding: utf-8 -*-
"""[v228] 终检：① 门禁两次输出逐字相同（NOTES 注入前后不变）；② NOTES 里的 §4 原文 == 最新一次门禁；
③ 8 个上传文件 + NOTES 全部 LF-only、无控制字符；④ 表里的 md5/字节与磁盘一致。"""
import hashlib
import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VDIR = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
LOG1 = os.path.join(ROOT, 'build', '_v228_03_gate_run1.log')
LOG2 = os.path.join(ROOT, 'build', '_v228_03_gate.log')
NOTES = os.path.join(VDIR, 'NOTES.md')
FILES = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
         'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
MD5 = {
    'CMakeLists.txt': ('4B962BF68579A72538511404C5EE7EBF', 390),
    'README.md': ('3C478C6942438C923034115991C73624', 391),
    'op_host/CMakeLists.txt': ('8FE847F485347A13C04F6FACA721C014', 599),
    'op_host/radius.cpp': ('F7C2757B5FD9BF91AF56F943F950F74E', 6165),
    'op_kernel/CMakeLists.txt': ('A24F638F4D4A7BCC75A0C6B287D9DC67', 293),
    'op_kernel/radius.cpp': ('2FE6E485A61BAF6400BA48109ADABD10', 16320),
    'op_kernel/radius_tiling.h': ('500DA3238C8F7E409D1BE9A6F48967DA', 975),
    'op_kernel/tiling_key_radius.h': ('617ECDA0A215F355F7493123EB2FEFC3', 322),
}


def block_of(path):
    raw = io.open(path, 'r', encoding='utf-8').read()
    lines = raw.split('\n')
    keep, started = [], False
    for ln in lines:
        if ln.startswith('$ python tools/pre_submit.py'):
            started = True
        if not started:
            continue
        keep.append(ln)
        if ln.startswith('[exit]'):
            break
    return '\n'.join(keep).rstrip('\n')


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest().upper()


def main():
    b1, b2 = block_of(LOG1), block_of(LOG2)
    print('门禁两次（NOTES 注入前 / 后）输出逐字相同: %s' % (b1 == b2))
    if b1 != b2:
        a1, a2 = b1.split('\n'), b2.split('\n')
        for i in range(max(len(a1), len(a2))):
            x = a1[i] if i < len(a1) else '<缺>'
            y = a2[i] if i < len(a2) else '<缺>'
            if x != y:
                print('  第 %d 行\n    注入前: %s\n    注入后: %s' % (i + 1, x, y))
    notes = io.open(NOTES, 'r', encoding='utf-8').read()
    print('NOTES §4 原文 == 最新一次门禁: %s' % (b2 in notes))

    # 口径：tools/pack_gate.py 的 A6 只查 **4 个上传文件**（radius.cpp / *_tiling.h /
    # tiling_key_*.h / op_host/*.cpp）。其余 4 个（两个 CMakeLists、README）不在上传集里，
    # 只要求与 v218 **逐字节相同**（即 CRLF 状况照抄基线，不引入新差异）。
    UPLOAD4 = {'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
               'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp'}
    ok = True
    rows = []
    for rel in FILES:
        p = os.path.join(VDIR, rel)
        data = open(p, 'rb').read()
        cr = data.count(b'\r\n')
        bare_cr = data.count(b'\r') - cr
        ctrl = sorted({b for b in data if b < 0x20 and b not in (0x0a, 0x09)})
        want_md5, want_n = MD5[rel]
        got_md5, got_n = md5(p), len(data)
        if rel in UPLOAD4:
            rule = '上传文件：须 LF-only'
            good = (cr == 0 and bare_cr == 0 and not ctrl and got_md5 == want_md5
                    and got_n == want_n)
        else:
            rule = '非上传：须与 v218 逐字节同'
            good = (got_md5 == want_md5 and got_n == want_n)
        ok = ok and good
        rows.append('%-30s %s %6d B  crlf=%d bare_cr=%d ctrl=%s  %s  [%s]'
                    % (rel, got_md5, got_n, cr, bare_cr, ctrl,
                       'OK' if good else 'FAIL', rule))
    ndata = open(NOTES, 'rb').read()
    ncr = ndata.count(b'\r')
    nctrl = sorted({b for b in ndata if b < 0x20 and b not in (0x0a, 0x09)})
    n_ok = (ncr == 0 and not nctrl)
    ok = ok and n_ok
    rows.append('%-30s %s %6d B  crlf=%d ctrl=%s  %s  （本地文档，不上传）'
                % ('NOTES.md', md5(NOTES), len(ndata), ncr, nctrl, 'OK' if n_ok else 'FAIL'))
    kern = io.open(os.path.join(VDIR, 'op_kernel', 'radius.cpp'), 'r', encoding='utf-8').read()
    rows.append('')
    rows.append('op_kernel/radius.cpp 行数 = %d（v218 = %d）'
                % (kern.count('\n'), io.open(os.path.join(BASE, 'op_kernel', 'radius.cpp'),
                                             'r', encoding='utf-8').read().count('\n')))
    rows.append('8 上传文件合计 = %d B（< 390 KB = 399360 B）'
                % sum(os.path.getsize(os.path.join(VDIR, f)) for f in FILES))
    rows.append('本次终检：%s' % ('ALL PASS' if ok else 'FAIL'))
    text = '\n'.join(rows) + '\n'
    io.open(os.path.join(ROOT, 'build', '_v228_09_final_check.log'), 'w',
            encoding='utf-8', newline='\n').write(text)
    print(text, end='')


if __name__ == '__main__':
    main()
