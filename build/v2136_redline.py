# -*- coding: utf-8 -*-
"""v2136 · 静态红线扫描（父包 vs 本包，逐条计数对比）。

只读，不改任何文件。判据：**新增行里不许出现**任何一条禁用构造；既有的 `noinline` 一个都不许少。
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
PARENT = 'ops/radius/v2125-us4-c8unlock-div32'
PKG = 'ops/radius/v2136-c2-thin-unlock'

# (名字, 正则, 说明)
PAT = [
    ('Muls<int32', r'Muls\s*<\s*int32', 'v365 判题 RE —— 禁'),
    ('Muls<int64', r'Muls\s*<\s*int64', '禁（64 位向量乘无硬件）'),
    ('Duplicate<int64', r'Duplicate\s*<\s*int64', 'L1450 明写不支持'),
    ('CAST_FLOOR', r'CAST_FLOOR', '只允许父包那 1 处注释'),
    ('Select(', r'\bSelect\s*\(', 'mask 选择器在本仓未验证'),
    ('(float)(无符号', r'\(float\)\s*\(\s*(?:[A-Za-z_][A-Za-z0-9_]*\s*\*\s*[A-Za-z_][A-Za-z0-9_]*)\s*\)',
     'AICore 禁 unsigned↔float（L1096 判题实证）'),
    ('PRINTF', r'\bPRINTF\b', '平台禁'),
    ('getenv', r'\bgetenv\b', '平台禁'),
    ('printf(', r'\bprintf\s*\(', '平台禁'),
    ('workspace 非零', r'GetWorkspaceSizes\s*\(\s*1\s*\)\s*\[0\]\s*=\s*(?!0)', '必须 = 0'),
]
MUST_KEEP = [('noinline', r'\bnoinline\b'), ('SEEK_FREE/探针', r'RadiusProbeHook')]


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def main():
    files = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
             'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    print('== v2136 静态红线（父包 %s → 本包 %s）==' % (PARENT, PKG))
    bad = 0
    for name, pat, why in PAT:
        rx = re.compile(pat)
        cp = len(rx.findall(rd(os.path.join(PARENT, files[0]))))
        cn = len(rx.findall(rd(os.path.join(PKG, files[0]))))
        flag = ''
        if cn > cp:
            flag = '  <== 红线：新增 %d 处' % (cn - cp)
            bad += 1
        print('  %-14s 父 %-3d 本 %-3d %s%s' % (name, cp, cn, why, flag))
    print('')
    for name, pat in MUST_KEEP:
        rx = re.compile(pat)
        cp = len(rx.findall(rd(os.path.join(PARENT, files[0]))))
        cn = len(rx.findall(rd(os.path.join(PKG, files[0]))))
        flag = ''
        if cn < cp:
            flag = '  <== 少了 %d 处（不许删既有的）' % (cp - cn)
            bad += 1
        print('  %-14s 父 %-3d 本 %-3d 保留项' % (name, cp, cn) + flag)
    print('')
    for f in files:
        for tag, rel in (('父', PARENT), ('本', PKG)):
            t = rd(os.path.join(rel, f))
            crlf = t.count('\r\n')
            if crlf:
                print('  CRLF %s %s: %d  <== 红线' % (tag, f, crlf))
                bad += 1
    tot = sum(os.path.getsize(os.path.join(PKG, f)) for f in files)
    print('  4 文件合计 %d B（上限 390000）%s' % (tot, ' OK' if tot < 390000 else '  <== 超限'))
    if tot >= 390000:
        bad += 1
    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
