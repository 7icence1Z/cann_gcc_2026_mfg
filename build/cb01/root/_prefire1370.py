# -*- coding: utf-8 -*-
"""发炮前静态核验：v1370-us4qt。只读，不改任何东西。"""
import hashlib, io, os, re, sys

PKG = 'ops/radius/v1370-us4qt'
PAR = 'ops/radius/v940-c2vec'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

EXPECT = {
    'op_kernel/radius.cpp': ('735ADD8971C53BFA1AA914F8033688A4', 146608),
}

print('=== 1. 四件存在性 + md5 + 字节 + CRLF + ctrl ===')
ok = True
for f in FILES:
    p = os.path.join(PKG, f)
    if not os.path.exists(p):
        print('  MISSING %s' % f); ok = False; continue
    b = open(p, 'rb').read()
    md5 = hashlib.md5(b).hexdigest().upper()
    crlf = b.count(b'\r\n')
    try:
        t = b.decode('utf-8')
    except Exception as e:
        print('  DECODE FAIL %s: %s' % (f, e)); ok = False; continue
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    exp = EXPECT.get(f)
    tag = ''
    if exp:
        tag = '  [EXPECT %s %s]' % ('OK' if md5 == exp[0] else 'MISMATCH', 'OK' if len(b) == exp[1] else 'SIZE-MISMATCH')
        if md5 != exp[0] or len(b) != exp[1]:
            ok = False
    print('  %-32s md5=%s  %7d B  CRLF=%d ctrl=%d%s' % (f, md5, len(b), crlf, len(ctrl), tag))
    if crlf or ctrl:
        ok = False

print()
print('=== 2. 总源码字节（提交上限 390 KB）===')
tot = 0
for f in FILES:
    tot += os.path.getsize(os.path.join(PKG, f))
print('  total %d B  (%.1f KB)  %s' % (tot, tot / 1024.0, 'OK' if tot < 390 * 1024 else 'OVER'))

print()
print('=== 3. 禁用符号扫描（PRINTF / getenv / 环境变量）===')
bad = 0
for f in FILES:
    t = io.open(os.path.join(PKG, f), encoding='utf-8', newline='').read()
    for pat in ['PRINTF', 'getenv', 'printf(', 'std::cout', 'printf_trace']:
        n = t.count(pat)
        if n:
            print('  !! %-32s %s x%d' % (f, pat, n)); bad += 1
print('  %s' % ('CLEAN' if bad == 0 else '%d HITS' % bad))

print()
print('=== 4. 与父包的差异形状（证明它是真包不是占位符）===')
for f in FILES:
    a = open(os.path.join(PAR, f), 'rb').read()
    b = open(os.path.join(PKG, f), 'rb').read()
    print('  %-32s parent %7d  this %7d  delta %+7d  %s'
          % (f, len(a), len(b), len(b) - len(a), 'IDENTICAL' if a == b else 'DIFFERS'))

print()
print('=== 5. 唯一机制的存在性（T=4 打包的三处 insert）===')
k = io.open(os.path.join(PKG, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read()
kp = io.open(os.path.join(PAR, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read()
for token in ['QT4I', 'qtT', 'T_MAX', 'qtMax', 'us4qt']:
    print('  %-12s this x%-4d parent x%-4d' % (token, k.count(token), kp.count(token)))

print()
print('=== 6. AICore 禁用 unsigned<->float 强转（AGENTS §4.7）===')
hits = re.findall(r'\(float\)\([^)]*(?:uint|size_t)[^)]*\)', k)
print('  suspicious (float)(uint...) casts: %d' % len(hits))
for h in hits[:10]:
    print('    ', h)

print()
print('RESULT: %s' % ('PASS —— 可以发' if ok else 'FAIL —— 不许发'))
