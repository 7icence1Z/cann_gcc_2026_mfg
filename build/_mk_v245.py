# -*- coding: utf-8 -*-
"""建 ops/radius/v245-strictlt = v218 全量环绕扫描，唯一变量：命中判据 `d2 <= r*r` -> `d2 < r*r`。

语义格 = tools/radius_ref.py 的 `wrap-attrlocal-global-scan-lt`（band='lt'，
对应 gcw L83 / ty1202 L308 / zhouzirui L200 三份官方族文档，题面 L256/L279 写的是 `<=`）。
"""
import io
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v218-wrapscan'
DST = ROOT / 'ops/radius/v245-strictlt'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

kpath = DST / 'op_kernel/radius.cpp'
raw = kpath.read_bytes()
assert raw.count(b'\r\n') == 0, 'kernel 里已有 CRLF'
txt = raw.decode('utf-8')

# 唯一变量：五处 `<= r2` -> `< r2`（4 处 4 点展开 + 1 处标量尾）
old_le = '<= r2)'
n_le = txt.count(old_le)
assert n_le == 5, '预期 5 处 <= r2)，实际 %d' % n_le
txt = txt.replace(old_le, '< r2)')
assert txt.count('<= r2') == 0

# 注释同步（只改语义注释，不改代码）
txt = txt.replace('//   C3 命中条件 `d2 <= r*r`；r <= 0 时按题面无命中（整段 -1）',
                  '//   C3 命中条件 `d2 < r*r`（[v245] 严格小于，官方族 gcw/ty1202/zhouzirui 口径）；\n'
                  '//      r <= 0 时仍按题面无命中（整段 -1）')
txt = txt.replace('//     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 <= r*r)[0][:k]',
                  '//     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 < r*r)[0][:k]   [v245]')

kpath.write_bytes(txt.encode('utf-8'))
assert kpath.read_bytes().count(b'\r\n') == 0

import hashlib  # noqa: E402

def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest().upper()

print('kernel  md5 =', md5(kpath), len(kpath.read_bytes()), 'B')
print('host    md5 =', md5(DST / 'op_host/radius.cpp'))
print('tiling_h md5 =', md5(DST / 'op_kernel/radius_tiling.h'))
print('tkey_h  md5 =', md5(DST / 'op_kernel/tiling_key_radius.h'))
print('文件清单:')
for p in sorted(DST.rglob('*')):
    if p.is_file():
        print('   %-34s %7d B  crlf=%d' % (p.relative_to(DST).as_posix(), p.stat().st_size,
                                           p.read_bytes().count(b'\r\n')))
