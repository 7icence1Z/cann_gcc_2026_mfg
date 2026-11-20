# -*- coding: utf-8 -*-
"""只把 dot 分支的 handoff/gpt/radius-device-batch-20261120/ 抽到临时目录（不碰工作区）。"""
import os
import subprocess
import sys

B = 'origin/dot/radius-device-batch-20261120'
P = 'handoff/gpt/radius-device-batch-20261120'
root = os.environ.get('TEMP', '.') + r'\dotbatch\x'
dst_root = os.path.join(root, P.replace('/', os.sep))

out = subprocess.run(['git', '-c', 'core.quotepath=false', 'ls-tree', '-r', '--name-only', B, P],
                     capture_output=True, cwd=r'D:\cann_gcc_2026_mfg')
names = [l for l in out.stdout.decode('utf-8').splitlines() if l.strip()]
print('branch files:', len(names))
for p in names:
    blob = subprocess.run(['git', 'show', '%s:%s' % (B, p)], capture_output=True,
                          cwd=r'D:\cann_gcc_2026_mfg')
    dst = os.path.join(root, p.replace('/', os.sep))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'wb') as f:
        f.write(blob.stdout)
    print('%8d  %s' % (len(blob.stdout), p[len(P) + 1:]))
print('root:', dst_root)
