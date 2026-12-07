import io, os, shutil, subprocess, hashlib, sys
P = r'ops\radius\v2479-c5v8\op_kernel\radius.cpp'
BAK = r'build\uslean2\_v2479_tight.cpp'
shutil.copyfile(P, BAK)
base = io.open(BAK, encoding='utf-8', newline='').read()
print('base md5', hashlib.md5(base.encode('utf-8')).hexdigest(), 'bytes', len(base.encode('utf-8')))

MUTS = [
    ('tight=true  (逼出 C=729 支路)', 'bool tight = false;', 'bool tight = true;'),
    ('tight=false (逼回父包 1728 支路)', 'if ((DD == 3) && FP16 && tight) {',
                                         'if ((DD == 3) && FP16 && tight && (n < 0)) {'),
    ('多装 (a+1 -> a+2)', 'const int32_t xn = c5v8 ? nAx : 3;', 'const int32_t xn = c5v8 ? nAx + 1 : 3;'),
    ('漏点 (a -> a+1, 丢掉锚格)', 'const int32_t xo = c5v8 ? 0 : -1;', 'const int32_t xo = c5v8 ? 1 : -1;'),
]
for label, old, new in MUTS:
    assert base.count(old) == 1, (label, base.count(old))
    io.open(P, 'w', encoding='utf-8', newline='\n').write(base.replace(old, new, 1))
    r = subprocess.run([sys.executable, '-B', r'build\uslean2\harness_uslean32.py', 'v2479-c5v8'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (r.stdout or '') + (r.stderr or '')
    last = [l for l in out.splitlines() if ('用例' in l or 'RESULT' in l or 'error:' in l)]
    print('%-34s rc=%d  %s' % (label, r.returncode, ' | '.join(last[-2:])[:150]))
io.open(P, 'w', encoding='utf-8', newline='\n').write(base)
print('restored md5', hashlib.md5(io.open(P, encoding='utf-8', newline='').read().encode('utf-8')).hexdigest())
