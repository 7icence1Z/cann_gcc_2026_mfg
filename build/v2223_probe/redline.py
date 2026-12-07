# -*- coding: utf-8 -*-
"""v2223 静态红线体检（不跑 NPU、不碰冻结文件）。

对照 `ops/radius/v2220-harvest-pack`（血统父包）逐项检查提交面硬约束：
  ① 只 4 个文件、名字/位置对、每个与合计都 < 390 000 B
  ② CRLF = 0、无 BOM、UTF-8 可解、无控制字符（\\n \\t 除外）
  ③ `workspace` 仍严格 0（host 侧 `GetWorkspaceSizes(1)[0] = 0` + `currentWorkspace[0] = 0`）
  ④ `noinline` 个数与父包一致（体积税/热路径纪律）
  ⑤ `SyncAll` 个数与每一处的缩进都与父包一致（只许在最外层）
  ⑥ 禁用面：PRINTF / printf / getenv / cstdio / iostream / 探针残留
  ⑦ 32 B 对齐：`static_assert` 条数与父包一致（对齐自检没被删）
  ⑧ 逐行 diff 的**改动行号区间**必须全部落在 spOK 尾（本包唯一变量处）
"""
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2220-harvest-pack')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2223-c4c5-break')
FILES = ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
SRC4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
        'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
LIMIT = 390000
ALLOWED = (5145, 5360)      # 唯一变量允许落在的物理行区间（spOK 尾 + 行写回循环）
fails = []


def chk(ok, name, detail=''):
    print('  [%s] %s%s' % ('OK ' if ok else 'FAIL', name, ('  ' + detail) if detail else ''))
    if not ok:
        fails.append(name + ' :: ' + detail)


def rd(p):
    with io.open(p, 'rb') as f:
        raw = f.read()
    return raw, raw.decode('utf-8')


print('=' * 100)
print('[v2223 redline] 父包 %s' % os.path.basename(BASE))
print('=' * 100)

# ① 文件面
print('① 文件面')
for rel in FILES:
    chk(os.path.isfile(os.path.join(PKG, rel)), 'file exists: ' + rel)
tot = 0
for rel in SRC4:
    p = os.path.join(PKG, rel)
    sz = os.path.getsize(p) if os.path.isfile(p) else -1
    tot += max(sz, 0)
    chk(0 < sz < LIMIT, 'size <390000: %s' % rel, '%d B' % sz)
chk(tot < LIMIT, '合计 4 文件 <390000', '%d B (余 %d)' % (tot, LIMIT - tot))
extra = []
for dp, dn, fn in os.walk(PKG):
    for f in fn:
        rel = os.path.relpath(os.path.join(dp, f), PKG).replace('\\', '/')
        if rel not in FILES:
            extra.append(rel)
chk(not extra, '无多余文件', str(extra))

# ② 编码/换行
print('② 编码与换行')
for rel in FILES:
    p = os.path.join(PKG, rel)
    if not os.path.isfile(p):
        continue
    raw, txt = rd(p)
    chk(b'\r' not in raw, 'CRLF=0: ' + rel, 'CR=%d' % raw.count(b'\r'))
    chk(not raw.startswith(b'\xef\xbb\xbf'), 'no BOM: ' + rel)
    bad = [hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t']
    chk(not bad, 'no ctrl char: ' + rel, str(bad[:8]))

# ③ workspace
print('③ workspace = 0')
host = rd(os.path.join(PKG, 'op_host/radius.cpp'))[1]
chk(re.search(r'GetWorkspaceSizes\s*\(\s*1\s*\)\s*;', host) is not None,
    'GetWorkspaceSizes(1) 存在（L264 形态）')
chk(re.search(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*0\s*;', host) is not None,
    'currentWorkspace[0] = 0')

# ④⑤⑦ 与父包对齐的结构量
print('④⑤⑦ 结构量 vs 父包')
kern = rd(os.path.join(PKG, 'op_kernel/radius.cpp'))[1]
kernB = rd(os.path.join(BASE, 'op_kernel/radius.cpp'))[1]
for pat, nm in [(r'\bnoinline\b', 'noinline'), (r'\bSyncAll\s*\(', 'SyncAll'),
                (r'static_assert\s*\(', 'static_assert')]:
    a, b = len(re.findall(pat, kernB)), len(re.findall(pat, kern))
    chk(a == b, '%s 个数不变' % nm, 'base=%d new=%d' % (a, b))
ind_new = sorted({len(l) - len(l.lstrip()) for l in kern.split('\n') if 'SyncAll' in l})
ind_base = sorted({len(l) - len(l.lstrip()) for l in kernB.split('\n') if 'SyncAll' in l})
chk(ind_new == ind_base, 'SyncAll 缩进集合不变（只在最外层）', 'base=%s new=%s' % (ind_base, ind_new))

# ⑥ 禁用面（只扫**源码**；NOTES.md 是文档，里面提到这些词是在讲纪律，不算违规）
print('⑥ 禁用面')
for rel in SRC4:
    p = os.path.join(PKG, rel)
    if not os.path.isfile(p):
        continue
    t = rd(p)[1]
    for pat in [r'\bPRINTF\b', r'\bprintf\b', r'\bstd::cout\b', r'\bgetenv\b',
                r'#include\s*<cstdio>', r'#include\s*<iostream>',
                r'V2223ProbeDump', r'gPbatch\b', r'gPnb\b', r'gPqiv\b',
                r'gPmiss\b', r'gPconsec\b']:
        chk(re.search(pat, t) is None, 'no %s in %s' % (pat, rel), str(re.findall(pat, t)[:3]))

# ⑧ 改动行区间
print('⑧ 唯一变量落点')
newL = kern.split('\n')
baseL = kernB.split('\n')
import difflib
chg = set()
for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, baseL, newL).get_opcodes():
    if tag != 'equal':
        chg.update(range(j1 + 1, j2 + 1))
print('    改动行(%d)：%s' % (len(chg), sorted(chg)))
chk(bool(chg), '确有改动（不是逐字节同父包）')
out = [n for n in sorted(chg) if not (ALLOWED[0] <= n <= ALLOWED[1])]
chk(not out, '改动全部落在允许区间 [%d,%d]' % ALLOWED, str(out[:10]))
other = [rel for rel in SRC4 if rel != 'op_kernel/radius.cpp'
         and rd(os.path.join(PKG, rel))[0] != rd(os.path.join(BASE, rel))[0]]
chk(not other, '另 3 个源文件与父包逐字节相同', str(other))

print('=' * 100)
if fails:
    print('RESULT: FAIL —— %d 项' % len(fails))
    for f in fails:
        print('   - ' + f)
    sys.exit(1)
print('RESULT: REDLINE OK —— 0 项失败（4 文件 %d B，余 %d B）' % (tot, LIMIT - tot))
