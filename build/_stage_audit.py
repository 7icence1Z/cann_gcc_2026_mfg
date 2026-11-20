# -*- coding: utf-8 -*-
"""审计暂存集：文件数、总字节、最大文件、>20MB 的。"""
import subprocess

def run(args, inp=None):
    return subprocess.run(args, input=inp, capture_output=True).stdout


staged = [f.decode('utf-8') for f in run(['git', 'diff', '--cached', '--name-only', '-z']).split(b'\x00') if f]
idx = {}
for r in [x for x in run(['git', 'ls-files', '-z', '-s']).split(b'\x00') if x]:
    meta, path = r.split(b'\t', 1)
    idx[path.decode('utf-8')] = meta.split()[1].decode()

hashes = sorted(set(idx.values()))
bc = run(['git', 'cat-file', '--batch-check'], inp='\n'.join(hashes).encode()).decode().splitlines()
size = {}
for line in bc:
    p = line.split()
    if len(p) == 3:
        size[p[0]] = int(p[2])

pairs = [(size.get(idx.get(f, ''), 0), f) for f in staged]
tot = sum(s for s, _ in pairs)
print('本次暂存文件数: %d' % len(pairs))
print('本次入库总字节: %.2f MB' % (tot / 1048576))
print('--- 最大的 10 个 ---')
for s, p in sorted(pairs, reverse=True)[:10]:
    print('%9.1f KB  %s' % (s / 1024, p))
big = [(s, p) for s, p in pairs if s > 20 * 1048576]
print('--- 超过 20 MB 的:', big if big else '无')
print('--- 仓库 HEAD+暂存 总字节: %.2f MB' % (sum(size.values()) / 1048576))
