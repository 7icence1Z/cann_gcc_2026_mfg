# -*- coding: utf-8 -*-
# [v1997] 发炮前字节级体检：4 个提交文件 + NOTES.md 的体积 / LF-only / md5；
#   并确认父包 v1996 与 v1932 与 git HEAD 相比**未被改动**（只读检查，不碰索引）。
import hashlib
import io
import os
import subprocess

PKG = r'ops/radius/v1997-c6-sort32-anyk'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'NOTES.md']
print('== %s ==' % PKG)
tot = 0
for f in FILES:
    p = os.path.join(PKG, f)
    b = io.open(p, 'rb').read()
    tot += len(b)
    ctrl = [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
    print('  %-34s %7d B  CRLF=%d CR=%d  md5=%s  控制字符=%d  超390KB=%s'
          % (f, len(b), b.count(b'\r\n'), b.count(b'\r'),
             hashlib.md5(b).hexdigest(), len(ctrl), len(b) > 390 * 1024))
print('  合计 %.1f KB' % (tot / 1024.0))

print('== git 只读检查（不改索引）==')
out = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True,
                     encoding='utf-8', errors='replace').stdout
mine = [l for l in out.splitlines() if 'v1997-c6-sort32-anyk' in l]
# ⚠️ 本仓 ops/radius 下有大量**上一夜就存在的未跟踪包**（git 里全是 `??`）⇒ 只用 `??` 的不算我动的。
other_untracked = [l for l in out.splitlines()
                   if '/ops/radius/' in l.replace('\\', '/') + '/' and 'v1997-c6-sort32-anyk' not in l
                   and l.startswith('??')]
other = [l for l in out.splitlines()
         if 'ops/radius/' in l.replace('\\', '/') and 'v1997-c6-sort32-anyk' not in l
         and not l.startswith('??')]
print('  本包相关条目 %d 条（应全为 ?? = 新目录）' % len(mine))
for l in mine[:8]:
    print('    ', l)
print('  ops/radius 里「被改/被删的已跟踪文件」%d 条（必须为 0）' % len(other))
for l in other[:8]:
    print('    ', l)
print('  ops/radius 里其它**既有未跟踪**包 %d 条（历史遗留，与本炮无关）' % len(other_untracked))
n_total = len(out.splitlines())
print('  工作区总改动条目 %d 条' % n_total)
n_build = len([l for l in out.splitlines() if l[3:].startswith('build/v1997_sort32')])
print('  build/v1997_sort32 新增条目 %d 条' % n_build)
assert len(other) == 0, '有别的包被动了！'
assert all(l.startswith('??') for l in mine), '本包里有已跟踪文件被改！'
print('RESULT: BYTE-CHECK OK')
