# -*- coding: utf-8 -*-
"""用「同一 kernel 被提交两次」直接测量用例 2 的 shape 噪声。

若两个包的 op_kernel/radius.cpp 逐字节相同（或语义格相同），它们的用例 2 读数之差
就是「判题数据每次重随机」带来的噪声。这个数决定了今晚所有中间值能不能跨炮比较。
"""
import glob
import hashlib
import io
import os
import re

rows = [l.split('\t') for l in io.open('build/shotlog.tsv', encoding='utf-8',
                                       newline='').read().split('\n') if l.strip()][1:]
reading = {}
for r in rows:
    m = re.search(r'prec=([0-9.]+)', r[4])
    if m:
        reading[r[1]] = float(m.group(1))

kern = {}
for d in sorted(glob.glob('ops/radius/*/op_kernel/radius.cpp')):
    pkg = os.path.basename(os.path.dirname(os.path.dirname(d)))
    h = hashlib.md5(open(d, 'rb').read()).hexdigest()
    kern.setdefault(h, []).append(pkg)

print('有 case2 读数的包 =', len(reading))
print('kernel 文件数 =', sum(len(v) for v in kern.values()))

# 只看同一 md5 且至少两个包都发过炮的
print('\n=== 同一 kernel（md5 相同）被提交多次的组 ===')
found = 0
for h, pkgs in kern.items():
    shot = [p for p in pkgs if p in reading]
    if len(shot) >= 2:
        found += 1
        vals = [reading[p] for p in shot]
        print('  md5 %s  %s' % (h[:12], list(zip(shot, vals))))
        print('        max-min = %.5f' % (max(vals) - min(vals)))
if not found:
    print('  （没有同一 md5 被发两次的包）')

# 退一步：名字相近、很可能是同一语义族的包
print('\n=== 同族（同前缀 vNNN 的多个包）读数 ===')
fam = {}
for p, v in reading.items():
    m = re.match(r'(v\d+)', p)
    fam.setdefault(m.group(1) if m else p, []).append((p, v))
for k, vs in sorted(fam.items()):
    if len(vs) >= 2:
        print('  %-6s %s' % (k, sorted(vs, key=lambda t: -t[1])))

print('\n=== 全部包的 kernel md5 分组（含未发炮的） ===')
for h, pkgs in sorted(kern.items(), key=lambda kv: -len(kv[1])):
    print('  %s  %s' % (h[:12], pkgs))
