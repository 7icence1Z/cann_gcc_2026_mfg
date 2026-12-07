
import hashlib, io, os, re, difflib, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath('.')
PKG  = 'ops/radius/v2111-us4-c2c8-segrot'
PAR  = 'ops/radius/v2102-c3-csr-unlock'
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h']
tot = 0
print('== 4 个上传文件的尺寸 / CR / md5 ==')
for f in FILES:
    p = os.path.join(PKG, f)
    b = open(p, 'rb').read()
    tot += len(b)
    print('%-28s %7d B  CR=%d  %s' % (f, len(b), b.count(b'\r'), hashlib.md5(b).hexdigest()))
print('%-28s %7d B   (限 399360 B)' % ('合计', tot))
print('')
print('== 与父包逐字节比对 ==')
for f in FILES:
    a = open(os.path.join(PAR, f), 'rb').read()
    c = open(os.path.join(PKG, f), 'rb').read()
    print('%-28s %s  (父 %d B)' % (f, 'IDENTICAL' if a == c else 'CHANGED', len(a)))
print('')
print('== 禁用面扫描（上传 4 文件）==')
pats = [
 ('(float)(<无符号>)', r'\(float\)\(\s*(?:\(unsigned\)|[A-Za-z_][A-Za-z_0-9]*\s*(?:size|count|len|idx|off))'),
 ('Muls<int32_t>',   r'Muls\s*<\s*(?:int32_t|int|uint32_t)\s*>'),
 ('Duplicate<int64_t>', r'Duplicate\s*<\s*(?:int64_t|long long)\s*>'),
 ('PRINTF/printf',   r'\bPRINTF\b|\bprintf\s*\('),
 ('getenv',          r'\bgetenv\b'),
]
for name, pat in pats:
    hits = []
    for f in FILES:
        t = io.open(os.path.join(PKG, f), encoding='utf-8', newline='').read()
        for i, ln in enumerate(t.split('\n'), 1):
            if re.search(pat, ln):
                hits.append('%s:%d: %s' % (f, i, ln.strip()[:110]))
    print('  %-22s %s' % (name, ('0 处' if not hits else '%d 处' % len(hits))))
    for h in hits[:6]:
        print('      ' + h)
print('')
print('== workspace / 入口 ==')
for f in ['op_host/radius.cpp', 'op_kernel/radius.cpp']:
    t = io.open(os.path.join(PKG, f), encoding='utf-8', newline='').read().split('\n')
    for i, ln in enumerate(t, 1):
        if 'GetWorkspaceSizes' in ln or 'workspace' in ln.lower() and ('=' in ln):
            print('%s:%d: %s' % (f, i, ln.strip()[:120]))
print('')
print('== op_kernel/radius.cpp 改动行段（与父包 difflib，上下文 0）==')
a = io.open(os.path.join(PAR,'op_kernel/radius.cpp'), encoding='utf-8', newline='').read().split('\n')
c = io.open(os.path.join(PKG,'op_kernel/radius.cpp'), encoding='utf-8', newline='').read().split('\n')
sm = difflib.SequenceMatcher(None, a, c, autojunk=False)
add = rem = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    add += j2 - j1; rem += i2 - i1
    print('  %-7s 父[%d..%d) -> 子[%d..%d)   (+%d/-%d)' % (tag, i1+1, i2, j1+1, j2, j2-j1, i2-i1))
print('  合计 +%d / -%d 行；子文件 %d 行、父 %d 行' % (add, rem, len(c), len(a)))
