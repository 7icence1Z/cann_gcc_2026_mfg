# -*- coding: utf-8 -*-
"""[v2200] 自检：改动范围审计 + 交付面硬指标（体积 / 换行 / noinline / 冻结文件逐字节 / 禁用 API）。

用法：python -X utf8 -B build\\v2200_audit.py
"""
import difflib
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PKG = 'v2200-c5-sortcsr'
BASE = 'v2192-ms-tail3del'
NEW = os.path.join(ROOT, 'ops', 'radius', PKG)
OLD = os.path.join(ROOT, 'ops', 'radius', BASE)
KNEW = os.path.join(NEW, 'op_kernel', 'radius.cpp')
KOLD = os.path.join(OLD, 'op_kernel', 'radius.cpp')

FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
FROZEN_SAME = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

bad = 0


def say(ok, msg):
    global bad
    if not ok:
        bad += 1
    print('  [%s] %s' % ('OK' if ok else 'FAIL', msg))


def md5(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


print('== 1. 交付面硬指标 ==')
tot = 0
for rel in FILES:
    p = os.path.join(NEW, rel)
    raw = open(p, 'rb').read()
    tot += len(raw)
    crlf = raw.count(b'\r\n')
    say(crlf == 0, '%-30s %8d B  CRLF=%d  md5=%s' % (rel, len(raw), crlf, md5(p)))
say(tot < 390000, '4 文件合计 %d B < 390000 B' % tot)

print('== 2. 冻结文件与父包逐字节相同 ==')
for rel in FROZEN_SAME:
    a = open(os.path.join(NEW, rel), 'rb').read()
    b = open(os.path.join(OLD, rel), 'rb').read()
    say(a == b, '%-30s 逐字节 == %s' % (rel, BASE))

print('== 3. 内核文本体检 ==')
kn = io.open(KNEW, encoding='utf-8').read()
kotext = io.open(KOLD, encoding='utf-8').read()
say(kn.count('noinline') == 5, 'noinline 出现 %d 次（父包/纪律 = 5）' % kn.count('noinline'))
say('\r' not in kn, '无裸 CR')
banned = [
    (r'Muls<\s*int32_t', 'Muls<int32_t>'),
    (r'RoundMode::CAST_FLOOR', 'RoundMode::CAST_FLOOR'),
    (r'Cast\([^;\n]*RoundMode::CAST_(RINT|ROUND|CEIL)', 'Cast 非 NONE 取整'),
    (r'Duplicate<\s*int64_t', 'Duplicate<int64_t>'),
    (r'\bSelect\s*\(', 'Select('),
    (r'And<\s*uint8_t', 'And<uint8_t>'),
    (r'And<\s*int32_t', 'And<int32_t>'),
    (r'Or<\s*uint16_t', 'Or<uint16_t>'),
    (r'\(float\)\s*\(\s*(unsigned|uint32_t|uint64_t|size_t)', '(float)(<unsigned>)'),
]
# ⚠️ 口径：整文件里父包**本来就有**的形态（如 fp16→fp32 的 `CAST_RINT` 9 处）不是本包能动的，
#   判据必须是「本包的**新增行**里零命中」+「整文件计数与父包相同（一行没多）」。
_diff_ctx = difflib.SequenceMatcher(None, kotext.split('\n'), kn.split('\n'), autojunk=False)
_added = '\n'.join('\n'.join(kn.split('\n')[j1:j2]) for tag, i1, i2, j1, j2 in _diff_ctx.get_opcodes()
                   if tag in ('insert', 'replace'))
for pat, nm in banned:
    n_new = len(re.findall(pat, kn))
    n_old = len(re.findall(pat, kotext))
    n_add = len(re.findall(pat, _added))
    say(n_add == 0 and n_new == n_old,
        '禁用项 %-24s 新增行 %d / 整文件 新%d-父%d' % (nm, n_add, n_new, n_old))
say(kn.count('spSort') >= 6, 'spSort 出现 %d 次（门 + 两处分支）' % kn.count('spSort'))

print('== 4. 与父包 diff：改动必须全部落在 `RadiusGlobalCSR` 内或为纯插入 ==')
ko = io.open(KOLD, encoding='utf-8').read().split('\n')
knn = kn.split('\n')
sm = difflib.SequenceMatcher(None, ko, knn, autojunk=False)
csr_line = None
for i, s in enumerate(knn, 1):
    if 'bool RadiusGlobalCSR(' in s:
        csr_line = i
say(csr_line is not None, '`RadiusGlobalCSR` 定义在新文件第 %s 行' % csr_line)
nh = 0
badh = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    nh += 1
    removed = i2 - i1
    added = j2 - j1
    nstart = j1 + 1
    pure_ins = (removed == 0)
    inside = (nstart >= csr_line) if csr_line else False
    okh = pure_ins or inside
    if not okh:
        badh += 1
    print('  %-6s 新文件 L%-6d +%-4d -%-4d  %s' %
          (tag, nstart, added, removed,
           '纯插入' if pure_ins else ('在 RadiusGlobalCSR 内' if inside else '!!! 动了 CSR 之外的行')))
say(badh == 0, '共 %d 个变更块，越界 %d 个' % (nh, badh))
print('  （纯插入 = 只加行、不删不改编父包任何一行；CSR 内的替换 = 本包唯一变量的落点）')

print('== 5. 旧代码是否整块保留（可回退）==')
for key in ('// ================= 阶段 2：点直方图',
            'for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB<DD>::pblk)'):
    c_old = kotext.count(key)
    c_new = kn.count(key)
    say(c_old > 0 and c_new >= c_old,
        '锚点仍在：%s…（父 %d / 新 %d）' % (key[:26], c_old, c_new))

print('')
print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
sys.exit(0 if bad == 0 else 1)
