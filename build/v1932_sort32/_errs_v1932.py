# -*- coding: utf-8 -*-
"""列出冻结 TU 编译我的手臂时**缺哪些本地 shim 原语**（按错误信息去重计数）。"""
import subprocess, re, collections, sys

tu = sys.argv[1] if len(sys.argv) > 1 else 'build/research/2dtile/_suite_seg/_tu_v1932-c6-sort32_A.cpp'
r = subprocess.run(['g++', '-std=c++17', '-O0', '-fsyntax-only', tu],
                   capture_output=True, text=True, errors='replace')
lines = (r.stdout + r.stderr).split('\n')
errs = [l for l in lines if ' error: ' in l]
print('error lines:', len(errs))
pat = collections.Counter()
for e in errs:
    m = re.search(r'error: (.*)', e)
    if not m:
        continue
    s = re.sub(r'\d+', 'N', m.group(1))
    pat[s[:120]] += 1
for k, v in pat.most_common(40):
    print('%3d | %s' % (v, k))
