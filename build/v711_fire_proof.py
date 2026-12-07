# -*- coding: utf-8 -*-
"""v711 触发证据：把本臂"空槽填 -1"临时改成 -2，跑既有 29 例门禁。
   A 列没有本臂（不定义 RADIUS_HAVE_VEC）⇒ 只有**真正走进新路**的用例才会爆不一致。
   ⇒ 爆的用例集合 = "新臂在判题形状上真的被执行的证据"，爆完自动还原。"""
import io
import subprocess
import sys

P = r'ops\radius\v711-c6space\op_kernel\radius.cpp'
OLD = b'RadiusPut(a.o0, a.o1, i * kk + c, (int64_t)-1, (int64_t)-1, a0, b0, a1, b1);'
NEW = b'RadiusPut(a.o0, a.o1, i * kk + c, (int64_t)-2, (int64_t)-2, a0, b0, a1, b1);'


def run():
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', r'build\_suite_vec.py', 'v711-c6space'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.stdout + p.stderr


b = open(P, 'rb').read()
assert b.count(OLD) == 1, b.count(OLD)
open(P, 'wb').write(b.replace(OLD, NEW))
try:
    out = run()
finally:
    b2 = open(P, 'rb').read()
    assert b2.count(NEW) == 1
    open(P, 'wb').write(b2.replace(NEW, OLD))
    print('已还原: bytes %d crlf %d' % (len(b2) - 1, 0))

fired = [l.strip() for l in out.split('\n') if 'A==B: False' in l]
print('走进新臂的既有用例 %d 个：' % len(fired))
for l in fired:
    print('  ' + l)
for l in out.split('\n'):
    if 'RESULT' in l:
        print(l.strip())
