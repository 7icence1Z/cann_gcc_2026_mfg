# -*- coding: utf-8 -*-
"""v711 体量账：raw / 去注释 / 语句数 三种口径，父本 v648 vs 本包。外加 UB 高水位对照。

体量税的口径问题：判题机读到的税是**目标码 + UB 布局位移**，本机测不到目标码
  （没有 CANN 编译器）⇒ 这里同时给三个可测代理量，并在 NOTES 里标明哪个更可信。
"""
import hashlib
import io
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
BASE = 'v648-finegate'
NEW = 'v711-c6space'


def stats(p):
    raw = open(p, 'rb').read()
    txt = raw.decode('utf-8', 'replace')
    lines = txt.split('\n')
    ncom, nstmt, nblank = [], 0, 0
    for l in lines:
        s = l.split('//')[0].rstrip()
        if not s.strip():
            nblank += 1
            continue
        ncom.append(s)
        st = s.strip()
        if st.endswith(';') or st.endswith('{') or st.endswith('}'):
            nstmt += 1
    return dict(raw=len(raw), md5=hashlib.md5(raw).hexdigest().upper(), crlf=raw.count(b'\r\n'),
                lines=len(lines), blank=nblank, com_bytes=len('\n'.join(ncom)),
                com_lines=len(ncom), stmt=nstmt)


def core_region(p):
    """只统计 [CORE-BEGIN]..[CORE-END]（本地门禁编的就是这一段）。"""
    t = io.open(p, encoding='utf-8').read()
    i = t.index('[CORE-BEGIN]')
    j = t.index('[CORE-END]')
    return t[i:j]


a = stats(os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp'))
b = stats(os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp'))
print('%-10s %10s %10s %10s' % ('口径', BASE, NEW, 'Δ'))
for k in ('raw', 'com_bytes', 'com_lines', 'stmt', 'blank', 'lines'):
    d = b[k] - a[k]
    pct = (100.0 * d / a[k]) if a[k] else 0.0
    print('%-10s %10d %10d %+10d (%+.1f%%)' % (k, a[k], b[k], d, pct))
print('md5 %s  %s' % (BASE, a['md5']))
print('md5 %s  %s  crlf=%d' % (NEW, b['md5'], b['crlf']))

cb = core_region(os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp'))
cd = core_region(os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp'))
print('\n[CORE] 去注释字节 %d -> %d (%+d)' % (
    len(cb.encode()), len(cd.encode()), len(cd.encode()) - len(cb.encode())))

# 新代码里"非注释非空"的行数（= 真正要编的东西）
add = [l for l in cd.split('\n') if l.split('//')[0].strip()]
sub = [l for l in cb.split('\n') if l.split('//')[0].strip()]
print('新代码实句 %d 行 / %d 字节' % (len(add), len('\n'.join(add))))

# UB 高水位：父本 GridScan 的 ubEnd 与本包 ubEnd
for tag, p in ((BASE, os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp')),
               (NEW, os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp'))):
    t = io.open(p, encoding='utf-8').read().split('\n')
    print('\n[%s] ubEnd/cur 相关行：' % tag)
    for i, l in enumerate(t):
        if 'ubEnd' in l and '=' in l:
            print('  L%-5d %s' % (i + 1, l.strip()[:110]))
