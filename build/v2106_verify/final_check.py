# -*- coding: utf-8 -*-
""" [v2106] 交包前终极体检：4 文件 / LF / 禁用形态 / workspace / 冻结区未被改 """
import hashlib, io, os, re, subprocess

PKG = 'ops/radius/v2106-csr-runmerge-firstk'
F = ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
tot = 0
print('=== 1. 4 上传文件 ===')
for f in F:
    b = open(os.path.join(PKG, f), 'rb').read()
    tot += len(b)
    print('  %-30s %7d B  CRLF=%d  bareCR=%d  md5=%s'
          % (f, len(b), b.count(b'\r\n'), b.count(b'\r'), hashlib.md5(b).hexdigest()[:12]))
print('  TOTAL = %d B  (< 399360)  ->  %s' % (tot, 'OK' if tot < 399360 else 'FAIL'))
print('  NOTES.md = %d B' % os.path.getsize(os.path.join(PKG, 'NOTES.md')))

print('=== 2. 禁用形态（内核 + host，去掉注释后查）===')
def strip_comments(s):
    s = re.sub(r'/\*.*?\*/', ' ', s, flags=re.S)
    return re.sub(r'//[^\n]*', ' ', s)

bad = 0
kern = io.open(os.path.join(PKG, 'op_kernel/radius.cpp'), encoding='utf-8').read()
host = io.open(os.path.join(PKG, 'op_host/radius.cpp'), encoding='utf-8').read()
kc, hc = strip_comments(kern), strip_comments(host)
checks = [
    ('PRINTF', [r'\bPRINTF\b'], [kern, host]),
    ('getenv/环境变量', [r'\bgetenv\b', r'\bstd::getenv\b', r'\b__builtin_getenv\b'], [kern, host]),
    ('Muls<int32_t>', [r'\bMuls\s*<\s*int32_t\s*>'], [kc]),
    ('Duplicate<int64_t>', [r'\bDuplicate\s*<\s*int64_t\s*>'], [kc]),
    ('(float)(无符号表达式)', [r'\(\s*float\s*\)\s*\(\s*(?:\(?\s*(?:uint32_t|uint16_t|uint8_t|size_t|unsigned)\b|[A-Za-z_]\w*\s*\*\s*(?:\(?\s*uint32_t))'], [kc, hc]),
]
for name, pats, txts in checks:
    hits = []
    for pat in pats:
        for ti, t in enumerate(txts):
            for m in re.finditer(pat, t):
                ln = t[:m.start()].count('\n') + 1
                hits.append((ti, ln, t.split('\n')[ln - 1].strip()[:110]))
    print('  %-24s %s' % (name, 'OK（0 处）' if not hits else 'FAIL %d 处' % len(hits)))
    for h in hits[:5]:
        print('        ', h)
    bad += len(hits)
print('  workspace 相关：host 里 GetWorkspaceSizes(1)[0] 赋值 =',
      re.findall(r'GetWorkspaceSizes\s*\(\s*1\s*\)\s*\[\s*0\s*\]\s*=\s*([^;]+);', host))
print('  0 err' if bad == 0 else '  %d err' % bad)

print('=== 3. 冻结区是否被动过（git status，只看非新增）===')
out = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout
mod = [l for l in out.split('\n') if l and not l.startswith('??')]
print('  已跟踪文件的改动行数 =', len(mod))
for l in mod[:20]:
    print('   ', l)
new = [l[3:] for l in out.split('\n') if l.startswith('??')]
print('  新增（未跟踪）条目 =', len(new))
for l in new[:12]:
    print('   +', l)
