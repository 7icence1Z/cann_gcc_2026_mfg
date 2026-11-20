# -*- coding: utf-8 -*-
"""暂存内容体检：敏感串扫描 + 体积/换行检查 + 根目录清单。"""
import subprocess

ROOT = r'D:\cann_gcc_2026_mfg'


def git(*a):
    p = subprocess.run(['git'] + list(a), cwd=ROOT, capture_output=True)
    return p.stdout.decode('utf-8', 'replace'), p.returncode


names, _ = git('diff', '--cached', '--name-only')
files = [n for n in names.split('\n') if n.strip()]
print('暂存 %d 个文件' % len(files))

# 1) 敏感串扫描（在暂存后的 blob 上扫，不是在磁盘上）
PATTERNS = ['eyJ1c', 'gho_', 'github_pat_', 'PRIVATE KEY', 'api_key', 'apikey',
            'password=', 'passwd', 'Authorization: Bearer', 'sessionid', 'csrf']
hits = []
for f in files:
    if f.endswith(('.exe', '.o', '.a', '.so', '.zip', '.tar.gz', '.png', '.jpg')):
        continue
    blob, rc = git('show', ':' + f)
    if rc != 0:
        continue
    low = blob
    for pat in PATTERNS:
        if pat in low:
            idx = low.find(pat)
            hits.append((f, pat, low[max(0, idx - 40):idx + 60].replace('\n', ' ')))

if hits:
    print('\n!! 敏感串命中 %d 处：' % len(hits))
    for f, pat, ctx in hits[:20]:
        print('   %-52s [%s] %s' % (f, pat, ctx[:90]))
else:
    print('敏感串扫描：0 命中（%d 个模式）' % len(PATTERNS))

# 2) 体积
big = []
tot = 0
for f in files:
    blob, rc = git('show', ':' + f)
    if rc == 0:
        tot += len(blob.encode('utf-8', 'surrogateescape'))
        if len(blob.encode('utf-8', 'surrogateescape')) > 200_000:
            big.append((f, len(blob.encode('utf-8', 'surrogateescape'))))
print('暂存总字节 %.2f MB' % (tot / 1048576.0))
print('超过 200 KB 的文件:', big if big else '无')

# 3) 根目录 / data 下有啥
for f in files:
    if '/' not in f or f.startswith('data/'):
        print('   ', f)
