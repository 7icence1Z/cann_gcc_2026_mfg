# -*- coding: utf-8 -*-
"""第 147 炮前独立复核 v340-gridgm：尺寸/md5/CRLF/基底同源/API 形态/调用计数。"""
import io, os, re, hashlib, sys
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'
D = os.path.join(R, 'ops', 'radius', 'v340-gridgm')
B = os.path.join(R, 'ops', 'radius', 'v332-gridtile-fp32')

def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

print('=== sizes / md5 / crlf ===')
for f in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    p = os.path.join(D, f.replace('/', os.sep))
    b = open(p, 'rb').read()
    print('%-30s %7d B  md5=%s  crlf=%d' % (f, len(b), hashlib.md5(b).hexdigest().upper(),
                                            b.count(b'\r\n')))

print('\n=== host + tiling headers must equal v332 ===')
for f in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    a = md5(os.path.join(D, f.replace('/', os.sep)))
    c = md5(os.path.join(B, f.replace('/', os.sep)))
    print('%-30s same=%s' % (f, a == c))

k = io.open(os.path.join(D, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
print('\n=== API call sites ===')
for i, line in enumerate(k.split('\n'), 1):
    s = line.strip()
    if re.search(r'CreateVecIndex\(|GatherMask\(|Gather\(|LocalTensor<int32_t>\s+(ixs|sel)'
                 r'|LocalTensor<uint32_t>\s+(ix|mk32)', s):
        print('%5d: %s' % (i, s[:150]))

print('\n=== counters ===')
for name, pat in (('CreateVecIndex(', r'CreateVecIndex\('),
                  ('CreateVecIndex + uint32', r'CreateVecIndex\([^;\n]*uint32'),
                  ('GatherMask(', r'GatherMask\('),
                  ('RadiusGridAdv|WinCnt', r'RadiusGridAdv|RadiusGridWinCnt'),
                  ('RADIUS_HAVE_VEC def', r'#define RADIUS_HAVE_VEC')):
    print('%-26s %d' % (name, len(re.findall(pat, k))))

print('\n=== vector-arm compile surface (identifiers called) ===')
def toks(p):
    t = io.open(p, encoding='utf-8').read()
    t = re.sub(r'//[^\n]*', '', t)
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    return set(re.findall(r'\b([A-Za-z_][A-Za-z0-9_]*)\s*\(', t))
new = sorted(toks(os.path.join(D, 'op_kernel', 'radius.cpp')) - toks(os.path.join(B, 'op_kernel', 'radius.cpp')))
print(new)

print('\n=== upload set bytes (4 files) ===')
tot = 0
for f in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    tot += os.path.getsize(os.path.join(D, f.replace('/', os.sep)))
print('total', tot, 'B  (budget 390000)')

print('\n=== notes has 预期/读法 ===')
n = io.open(os.path.join(D, 'NOTES.md'), encoding='utf-8').read()
print('预期', n.count('预期'), '/ 读法', n.count('读法'), '/ bytes', len(n.encode('utf-8')))
