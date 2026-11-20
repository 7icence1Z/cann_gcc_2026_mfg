# -*- coding: utf-8 -*-
"""Staged-content sensitive-string scan + guards before commit."""
import subprocess, sys

def git(*a):
    r = subprocess.run(['git'] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.returncode, r.stdout, r.stderr

rc, out, err = git('diff', '--cached', '--name-only')
names = out.decode('utf-8').splitlines()
print('staged files:', len(names))

# 1) 禁止项：外部数据集 / 密钥目录 / 本机私有产物
bad_prefix = ['refs/算子库_JSONL数据集/', '_aclout/', '.secret/', '_upload/', '_pkg/', 'build/remote/stray/']
viol = [n for n in names if any(n.startswith(b) for b in bad_prefix)]
print('forbidden paths staged:', viol if viol else 'none')

# 2) 敏感串扫描（全部 staged 内容，按字节）
PATS = [b'cookie', b'eyJ1c', b'gho_', b'auth.txt', b'CANNJUDGE_TOKEN', b'sessionid']
rc, blob, _ = git('diff', '--cached', '--unified=0', '--no-color')
if rc != 0:
    print('FATAL: git diff --cached failed', blob[:200]); sys.exit(1)
low = blob.lower()
hits = {p.decode(): low.count(p.lower()) for p in PATS if low.count(p.lower())}
print('sensitive hits:', hits if hits else 'none')

# 3) 大文件 / 二进制检查（staged blob 大小）
rc, sizes, _ = git('diff', '--cached', '--numstat')
big = []
for line in sizes.decode('utf-8', 'replace').splitlines():
    parts = line.split('\t')
    if len(parts) == 3 and parts[0] != '-':
        try:
            n = int(parts[0]) + int(parts[1])
        except ValueError:
            continue
        if n > 400000:
            big.append((parts[2], n))
    elif len(parts) == 3 and parts[0] == '-':
        big.append((parts[2], 'BINARY'))
print('large/binary:', big if big else 'none')

# 4) 身份自检
_n, _e = git('config', 'user.name'), git('config', 'user.email')
name, mail = _n[1].decode().strip(), _e[1].decode().strip()
print('git config user:', name, '<' + mail + '>')
assert name == '7icence1Z', 'user.name wrong: ' + name
assert mail == '2171747341@qq.com', 'user.email wrong: ' + mail

# 5) 内容健全性：staged 文本文件不得含 CRLF / BOM / 控制字符
rc, out, _ = git('diff', '--cached', '--name-only', '--diff-filter=AM')
bad = []
for n in out.decode('utf-8').splitlines():
    if not (n.endswith(('.md', '.py', '.cpp', '.h', '.txt', '.sh', '.tsv', '.cmake')) or n.endswith('CMakeLists.txt')):
        continue
    rc, data, _ = git('show', ':' + n)
    if data.startswith(b'\xef\xbb\xbf'):
        bad.append((n, 'BOM'))
    if b'\r\n' in data:
        bad.append((n, 'CRLF'))
    ctrl = [b for b in data if b < 0x20 and b not in (0x09, 0x0a, 0x0d)]
    if ctrl:
        bad.append((n, 'CTRL'))
print('hygiene problems:', bad if bad else 'none')
if viol or hits or big or bad:
    print('RESULT: FAIL')
    sys.exit(1)
print('RESULT: PASS')
