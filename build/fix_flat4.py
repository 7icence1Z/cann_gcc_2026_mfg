import io, shutil, hashlib, sys
P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
print('before', len(s.encode('utf-8')), 'CRLF', s.count('\r\n'))
shutil.copyfile(P, P + '.bakv5')

def rep(a, b, n=1):
    global s
    if s.count(a) != n:
        print('MISS(%d!=%d) %r' % (s.count(a), n, a[:80])); sys.exit(1)
    s = s.replace(a, b)

# rampQ[k] = 4*(k/PP) ⇒ 这批的查询必须从 selX/ selY 的 b 偏移起算，否则 b>0 的批用 selX[0..nb)
rep('Gather(ddy, selX, rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);',
    'Gather(ddy, selX[(uint32_t)b], rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);')
rep('Gather(tC, selY, rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);',
    'Gather(tC, selY[(uint32_t)b], rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);')
open(P, 'w', encoding='utf-8', newline='').write(s)
b = io.open(P, 'rb').read()
print('after', len(b), 'CRLF', b.count(b'\r\n'), 'BOM', b[:3] == b'\xef\xbb\xbf',
      'md5', hashlib.md5(b).hexdigest())
