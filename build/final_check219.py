# -*- coding: utf-8 -*-
"""v219 建包终检：三要素 + 7 文件逐字节 + NOTES 卫生 + radius_ref.py 未被碰。"""
import hashlib
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V218 = os.path.join(ROOT, 'ops/radius/v218-wrapscan')
V219 = os.path.join(ROOT, 'ops/radius/v219-wraplocal')
KEEP = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
        'op_kernel/CMakeLists.txt', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def h(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def info(p):
    d = open(p, 'rb').read()
    return len(d), d.count(b'\n'), d.count(b'\r\n'), h(p)


print('=== kernel 三要素 ===')
print('v218 kernel (字节, 行, CRLF, md5) =', info(os.path.join(V218, 'op_kernel/radius.cpp')))
print('v219 kernel (字节, 行, CRLF, md5) =', info(os.path.join(V219, 'op_kernel/radius.cpp')))

print('\n=== 其余 7 文件逐字节 ===')
bad = 0
for f in KEEP:
    a, b = h(os.path.join(V218, f)), h(os.path.join(V219, f))
    same = a == b
    bad += 0 if same else 1
    print('%-32s %s  %s' % (f, 'SAME' if same else 'DIFF', b))
print('7files_all_same =', bad == 0)

print('\n=== NOTES.md 卫生 ===')
nb = open(os.path.join(V219, 'NOTES.md'), 'rb').read()
nt = nb.decode('utf-8')
ctrl = [c for c in nt if ord(c) < 0x20 and c != '\n']
print('bytes=%d lines=%d crlf=%d ctrl=%r' % (len(nb), nb.count(b'\n'), nb.count(b'\r\n'), ctrl))
print('has_S5_heading =', any(ln.startswith('## §5') for ln in nt.split('\n')))

print('\n=== 上传集体积 ===')
UP = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
      'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
      'op_kernel/tiling_key_radius.h']
print('v218 =', sum(os.path.getsize(os.path.join(V218, f)) for f in UP))
print('v219 =', sum(os.path.getsize(os.path.join(V219, f)) for f in UP))

print('\n=== radius_ref.py 必须仍是 3a8af7eacbe3d9f1248ad33abd39b9f9 ===')
print('radius_ref.py md5 =', h(os.path.join(ROOT, 'tools/radius_ref.py')))

print('\n=== grep -c "o1\\[" 计数 ===')
p = os.path.join(V219, 'op_kernel/radius.cpp')
t = io.open(p, encoding='utf-8', newline='').read()
print('occurrences of  o1[  =', t.count('o1['))
print('occurrences of  - xb;  =', t.count('- xb;'))
print('occurrences of  o1[slot + c] = -1;  =', t.count('o1[slot + c] = -1;'))

print('\n=== git: 未 commit 检查 ===')
print(subprocess.run(['git', 'log', '-1', '--format=%h %an <%ae> %s'],
                     cwd=ROOT, capture_output=True, text=True).stdout.strip())
print(subprocess.run(['git', 'status', '--porcelain', '--', 'ops/radius/v219-wraplocal'],
                     cwd=ROOT, capture_output=True, text=True).stdout.strip())
