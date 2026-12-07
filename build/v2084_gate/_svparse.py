import io, re, sys

for p in sys.argv[1:]:
    b = io.open(p, 'rb').read()
    enc = 'utf-16' if b[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8'
    t = b.decode(enc, errors='replace')
    L = t.split('\n')
    errs = [l for l in L if ' error: ' in l]
    names = sorted(set(re.findall(r"'([A-Za-z0-9_]+)' was not declared", t)))
    conv = sorted(set(re.findall(r"from '([^']+)' to '([^']+)'", t)))
    print('==', p)
    print('   lines=%d errors=%d' % (len(L), len(errs)))
    print('   undeclared=%s' % (names,))
    print('   conversions=%s' % (conv[:6],))
    for l in L[-5:]:
        s = l.rstrip()
        if s:
            print('   |', s[:150])
