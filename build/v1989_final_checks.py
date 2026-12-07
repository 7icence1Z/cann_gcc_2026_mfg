# -*- coding: utf-8 -*-
"""v1989-gmask-all8 终检：CRLF / 可疑无符号浮点强转 / UB 预算算术 / 未改文件的 md5。

轻量（<25 s），不编译。用法：python -B build\\v1989_final_checks.py [包名]
"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = (sys.argv[1] if len(sys.argv) > 1 else 'v1989-gmask-all8')
PARENT = 'v1987-all8-newrecord'
PDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
GDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
UB = 192512          # 188 KB
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
SCRIPTS = ['build/v1989_gmask_lib.py', 'build/v1989_gmask_tail.py',
           'build/v1989_gmask_counts.py', 'build/v1989_final_checks.py']
bad = 0


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


print('== 1. 换行/编码（必须 CRLF=0、CR=0）==')
for rel in FILES + ['NOTES.md'] + SCRIPTS:
    p = os.path.join(PDIR, rel) if not rel.startswith('build/') else os.path.join(ROOT, rel)
    if not os.path.isfile(p):
        print('  %-34s 缺文件' % rel)
        bad += 1
        continue
    with io.open(p, 'rb') as f:
        b = f.read()
    crlf, cr, lf = b.count(b'\r\n'), b.count(b'\r'), b.count(b'\n')
    tab = b.count(b'\t')
    ok = (crlf == 0 and cr == 0)
    bad += 0 if ok else 1
    print('  %-34s LF=%-5d CRLF=%d CR=%d tab=%d  %s'
          % (rel, lf, crlf, cr, tab, 'OK' if ok else '✗ 非 LF'))

print('== 2. 未改文件必须与父包逐字节相同 ==')
for rel in FILES:
    a, b = md5(os.path.join(GDIR, rel)), md5(os.path.join(PDIR, rel))
    same = a == b
    if rel == 'op_kernel/radius.cpp':
        print('  %-34s 父 %s / 本 %s  ⇒ %s（唯一变量文件）'
              % (rel, a, b, '不同' if not same else '✗ 竟然相同'))
    else:
        print('  %-34s %s  %s' % (rel, a, 'OK 逐字节同' if same else '✗ 被改了'))
        bad += 0 if same else 1
for rel in ('op_kernel/radius_tiling.h', 'NOTES.md'):
    pass

print('== 3. 可疑 `(float)(<无符号表达式>)` 强转（AICore 禁）==')
src = io.open(os.path.join(PDIR, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
pat = re.compile(r'\(\s*(?:float|half)\s*\)\s*\(\s*(?:uint32_t|uint64_t|uint8_t|uint16_t|unsigned)\b')
hits = [(0, m.group(0)) for m in pat.finditer(src)]
# 另扫 (float)(expr) 里直接出现 u32/u64 变量的形式：(float)(a * b) 其中 a/b 声明为 uint*
susp = []
for i, line in enumerate(src.split('\n'), 1):
    if 'float)(' not in line and 'half)(' not in line:
        continue
    for m in re.finditer(r'\((?:float|half)\)\(([^()]*)\)', line):
        inner = m.group(1)
        if re.search(r'\b(?:uint32_t|uint64_t|unsigned)\b', inner) or \
           re.search(r'\b(?:u32|u64|u8|u16)\b', inner):
            susp.append((i, line.strip()[:150]))
print('  `(float)(uintN_t …)` 直接形态: %d 处' % len(hits))
print('  `(float)(…)` 内含无符号标识符: %d 处' % len(susp))
for i, t in susp[:10]:
    print('    L%d: %s' % (i, t))
bad += len(hits) + len(susp)

print('== 4. UB 预算（每处 static_assert 的算式重算一遍）==')
MASK = {'RadiusCellUB dmsk': (184 * 1024, 1024 * 4),
        'RadiusUbDirect dmsk': (180480, 2048)}
for name, (off, size) in MASK.items():
    end = off + size
    ok = end <= UB
    bad += 0 if ok else 1
    print('  %-24s [%d, %d) 末端 %d ≤ %d  %s' % (name, off, end, end, UB, 'OK' if ok else '✗ 越界'))
# SmallDirect 新布局：(NB+64)*4 槽距 × 3 片 + oD2
NB = 2048
sp = (NB + 64) * 4
oC0 = 256
oD2 = oC0 + 3 * sp
end = oD2 + 512 * 4
ok = end <= UB
bad += 0 if ok else 1
print('  %-24s 槽距 %d B ×3，oC0=%d ⇒ oD2=%d，+2 plane 512 槽 ⇒ 末端 %d ≤ %d  %s'
      % ('RadiusSmallDirect', sp, oC0, oD2, end, UB, 'OK' if ok else '✗ 越界'))

print('== 5. 残留 `Gather(`（未转换的解交错点只许在兜底臂）==')
lines = src.split('\n')
for i, line in enumerate(lines, 1):
    if re.search(r'(?<![A-Za-z_])Gather\s*\(', line):
        print('  L%-5d %s' % (i, line.strip()[:120]))

print('')
print('RESULT: %s  (%d 处问题)' % ('PASS' if bad == 0 else 'FAIL', bad))
sys.exit(0 if bad == 0 else 1)
