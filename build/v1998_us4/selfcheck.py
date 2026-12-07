# -*- coding: utf-8 -*-
"""v1998 · 轻量精确自检（不是门禁；一次性核对用）：LF / 禁转 / UB / 冻结父包 md5。"""
import io
import os
import re
import sys
import hashlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = 'v1998-us4-bd12-batch'
PAR = 'v1996-all8-d2gmask'
pp = os.path.join(ROOT, 'ops', 'radius', PKG)
pq = os.path.join(ROOT, 'ops', 'radius', PAR)

FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'NOTES.md']

print('== 1) 换行（必须 CRLF=0 / 裸 CR=0）==')
bad = 0
for rel in FILES:
    p = os.path.join(pp, rel)
    if not os.path.isfile(p):
        print('  %-32s MISSING' % rel)
        bad += 1
        continue
    b = io.open(p, 'rb').read()
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    ok = (crlf == 0 and cr == 0)
    if not ok:
        bad += 1
    print('  %-32s %8d B  CRLF=%d  CR=%d  %s' % (rel, len(b), crlf, cr, 'OK' if ok else 'FAIL'))
for rel in ['drvE.cpp', 'test_v1998.py']:
    p = os.path.join(ROOT, 'build', 'v1998_us4', rel)
    b = io.open(p, 'rb').read()
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    ok = (crlf == 0 and cr == 0)
    if not ok:
        bad += 1
    print('  %-32s %8d B  CRLF=%d  CR=%d  %s' % ('build/v1998_us4/' + rel, len(b), crlf, cr, 'OK' if ok else 'FAIL'))

print('')
print('== 2) AICore 禁 `(float)(<无符号表达式>)`（AGENTS §4 第 7 条）==')
k = io.open(os.path.join(pp, 'op_kernel/radius.cpp'), encoding='utf-8').read()
h = io.open(os.path.join(pp, 'op_host/radius.cpp'), encoding='utf-8').read()
tot = 0
for tag, src in (('op_kernel', k), ('op_host', h)):
    hits = []
    for mo in re.finditer(r'\(float\)\s*\(', src):
        tail = src[mo.end():mo.end() + 24]
        if tail.lstrip().startswith(('int32_t', 'int64_t', '(int32_t)', '(int64_t)', 'float', 'double')):
            continue
        line = src.count('\n', 0, mo.start()) + 1
        txt = src.splitlines()[line - 1].strip()
        if txt.startswith('//') or txt.startswith('*'):
            continue        # 注释里的历史写法不算
        hits.append((line, txt[:110]))
    tot += len(hits)
    print('  %-10s 可疑 (float)(...) 共 %d 处' % (tag, len(hits)))
    for ln, txt in hits[:12]:
        print('    L%-5d %s' % (ln, txt))

print('')
print('== 3) UB 预算（`static_assert` 编译期已过 ⇒ 这条是二次核对）==')
env = {}
for mo in re.finditer(r'constexpr uint32_t (\w+)\s*=\s*([^;]+);', k):
    name, expr = mo.group(1), mo.group(2).strip()
    expr = re.sub(r'(\d)[uU]\b', r'\1', expr)          # C 的 `2048u` → Python `2048`
    try:
        env[name] = int(eval(expr, {'__builtins__': {}}, dict(env)))
    except Exception:
        pass
for nm in ('NBB', 'oMK', 'oC0', 'oC1', 'oC2', 'oD2', 'oTT', 'oIX', 'oIXI', 'oRAW',
           'oRAWH', 'oO0I', 'oO1I', 'oMKP', 'oPK32', 'uEnd'):
    if nm in env:
        print('  %-6s = %8d B' % (nm, env[nm]))
sa = re.findall(r'static_assert\((uEnd <= [^,]+),\s*"([^"]+)"\)', k)
for expr, msg in sa:
    print('  static_assert(%s)   // %s' % (expr, msg))
if 'uEnd' in env:
    print('  ⇒ uEnd = %d B = %.1f KB  预算 188 KB = %d B，余量 %.1f KB' %
          (env['uEnd'], env['uEnd'] / 1024.0, 188 * 1024,
           (188 * 1024 - env['uEnd']) / 1024.0))
    if env['uEnd'] > 188 * 1024:
        bad += 1

print('')
print('== 4) 冻结父包 4 个文件 md5（必须与交接值一致）==')
EXP = {
    'op_kernel/radius.cpp': 'F919AD40021B8CE4F2FA2FA0CC8662B6',
    'op_host/radius.cpp': 'C281F275527B9B83538CD82513BFC720',
    'radius_tiling.h': '1036A15004028CF2B3069319C56A7618',
    'op_kernel/tiling_key_radius.h': 'C34C69A6DDB6E9922249C51E8A2A1E88',
}
EXP['op_kernel/radius_tiling.h'] = EXP.pop('radius_tiling.h')
for rel, exp in EXP.items():
    got = hashlib.md5(io.open(os.path.join(pq, rel), 'rb').read()).hexdigest().upper()
    ok = (got == exp)
    if not ok:
        bad += 1
    print('  %-32s %s %s' % (rel, got, 'OK' if ok else 'FAIL(期望 %s)' % exp))

print('')
print('== 5) 新包 vs 父包：只有 2 个文件不同、其余逐字节相同 ==')
same = []
for rel in EXP:
    a = io.open(os.path.join(pq, rel), 'rb').read()
    b = io.open(os.path.join(pp, rel), 'rb').read()
    print('  %-32s %s' % (rel, 'IDENTICAL' if a == b else 'CHANGED'))
print('')
print('RESULT: %s' % ('PASS' if bad == 0 and tot == 0 else 'FAIL (bad=%d cast=%d)' % (bad, tot)))
